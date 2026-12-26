# SPDX-License-Identifier: AGPL-3.0-only
"""Build an unsigned, deterministic MCPB without installing dependencies or publishing."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import tomllib
from zipfile import ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
# Keep the release allowlist explicit; the build test checks it against all tracked package files.
FILES = (
    "LICENSE",
    "NOTICE",
    "manifest.json",
    "mcpb_stdio.py",
    "pyproject.toml",
    "src/kapa_mcp/__init__.py",
    "src/kapa_mcp/__main__.py",
    "src/kapa_mcp/basis.py",
    "src/kapa_mcp/citations.py",
    "src/kapa_mcp/compare_price.py",
    "src/kapa_mcp/config.py",
    "src/kapa_mcp/planning.py",
    "src/kapa_mcp/prices.py",
    "src/kapa_mcp/readers.py",
    "src/kapa_mcp/remote.py",
    "src/kapa_mcp/render.py",
    "src/kapa_mcp/server.py",
    "src/kapa_mcp/setup.py",
    "src/kapa_mcp/skill_comparisons.py",
    "src/kapa_mcp/upstream_pins.json",  # Reviewed public commit pins, not upstream content.
    "src/kapa_mcp/workflow.py",
    "uv.lock",
)


def read_source(root: Path, name: str) -> bytes:
    current = root
    parts = Path(name).parts
    for i, part in enumerate(parts):
        current /= part
        info = current.lstat()
        last = i == len(parts) - 1
        expected = stat.S_ISREG if last else stat.S_ISDIR
        if (
            not expected(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & 0x400
            or (last and info.st_nlink != 1)
        ):
            raise ValueError(f"unsafe bundle input: {name}")
    return current.read_bytes()


def virtualize(project: dict, lock_bytes: bytes) -> tuple[bytes, bytes]:
    """Make a dependency-only uv project while preserving the reviewed lock graph."""
    lines = ["# SPDX-License-Identifier: AGPL-3.0-only", "[project]"]
    for key in ("name", "version", "requires-python", "dependencies"):
        lines.append(f"{key} = {json.dumps(project[key])}")
    if extras := project.get("optional-dependencies"):
        lines.append("\n[project.optional-dependencies]")
        lines.extend(
            f"{json.dumps(key)} = {json.dumps(value)}"
            for key, value in sorted(extras.items())
        )
    lines.extend(("\n[tool.uv]", "package = false", ""))

    lock = lock_bytes.decode("utf-8")
    packages = tomllib.loads(lock)["package"]
    root_source = {"editable": "."}
    root = [p for p in packages if p["source"] == root_source]
    if len(root) != 1 or (root[0]["name"], root[0]["version"]) != (
        project["name"],
        project["version"],
    ):
        raise ValueError("expected exactly one editable root matching pyproject")
    if any(
        p["source"] != root_source
        and p["source"] != {"registry": "https://pypi.org/simple"}
        for p in packages
    ):
        raise ValueError(
            "expected only the local root and official PyPI dependencies in uv.lock"
        )
    editable = '\nsource = { editable = "." }\n'
    if lock.count(editable) != 1:
        raise ValueError("unexpected uv.lock format for the editable root")
    lock = lock.replace(editable, '\nsource = { virtual = "." }\n')
    return "\n".join(lines).encode("utf-8"), lock.encode("utf-8")


def build(root: Path, output: Path, tag: str | None = None) -> tuple[Path, str]:
    files = {name: read_source(root, name) for name in sorted(FILES)}
    manifest = json.loads(files["manifest.json"])
    project = tomllib.loads(files["pyproject.toml"].decode("utf-8"))["project"]
    registry = json.loads(read_source(root, "server.json"))
    version = registry["version"]
    number = r"(?:0|[1-9][0-9]*)"
    match = re.fullmatch(
        rf"({number}\.{number}\.{number})(?:-rc\.({number}))?", version
    )
    if match is None or version != manifest["version"]:
        raise ValueError("manifest and Registry must agree on a SemVer release version")
    base, rc = match.groups()
    python_version = base if rc is None else f"{base}rc{rc}"
    if python_version != project["version"]:
        raise ValueError(
            "pyproject version must match the PEP 440 form of the Registry version"
        )
    if tag is not None and tag != f"v{version}":
        raise ValueError("release tag must match the package version")
    (package,) = (p for p in registry["packages"] if p["registryType"] == "mcpb")
    (pypi,) = (p for p in registry["packages"] if p["registryType"] == "pypi")
    if package["transport"] != {"type": "stdio"}:
        raise ValueError("Registry draft must describe one MCPB stdio package")
    if (pypi["identifier"], pypi["version"], pypi["transport"]) != (
        project["name"],
        python_version,
        {"type": "stdio"},
    ):
        raise ValueError(
            "Registry PyPI package must match the stdio Python distribution"
        )
    package["identifier"] = package["identifier"].replace("<version>", version)
    filename = f"kapa-mcp-{version}.mcpb"
    if (
        package["identifier"]
        != f"https://github.com/kapanet-dev/kapa_mcp/releases/download/v{version}/{filename}"
    ):
        raise ValueError("unexpected Registry release URL")

    files["pyproject.toml"], files["uv.lock"] = virtualize(project, files["uv.lock"])

    # Require a fresh output directory; never overwrite a prior build or template.
    output.mkdir(parents=True, exist_ok=False)
    bundle = output / filename
    with ZipFile(bundle, "x", compression=ZIP_STORED) as archive:
        for name, content in files.items():
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, content)
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    package["fileSha256"] = digest
    (output / "server.json").write_text(
        json.dumps(registry, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (output / f"{filename}.sha256").write_text(
        f"{digest}  {filename}\n", encoding="ascii", newline="\n"
    )
    return bundle, digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", required=True, type=Path, help="new output directory"
    )
    parser.add_argument("--tag", help="optional expected tag (vX.Y.Z)")
    args = parser.parse_args()
    try:
        bundle, digest = build(ROOT, args.output, args.tag)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"MCPB build failed: {exc}\n")
    print(f"{bundle.name}: {bundle.stat().st_size} bytes; SHA-256 {digest}")


if __name__ == "__main__":
    main()
