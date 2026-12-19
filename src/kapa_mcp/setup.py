# SPDX-License-Identifier: AGPL-3.0-only
"""Explicit installer for dedicated upstream snapshots; never run by the server."""

import argparse
from importlib.resources import files
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

from .config import (
    ConfigurationError,
    DEFAULT_LAYOUT,
    LAYOUT_REPOSITORIES,
    validate_layout,
)


class SetupError(ValueError):
    """Fail closed without deleting or resetting a user's files."""


def _plain_path(path):
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            info = part.lstat()
            if (
                stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & 0x400
            ):
                raise SetupError("Links and reparse points are not supported")


def _git(root, *args, input=None, binary=False):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATHEXT"}
    }
    env.update(
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_NO_LAZY_FETCH="1",
    )
    result = subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.autocrlf=false",
            "-C",
            str(root),
            *args,
        ],
        env=env,
        capture_output=True,
        text=not binary,
        input=input,
        encoding=None if binary else "utf-8",
        errors=None if binary else "replace",
        timeout=300,
        check=False,
    )
    if result.returncode:
        raise SetupError(
            "Git operation failed; check permissions, git installation and remote availability"
        )
    return result.stdout if binary else result.stdout.removesuffix("\n")


_MANIFEST_KEYS = {"SPDX-License-Identifier", "layout", "repositories"}


def parse_manifest(text):
    """Validate a pin manifest; return (layout, pins).

    The layout tag is mandatory and exact: a missing, unknown or misplaced tag
    (for example inside a repository entry) and any repository set other than
    that layout's are rejected rather than guessed.
    """
    try:
        data = json.loads(text)
        layout = data["layout"] if isinstance(data, dict) else None
        pins = data["repositories"]
    except (ValueError, KeyError, TypeError):
        raise SetupError(
            "Invalid repository manifest: an explicit layout tag and repositories are required"
        ) from None
    if (
        not isinstance(data, dict)
        or set(data) - _MANIFEST_KEYS
        or not isinstance(pins, dict)
    ):
        raise SetupError("Invalid repository manifest")
    try:
        validate_layout(layout)
    except ConfigurationError:
        raise SetupError("Invalid repository manifest: unknown layout tag") from None
    if set(pins) != set(LAYOUT_REPOSITORIES[layout]):
        raise SetupError(
            "Invalid repository manifest: repositories do not match the layout"
        )
    for name, pin in pins.items():
        if (
            not isinstance(pin, dict)
            or set(pin) != {"url", "commit"}
            or pin["url"] != f"https://github.com/kapanet-dev/{name}"
            or not isinstance(pin["commit"], str)
            or not re.fullmatch(r"[0-9a-f]{40}", pin["commit"])
        ):
            raise SetupError("Invalid upstream pin")
    return layout, pins


def load_manifest(path=None):
    """The bundled manifest, or an explicitly selected opt-in manifest file."""
    if path is None:
        text = files("kapa_mcp").joinpath("upstream_pins.json").read_text("utf-8")
    else:
        _plain_path(Path(os.path.abspath(path)))
        text = Path(path).read_text("utf-8")
    return parse_manifest(text)


def load_pins():
    return load_manifest()[1]


def validate_dependency_pins(pins, deps_lock_text):
    """Offline maintainer check against the exact knowledge commit's deps.lock."""
    try:
        dependency = json.loads(deps_lock_text)["kapa_skills"]
        commit = dependency["commit"]
        vendor_commit = dependency["vendor"]["commit"]
        matches = (
            isinstance(commit, str)
            and re.fullmatch(r"[0-9a-f]{40}", commit)
            and commit == pins["kapa_skills"]["commit"] == vendor_commit
        )
    except (ValueError, KeyError, TypeError):
        matches = False
    if not matches:
        raise SetupError(
            "Knowledge deps.lock must match the skills pin and vendor revision"
        )


