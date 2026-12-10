# SPDX-License-Identifier: AGPL-3.0-only
"""Explicit local configuration, without credential discovery or file reads."""

from dataclasses import dataclass, field
import os
from pathlib import Path
import stat


MIN_SKILL_RESPONSE_BYTES = 80
MAX_SKILL_RESPONSE_BYTES = 1024 * 1024


REPOSITORIES = ("kapa_edu_1", "kapa_edu_2", "kapa_skills", "kapa_knowledge")

# Checkout layouts. The tag is explicit in every pin manifest; at runtime the
# three-checkout kapa_exam layout is the default (migration step 3). The legacy
# four-checkout layout stays selectable with KAPA_LAYOUT=legacy or by restoring
# the committed restore/legacy-4pin.json. Readers and the renderer always expose the logical
# repository aliases above (and edu/<1|2>/... question IDs) in either layout.
LEGACY_LAYOUT = "legacy"
KAPA_EXAM_LAYOUT = "kapa_exam-first-second-shared"
DEFAULT_LAYOUT = KAPA_EXAM_LAYOUT
LAYOUT_REPOSITORIES = {
    LEGACY_LAYOUT: REPOSITORIES,
    KAPA_EXAM_LAYOUT: ("kapa_exam", "kapa_skills", "kapa_knowledge"),
}
# Every checkout directory name used by any layout; writers must stay outside all.
CHECKOUT_ALIASES = ("kapa_edu_1", "kapa_edu_2", "kapa_exam", "kapa_skills", "kapa_knowledge")


@dataclass(frozen=True)
class ExamLocation:
    """Where one exam's sources live, relative to KAPA_WORKSPACE.

    ``checkout`` is the Git checkout directory and ``prefix`` the exam root
    inside it. ``builder``/``style`` are checkout-relative; snapshots and
    plan hashes keep the legacy names ``tools/build.py``/``latex/kapa-exam.sty``.
    """

    repo: str
    checkout: str
    prefix: str
    builder: str
    style: str


def validate_layout(value) -> str:
    if not isinstance(value, str) or value not in LAYOUT_REPOSITORIES:
        raise ConfigurationError("KAPA_LAYOUT must be legacy or kapa_exam-first-second-shared")
    return value


def exam_location(layout, exam) -> ExamLocation:
    """Map exam 1/2 to its checkout; the only place that knows both layouts."""
    if isinstance(exam, bool) or str(exam) not in ("1", "2"):
        raise ValueError("exam must be 1 or 2")
    exam = str(exam)
    repo = f"kapa_edu_{exam}"
    if validate_layout(layout) == LEGACY_LAYOUT:
        return ExamLocation(repo, repo, "", "tools/build.py", "latex/kapa-exam.sty")
    return ExamLocation(repo, "kapa_exam", "first" if exam == "1" else "second",
                        "shared/tools/build.py", "shared/latex/kapa-exam.sty")


def repository_location(layout, repo):
    """Return (checkout, prefix) for a logical repository alias."""
    if repo in ("kapa_edu_1", "kapa_edu_2"):
        location = exam_location(layout, repo[-1])
        return location.checkout, location.prefix
    if repo in ("kapa_skills", "kapa_knowledge"):
        validate_layout(layout)
        return repo, ""
    raise ValueError("Unknown repository alias")


class ConfigurationError(ValueError):
    """A configuration error safe to report on stderr."""


@dataclass(frozen=True)
class HTTPSettings:
    """Private transport options; the bearer is never included in repr/errors."""

    token: str = field(repr=False)
    port: int = 8765

    def __post_init__(self) -> None:
        if (not isinstance(self.token, str) or len(self.token) < 32
                or not self.token.isascii() or any(c.isspace() for c in self.token)
                or any(ord(c) < 33 or ord(c) > 126 for c in self.token)):
            raise ConfigurationError("KAPA_HTTP_TOKEN must contain at least 32 printable ASCII characters without whitespace")
        if type(self.port) is not int or not 1024 <= self.port <= 65535:
            raise ConfigurationError("KAPA_HTTP_PORT must be an integer from 1024 through 65535")

    @classmethod
    def from_env(cls) -> "HTTPSettings":
        try:
            port = int(os.environ.get("KAPA_HTTP_PORT", "8765"))
        except ValueError:
            raise ConfigurationError("KAPA_HTTP_PORT must be an integer from 1024 through 65535") from None
        return cls(token=os.environ.get("KAPA_HTTP_TOKEN", ""), port=port)