def _check_existing(target, pin, update):
    _plain_path(target / ".git")

    # Inspect without following links, including metadata that Git status omits.
    def walk_error(error):
        raise SetupError("Cannot inspect checkout for links") from error

    for root, directories, filenames in os.walk(
        target, followlinks=False, onerror=walk_error
    ):
        for name in directories + filenames:
            _plain_path(Path(root) / name)
    if not (target / ".git").is_dir():
        raise SetupError(
            f"{target.name}: non-empty target is not a standalone checkout"
        )
    if Path(_git(target, "rev-parse", "--show-toplevel")).resolve() != target.resolve():
        raise SetupError("Unexpected checkout root")
    origin = _git(target, "remote", "get-url", "origin")
    if origin != pin["url"]:
        raise SetupError(f"{target.name}: origin does not match")
    journal = _read_journal(target, pin)
    if journal is not None:
        if not update:
            raise SetupError(
                f"{target.name}: interrupted update; rerun with --update to complete it"
            )
        _resumable_leftovers(target, journal)
        return "resume"
    # Include ignored files and reject index flags that could hide local changes.
    if _git(target, "status", "--porcelain", "--untracked-files=all", "--ignored"):
        raise SetupError(
            f"{target.name}: local changes or ignored files; refusing to overwrite"
        )
    if any(
        not line.startswith("H ")
        for line in _git(target, "ls-files", "-v").splitlines()
    ):
        raise SetupError(f"{target.name}: hidden index entries are unsupported")
    head = _git(target, "rev-parse", "HEAD")
    marker = target / ".git" / "kapa-setup.json"
    _plain_path(marker)
    try:
        previous = json.loads(marker.read_text("utf-8"))
    except (OSError, ValueError):
        raise SetupError(
            f"{target.name}: missing or invalid installer marker; not a managed snapshot; use a new workspace"
        ) from None
    if previous != {"url": pin["url"], "commit": head}:
        raise SetupError(f"{target.name}: modified HEAD or branch; use a new workspace")
    action = None if head == pin["commit"] else "checkout"
    if _git(target, "branch", "--show-current"):
        raise SetupError(f"{target.name}: modified HEAD or branch; use a new workspace")
    if action == "checkout" and not update:
        raise SetupError(
            f"{target.name}: HEAD differs; use --update only for managed snapshots"
        )
    return action


# ``--update`` switches an existing checkout in place. The new commit is fetched first
# (objects only; the checkout is untouched), then a tool-owned journal naming the
# ``from`` and ``to`` commits is written atomically, then the checkout runs, then the
# marker is replaced atomically and the journal removed. A run stopped at any point
# leaves either the old checkout with a valid marker, or a journal. With a journal the
# next ``--update`` accepts a dirty tree only when every changed path matches its
# ``from`` or ``to`` content, i.e. was written by the interrupted checkout; any other
# change (a user edit or new file) is still refused and kept.
_JOURNAL = "kapa-setup-update.json"
_GIT_LOCKS = ("index.lock", "HEAD.lock")


def _write_json_atomic(path, data):
    temporary = path.with_name(path.name + ".tmp")
    _plain_path(temporary)
    with open(temporary, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(data) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _read_journal(target, pin):
    path = target / ".git" / _JOURNAL
    _plain_path(path)
    if not path.exists():
        return None
    try:
        journal = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        journal = None
    if (
        not isinstance(journal, dict)
        or set(journal) != {"tool", "url", "from", "to"}
        or journal["tool"] != "kapa-mcp-setup"
        or journal["url"] != pin["url"]
        or not all(
            isinstance(journal[key], str)
            and re.fullmatch(r"[0-9a-f]{40}", journal[key])
            for key in ("from", "to")
        )
    ):
        raise SetupError(
            f"{target.name}: invalid update journal; inspect before retrying"
        )
    return journal


_FILE_MODES = {"100644", "100755"}


def _tree(target, commit):
    """Map each path of ``commit`` to its ``(mode, object id)`` entry."""
    entries = {}
    for record in _git(target, "ls-tree", "-r", "-z", "--full-tree", commit).split(
        "\0"
    ):
        if record:
            meta, _, path = record.partition("\t")
            mode, _kind, object_id = meta.split()
            entries[path] = (mode, object_id)
    return entries


def _git_config_true(target, key):
    try:
        return _git(target, "config", "--bool", key) == "true"
    except SetupError:  # unset
        return False


def _matches(entry, current, filemode):
    """Whether a working-tree state (``None`` or ``(mode, blob)``) equals a tree entry.

    Only regular files can match; the executable bit counts where Git tracks it.
    """
    if current is None or entry is None:
        return current is entry
    return (
        entry[0] in _FILE_MODES
        and entry[1] == current[1]
        and (not filemode or entry[0] == current[0])
    )


def _changed_paths(target):
    output = _git(
        target,
        "status",
        "--porcelain=v1",
        "-z",
        "--no-renames",
        "--untracked-files=all",
        "--ignored",
    )
    paths = set()
    for record in output.split("\0"):
        if not record:
            continue
        path = record[3:]
        location = target / path
        if location.is_dir():  # an ignored directory reported as a whole
            for root, _directories, filenames in os.walk(location, followlinks=False):
                paths.update(
                    Path(root, name).relative_to(target).as_posix()
                    for name in filenames
                )
        else:
            paths.add(path.rstrip("/"))
    return paths


def _resumable_leftovers(target, journal):
    """Check that a journaled checkout holds only tool-written state.

    Returns the changed paths that exist only in ``from`` (removed by the target
    commit); raises if anything else differs, so user edits are never overwritten.
    """
    if _git(target, "branch", "--show-current"):
        raise SetupError(f"{target.name}: modified HEAD or branch; use a new workspace")
    commits = {journal["from"], journal["to"]}
    if _git(target, "rev-parse", "HEAD") not in commits:
        raise SetupError(
            f"{target.name}: HEAD is neither side of the interrupted update; inspect before retrying"
        )
    marker = target / ".git" / "kapa-setup.json"
    _plain_path(marker)
    try:
        previous = json.loads(marker.read_text("utf-8"))
    except (OSError, ValueError):
        raise SetupError(
            f"{target.name}: missing or invalid installer marker; not a managed snapshot; use a new workspace"
        ) from None
    if (
        not isinstance(previous, dict)
        or set(previous) != {"url", "commit"}
        or previous["url"] != journal["url"]
        or previous["commit"] not in commits
    ):
        raise SetupError(f"{target.name}: modified HEAD or branch; use a new workspace")
    for commit in commits:
        try:
            _git(target, "cat-file", "-e", commit + "^{commit}")
        except SetupError:
            raise SetupError(
                f"{target.name}: update journal names a missing commit; inspect before retrying"
            ) from None
    # Index layouts that hide or defer entries are not inspected; refuse them.
    if (
        _git_config_true(target, "core.sparseCheckout")
        or _git_config_true(target, "index.sparse")
        or _git(target, "rev-parse", "--shared-index-path")
    ):
        raise SetupError(
            f"{target.name}: sparse or split index is unsupported; inspect before retrying"
        )
    before, after = _tree(target, journal["from"]), _tree(target, journal["to"])
    # Git writes the whole index at once, so after a killed checkout it equals exactly
    # one journaled tree: every path's (mode, object) and no extra or missing entry.
    # Anything else (staged edit, mode change, removal, rename, new or intent-to-add
    # file, conflict stage) was staged by a user and is refused, even when the
    # working-tree file was restored afterwards.
    index = {}
    for record in _git(target, "ls-files", "-s", "-z").split("\0"):
        if record:
            meta, _, path = record.partition("\t")
            mode, object_id, stage = meta.split()
            if stage != "0" or path in index:
                raise SetupError(
                    f"{target.name}: staged changes; refusing to overwrite"
                )
            index[path] = (mode, object_id)
    if index not in (before, after):
        raise SetupError(f"{target.name}: staged changes; refusing to overwrite")
    if any(
        not line.startswith("H ")
        for line in _git(target, "ls-files", "-v").splitlines()
    ):
        raise SetupError(f"{target.name}: hidden index entries are unsupported")
    # With the index equal to one tree and no hidden flags, status lists every
    # working-tree path that differs from that tree (content, absence, extra files
    # and, under core.fileMode, the executable bit); each must match either tree.
    paths = sorted(_changed_paths(target))
    if not paths:
        return []
    try:
        filemode = _git(target, "config", "--bool", "core.fileMode") != "false"
    except SetupError:
        filemode = True  # Git's default when unset
    present = [path for path in paths if (target / path).is_file()]
    hashes = dict(
        zip(
            present,
            _git(
                target,
                "hash-object",
                "--stdin-paths",
                input="".join(path + "\n" for path in present),
            ).splitlines(),
        )
    )
    leftovers = []
    for path in paths:
        location = target / path
        _plain_path(location)
        current = None
        if path in hashes:
            executable = os.stat(location).st_mode & stat.S_IXUSR
            current = ("100755" if executable else "100644", hashes[path])
        if _matches(before.get(path), current, filemode) or _matches(
            after.get(path), current, filemode
        ):
            if current is not None and path not in after:
                leftovers.append(path)
        elif not _checkout_in_progress(
            target, path, current, before, after, journal["to"], filemode
        ):
            raise SetupError(
                f"{target.name}: local changes or ignored files; refusing to overwrite"
            )
    return leftovers


def _checkout_in_progress(target, path, current, before, after, to, filemode):
    """Whether a path differing from both commits is a file Git was replacing.

    Git replaces a changed file by removing it and writing the new content from the
    start, so a kill can leave it absent or holding a prefix of its ``to`` content.
    Only paths that differ between the journaled commits qualify. A user edit that
    deletes such a file or truncates it to a prefix of its new content cannot be told
    apart, but loses nothing: the restored content is exactly that commit's file.
    """
    if (
        path not in after
        or before.get(path) == after[path]
        or after[path][0] not in _FILE_MODES
    ):
        return False
    if current is None:
        return True
    if filemode and current[0] != after[path][0]:
        return False  # Git creates the file with its final mode
    expected = _git(target, "cat-file", "--filters", f"{to}:{path}", binary=True)
    return expected.startswith((target / path).read_bytes())


def _finish_update(target, journal):
    if _git(target, "rev-parse", "HEAD") != journal["to"]:
        raise SetupError("Checkout did not match pin")
    if _git(target, "status", "--porcelain", "--untracked-files=all", "--ignored"):
        raise SetupError(
            f"{target.name}: checkout left changes; inspect before retrying"
        )
    _write_json_atomic(
        target / ".git" / "kapa-setup.json",
        {"url": journal["url"], "commit": journal["to"]},
    )
    (target / ".git" / _JOURNAL).unlink()


def _update(target, pin):
    head = _git(target, "rev-parse", "HEAD")
    # Fetching only adds objects; a stop here leaves the old checkout and marker valid.
    _git(
        target, "fetch", "--no-tags", "--no-recurse-submodules", "origin", pin["commit"]
    )
    _git(target, "cat-file", "-e", pin["commit"] + "^{commit}")
    journal = {
        "tool": "kapa-mcp-setup",
        "url": pin["url"],
        "from": head,
        "to": pin["commit"],
    }
    _write_json_atomic(target / ".git" / _JOURNAL, journal)
    _git(target, "checkout", "--detach", pin["commit"])
    _finish_update(target, journal)


def _resume_update(target, pin):
    """Complete an interrupted update to the journal's ``to`` commit."""
    journal = _read_journal(target, pin)
    leftovers = _resumable_leftovers(target, journal)
    # Stale locks from a killed checkout; writers must be stopped (see setup_workspace).
    for name in _GIT_LOCKS:
        lock = target / ".git" / name
        _plain_path(lock)
        if lock.is_file():
            lock.unlink()
    # Every differing path was verified to hold ``from`` or ``to`` content, so forcing
    # the checkout only rewrites files the interrupted checkout itself left behind.
    _git(target, "checkout", "--force", "--detach", journal["to"])
    for path in leftovers:
        location = target / path
        if location.is_file() and _git(target, "ls-files", "--", path) == "":
            location.unlink()
    _finish_update(target, journal)


# A clone is staged in ``.kapa-setup-<name>-<random>.partial/checkout`` beside its
# target and renamed into place only after the pinned checkout and marker exist, so an
# interrupted run never leaves a half-made target. The staging directory carries the
# tool's own marker; a rerun removes only directories that match both.
_STAGING = re.compile(r"\.kapa-setup-(?P<name>[a-z_]+)-[A-Za-z0-9_]+\.partial")
_STAGING_MARKER = "kapa-setup-staging.json"


def _staging_identity(name):
    return {"tool": "kapa-mcp-setup", "repository": name}


def _remove_stale_staging(workspace, names):
    """Delete interrupted staging directories created by this tool, nothing else."""
    for entry in sorted(workspace.iterdir()):
        match = _STAGING.fullmatch(entry.name)
        if not match or match["name"] not in names:
            continue
        _plain_path(entry)
        if not entry.is_dir():
            raise SetupError(
                f"{entry.name}: unexpected file with installer staging name; inspect before retrying"
            )
        children = list(entry.iterdir())
        if not children:
            entry.rmdir()  # interrupted before the staging marker was written
            continue
        marker = entry / _STAGING_MARKER
        _plain_path(marker)
        try:
            owned = json.loads(marker.read_text("utf-8")) == _staging_identity(
                match["name"]
            )
        except (OSError, ValueError):
            owned = False
        if not owned or any(
            child.name not in {_STAGING_MARKER, "checkout"}
            or (child.name == "checkout" and not child.is_dir())
            for child in children
        ):
            raise SetupError(
                f"{entry.name}: not an installer staging directory; inspect before retrying"
            )

        def walk_error(error):
            raise SetupError("Cannot inspect staging directory for links") from error

        for root, directories, filenames in os.walk(
            entry, followlinks=False, onerror=walk_error
        ):
            for child in directories + filenames:
                _plain_path(Path(root) / child)

        shutil.rmtree(entry, onexc=_writable)


def _writable(function, path, _error):
    os.chmod(path, stat.S_IWRITE)  # Git object files are read-only on Windows
    function(path)


def _refresh_windows_git_directory(checkout, original):
    """Keep Git's original directory object outside the published tree."""
    import ctypes

    metadata = checkout / ".git"
    # Both siblings stay inside the existing installer-owned checkout.
    prepared = checkout.parent / "prepared"
    hidden = metadata.stat().st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN
    # On Windows the original .git can prevent renaming its parent even
    # when empty. Same-volume renames preserve all entries, including
    # read-only objects and config.
    os.rename(metadata, original)
    prepared.mkdir()
    for child in list(original.iterdir()):
        os.rename(child, prepared / child.name)
    if any(original.iterdir()):
        raise SetupError("Git metadata changed during setup")
    if hidden:
        attributes = prepared.stat().st_file_attributes | hidden
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        if not kernel.SetFileAttributesW(str(prepared), attributes):
            raise ctypes.WinError(ctypes.get_last_error())


def _clone(workspace, target, pin):
    staging = Path(
        tempfile.mkdtemp(
            prefix=f".kapa-setup-{target.name}-", suffix=".partial", dir=workspace
        )
    )
    (staging / _STAGING_MARKER).write_text(
        json.dumps(_staging_identity(target.name)) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    checkout = staging / "checkout"
    if os.name == "nt":
        checkout.mkdir()
        checkout = checkout / "repository"
    _git(
        workspace,
        "clone",
        "--no-checkout",
        "--no-recurse-submodules",
        "--",
        pin["url"],
        str(checkout),
    )
    _git(checkout, "checkout", "--detach", pin["commit"])
    if _git(checkout, "rev-parse", "HEAD") != pin["commit"]:
        raise SetupError("Checkout did not match pin")
    (checkout / ".git" / "kapa-setup.json").write_text(
        json.dumps(pin) + "\n", encoding="utf-8", newline="\n"
    )
    if os.name == "nt":
        originals = [checkout.parent / "original.git"]
        _refresh_windows_git_directory(checkout, originals[0])
    # Recheck the target just before the rename: only a missing or empty directory is replaced.
    _plain_path(target)
    if target.exists():
        if not target.is_dir() or any(target.iterdir()):
            raise SetupError(
                f"{target.name}: target appeared during setup; inspect before retrying"
            )
        target.rmdir()
    if os.name == "nt":
        for attempt in range(4):
            os.rename(checkout.parent / "prepared", checkout / ".git")
            try:
                os.rename(checkout, target)
                break
            except OSError as error:
                if attempt == 3 or getattr(error, "winerror", None) not in (5, 32):
                    raise
                _plain_path(target)
                _plain_path(checkout / ".git")
                try:
                    target.lstat()
                except FileNotFoundError:
                    pass
                else:
                    raise SetupError(
                        f"{target.name}: target appeared during setup"
                    ) from error
                original = checkout.parent / f"original-{attempt + 1}.git"
                _refresh_windows_git_directory(checkout, original)
                originals.append(original)
        # Keep the ownership marker until only the marker remains.
        for original in originals:
            original.rmdir()
        checkout.parent.rmdir()
    else:
        os.rename(checkout, target)
    shutil.rmtree(staging, onexc=_writable)


def setup_workspace(workspace, pins, *, update=False, layout=DEFAULT_LAYOUT):
    """Pins injected by tests may refer to local bare remotes, never the network.

    Only the checkouts named by ``pins`` are touched. Interrupted clones are staged
    outside the target and are discarded and redone on the next run; an interrupted
    ``--update`` leaves a tool-owned journal that the next ``--update`` completes.
    """
    try:
        validate_layout(layout)
    except ConfigurationError:
        raise SetupError("Invalid layout") from None
    workspace = Path(os.path.abspath(workspace))
    _plain_path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    pending = []
    for name, pin in pins.items():
        if name not in LAYOUT_REPOSITORIES[layout] or not re.fullmatch(
            r"[0-9a-f]{40}", pin["commit"]
        ):
            raise SetupError("Invalid upstream pin")
        target = workspace / name
        _plain_path(target)
        exists = target.exists() and (not target.is_dir() or any(target.iterdir()))
        action = _check_existing(target, pin, update) if exists else "clone"
        pending.append((target, pin, action))
    _remove_stale_staging(workspace, set(pins))
    for target, pin, action in pending:
        if action is None:
            continue
        if action == "clone":
            _clone(workspace, target, pin)
            continue
        # Recheck immediately before modification. Operators must stop servers
        # and other writers; this is not a hostile concurrent-writer sandbox.
        if _check_existing(target, pin, update) != action:
            raise SetupError(
                f"{target.name}: checkout changed during setup; inspect before retrying"
            )
        if action == "resume":
            _resume_update(target, pin)
            action = _check_existing(target, pin, update)
            if action is None:
                continue
        _update(target, pin)
    return workspace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument(
        "--update",
        action="store_true",
        help="Update clean, installer-managed detached snapshots to bundled pins",
    )
    parser.add_argument(
        "--pins",
        type=Path,
        help="Opt-in pin manifest with an explicit layout tag (default: bundled kapa_exam pins)",
    )
    args = parser.parse_args()
    try:
        layout, pins = load_manifest(args.pins)
        workspace = setup_workspace(
            args.workspace, pins, update=args.update, layout=layout
        )
    except (SetupError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"kapa-mcp-setup: {error}", file=sys.stderr)
        return 2
    # KAPA_LAYOUT is always emitted so a stale value in the shell can never
    # override the layout of the manifest that was just installed.
    values = [
        ("KAPA_WORKSPACE", workspace),
        ("KAPA_JOBS_DIR", workspace / "_kapa_jobs"),
        ("KAPA_LAYOUT", layout),
    ]
    print("# PowerShell")
    for name, value in values:
        print(f"$env:{name} = '" + str(value).replace("'", "''") + "'")
    print("# macOS/Linux")
    for name, value in values:
        print(f"export {name}={shlex.quote(str(value))}")
    print(
        "# Snapshots installed. Preserve dependency warnings; pins do not establish legal accuracy."
    )
    return 0