def transport_from_env() -> str:
    transport = os.environ.get("KAPA_TRANSPORT", "stdio")
    if transport not in ("stdio", "streamable-http"):
        raise ConfigurationError("KAPA_TRANSPORT must be stdio or streamable-http")
    return transport


@dataclass(frozen=True)
class Settings:
    workspace: Path
    jobs_dir: Path
    skill_response_bytes: int = MAX_SKILL_RESPONSE_BYTES
    layout: str = DEFAULT_LAYOUT

    def __post_init__(self) -> None:
        validate_layout(self.layout)
        if (type(self.skill_response_bytes) is not int or
                not MIN_SKILL_RESPONSE_BYTES <= self.skill_response_bytes <= MAX_SKILL_RESPONSE_BYTES):
            raise ConfigurationError("Comparison response limit must be between 80 and 1048576 bytes")
        for field, variable in (("workspace", "KAPA_WORKSPACE"), ("jobs_dir", "KAPA_JOBS_DIR")):
            path = Path(getattr(self, field))
            if not path.is_absolute():
                raise ConfigurationError(f"{variable} must be an absolute directory path")
            try:
                # Inspect before resolve so links cannot disappear before readers
                # and renderer perform their own path checks.
                for component in (path, *path.parents):
                    try:
                        info = component.lstat()
                    except FileNotFoundError:
                        continue
                    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                        raise ConfigurationError(f"{variable} must not contain links or reparse points")
                path = path.resolve()
            except ConfigurationError:
                raise
            except (OSError, RuntimeError, ValueError):
                raise ConfigurationError(f"{variable} is not a valid directory path") from None
            object.__setattr__(self, field, path)
        if not self.workspace.is_dir():
            raise ConfigurationError("KAPA_WORKSPACE must be an existing directory")
        if self.jobs_dir.exists() and not self.jobs_dir.is_dir():
            raise ConfigurationError("KAPA_JOBS_DIR must be a directory")
        # A renderer must never write into an upstream checkout, even through a link.
        for alias in (*CHECKOUT_ALIASES, "kapa_mcp"):
            root = (self.workspace / alias).resolve()
            if self.jobs_dir.is_relative_to(root) or root.is_relative_to(self.jobs_dir):
                raise ConfigurationError("KAPA_JOBS_DIR must be separate from source repositories")

    @classmethod
    def from_env(cls) -> "Settings":
        values = {}
        for name in ("KAPA_WORKSPACE", "KAPA_JOBS_DIR"):
            value = os.environ.get(name)
            if value is None or not value.strip():
                raise ConfigurationError(f"{name} is required; set an explicit absolute directory path")
            values[name] = Path(value)
        # Optional for existing configurations; an explicit value must be exact.
        explicit = os.environ.get("KAPA_LAYOUT")
        layout = validate_layout(DEFAULT_LAYOUT if explicit is None else explicit)
        if explicit is None and layout == KAPA_EXAM_LAYOUT:
            # An old workspace with no KAPA_LAYOUT: fail clearly instead of
            # silently reporting every repository as unavailable.
            root = values["KAPA_WORKSPACE"]
            if not (root / "kapa_exam").exists() and (
                    (root / "kapa_edu_1").exists() or (root / "kapa_edu_2").exists()):
                raise ConfigurationError(
                    "KAPA_WORKSPACE has legacy kapa_edu_1/2 checkouts but no kapa_exam, and KAPA_LAYOUT is not set "
                    "(the default layout is now kapa_exam-first-second-shared); re-run kapa-mcp-setup and apply "
                    "its KAPA_LAYOUT output, or set KAPA_LAYOUT=legacy")
        return cls(workspace=values["KAPA_WORKSPACE"], jobs_dir=values["KAPA_JOBS_DIR"], layout=layout)
