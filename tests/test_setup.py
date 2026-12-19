# SPDX-License-Identifier: AGPL-3.0-only
"""Installer tests use only local bare repositories, with no network calls."""

import json
from pathlib import Path
import shlex
import subprocess
import sys

import pytest

from kapa_mcp.setup import SetupError, load_pins, setup_workspace


def git(root, *args):
    return subprocess.check_output(
        ["git", "-c", f"safe.directory={root.as_posix()}", "-C", str(root), *args],
        text=True,
    ).strip()


@pytest.fixture
def upstream(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "no-config"))
    for key in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(key, "Synthetic fixture")
    for key in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(key, "fixture@example.invalid")
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init")
    (source / "document.md").write_text("first\n", encoding="utf-8")
    git(source, "add", ".")
    git(source, "commit", "-m", "fixture one")
    first = git(source, "rev-parse", "HEAD")
    remote = tmp_path / "remote.git"
    git(tmp_path, "clone", "--bare", str(source), str(remote))
    return source, remote, {"kapa_exam": {"url": str(remote), "commit": first}}


def test_manifest():
    assert list(load_pins()) == ["kapa_exam", "kapa_skills", "kapa_knowledge"]


def test_clone_idempotent_update(tmp_path, upstream):
    source, remote, pins = upstream
    workspace = tmp_path / "workspace"
    setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    assert git(target, "rev-parse", "HEAD") == pins["kapa_exam"]["commit"]
    setup_workspace(workspace, pins)
    (source / "document.md").write_text("second\n", encoding="utf-8")
    git(source, "commit", "-am", "fixture two")
    git(source, "push", str(remote), "HEAD:refs/heads/main")
    pins["kapa_exam"]["commit"] = git(source, "rev-parse", "HEAD")
    with pytest.raises(SetupError, match="HEAD differs"):
        setup_workspace(workspace, pins)
    setup_workspace(workspace, pins, update=True)
    assert git(target, "rev-parse", "HEAD") == pins["kapa_exam"]["commit"]
    assert (target / "document.md").read_text() == "second\n"


@pytest.mark.parametrize("update", [False, True])
def test_matching_pin_valid_rerun_is_read_only(tmp_path, upstream, monkeypatch, update):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    marker = target / ".git/kapa-setup.json"
    before = marker.read_bytes(), marker.stat().st_mtime_ns
    assert json.loads(before[0]) == pins["kapa_exam"]
    assert git(target, "branch", "--show-current") == ""
    from kapa_mcp import setup

    original_git = setup._git

    def read_only_git(root, *args):
        assert args[0] not in {"clone", "fetch", "checkout"}
        return original_git(root, *args)

    monkeypatch.setattr(setup, "_git", read_only_git)
    assert setup_workspace(workspace, pins, update=update) == workspace
    assert (marker.read_bytes(), marker.stat().st_mtime_ns) == before


@pytest.mark.parametrize("update", [False, True])
@pytest.mark.parametrize("kind", ["branch", "missing", "corrupt", "wrong-marker"])
def test_matching_pin_requires_managed_detached_state(tmp_path, upstream, update, kind):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    marker = target / ".git/kapa-setup.json"
    if kind == "branch":
        git(target, "switch", "-c", "local-work")
    elif kind == "missing":
        marker.unlink()
    elif kind == "corrupt":
        marker.write_text("{broken", encoding="utf-8")
    else:
        marker.write_text(
            json.dumps({"url": pins["kapa_exam"]["url"], "commit": "0" * 40}),
            encoding="utf-8",
        )
    before = marker.read_bytes() if marker.exists() else None
    message = (
        "modified HEAD or branch"
        if kind in {"branch", "wrong-marker"}
        else "missing or invalid installer marker"
    )
    with pytest.raises(SetupError, match=message):
        setup_workspace(workspace, pins, update=update)
    assert git(target, "rev-parse", "HEAD") == pins["kapa_exam"]["commit"]
    assert (marker.read_bytes() if marker.exists() else None) == before
    assert git(target, "branch", "--show-current") == (
        "local-work" if kind == "branch" else ""
    )


@pytest.mark.parametrize(
    "kind", ["tracked", "untracked", "ignored", "hidden", "skip-worktree"]
)
def test_refuse_changes(tmp_path, upstream, kind):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    if kind in ("hidden", "skip-worktree"):
        flag = "--assume-unchanged" if kind == "hidden" else "--skip-worktree"
        git(target, "update-index", flag, "document.md")
    if kind in ("tracked", "hidden", "skip-worktree"):
        (target / "document.md").write_text("local change", encoding="utf-8")
    else:
        if kind == "ignored":
            (target / ".git/info/exclude").write_text("local.md\n", encoding="utf-8")
        (target / "local.md").write_text("keep me", encoding="utf-8")
    with pytest.raises(SetupError):
        setup_workspace(workspace, pins, update=True)
    changed = target / (
        "document.md" if kind in ("tracked", "hidden", "skip-worktree") else "local.md"
    )
    assert changed.read_text() == (
        "local change" if kind in ("tracked", "hidden", "skip-worktree") else "keep me"
    )


def test_refuse_nonempty_and_wrong_origin(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    target = workspace / "kapa_exam"
    target.mkdir(parents=True)
    (target / "keep.md").write_text("keep", encoding="utf-8")
    with pytest.raises(SetupError, match="non-empty"):
        setup_workspace(workspace, pins)
    (target / "keep.md").unlink()
    setup_workspace(workspace, pins)
    git(target, "remote", "set-url", "origin", str(tmp_path / "other.git"))
    with pytest.raises(SetupError, match="origin"):
        setup_workspace(workspace, pins, update=True)


def test_unmanaged_head_refused(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    git(target, "commit", "--allow-empty", "-m", "local commit")
    with pytest.raises(SetupError, match="modified HEAD"):
        setup_workspace(workspace, pins, update=True)


def test_refuse_symlink_workspace(tmp_path, upstream):
    _, _, pins = upstream
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(SetupError, match="Links"):
        setup_workspace(link, pins)
    assert not list(real.iterdir())


@pytest.mark.parametrize("location", ["marker", "metadata"])
def test_matching_pin_refuses_links(tmp_path, upstream, location):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    marker = target / ".git/kapa-setup.json"
    real = tmp_path / "preserved-marker.json"
    real.write_bytes(marker.read_bytes())
    link = marker if location == "marker" else target / ".git/linked-metadata"
    if location == "marker":
        marker.unlink()
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(SetupError, match="Links"):
        setup_workspace(workspace, pins)
    assert real.read_bytes() == (json.dumps(pins["kapa_exam"]) + "\n").encode()


def _staging(workspace):
    return sorted(
        p.name for p in workspace.iterdir() if p.name.startswith(".kapa-setup-")
    )


def test_failed_marker_write_leaves_no_target_and_retry_completes(
    tmp_path, upstream, monkeypatch
):
    from pathlib import Path

    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    original_write = Path.write_text

    def fail_marker_write(path, *args, **kwargs):
        if path.name == "kapa-setup.json":
            raise OSError("simulated marker write failure")
        return original_write(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "write_text", fail_marker_write)
        with pytest.raises(OSError, match="simulated"):
            setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    assert not target.exists() and len(_staging(workspace)) == 1
    setup_workspace(workspace, pins)
    assert git(target, "rev-parse", "HEAD") == pins["kapa_exam"]["commit"]
    assert (
        json.loads((target / ".git/kapa-setup.json").read_text("utf-8"))
        == pins["kapa_exam"]
    )
    assert _staging(workspace) == []


@pytest.mark.parametrize("stage", ["clone", "checkout", "rename"])
def test_interrupted_clone_resumes(tmp_path, upstream, monkeypatch, stage):
    """A stop at any point before the rename leaves only owned staging; the rerun completes."""
    import os
    from kapa_mcp import setup

    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    if stage == "rename":
        patch_target, original = os, os.rename

        def stop(source, destination):
            if destination == workspace / "kapa_exam":
                raise KeyboardInterrupt("simulated kill before rename")
            original(source, destination)

        name = "rename"
    else:
        patch_target, original = setup, setup._git

        def stop(root, *args):
            result = original(root, *args)
            if args[0] == stage:
                raise KeyboardInterrupt("simulated kill after " + stage)
            return result

        name = "_git"
    with monkeypatch.context() as patch:
        patch.setattr(patch_target, name, stop)
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins)
    target = workspace / "kapa_exam"
    assert not target.exists() and len(_staging(workspace)) == 1
    setup_workspace(workspace, pins)
    assert git(target, "rev-parse", "HEAD") == pins["kapa_exam"]["commit"]
    assert (
        git(target, "status", "--porcelain", "--untracked-files=all", "--ignored") == ""
    )
    assert _staging(workspace) == []
    setup_workspace(
        workspace, pins
    )  # complete checkout: rerun is read-only and accepted


def test_stopped_after_rename_cleans_staging(tmp_path, upstream, monkeypatch):
    import shutil

    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    with monkeypatch.context() as patch:
        patch.setattr(
            shutil, "rmtree", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt())
        )
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins)
    assert (workspace / "kapa_exam/.git/kapa-setup.json").is_file() and len(
        _staging(workspace)
    ) == 1
    setup_workspace(workspace, pins)
    assert _staging(workspace) == []


@pytest.mark.parametrize("kind", ["no-marker", "foreign-marker", "extra-file", "file"])
def test_foreign_staging_lookalikes_are_refused_and_kept(tmp_path, upstream, kind):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    lookalike = workspace / ".kapa-setup-kapa_exam-abc123.partial"
    if kind == "file":
        lookalike.write_text("keep", encoding="utf-8")
    else:
        lookalike.mkdir()
        (lookalike / "keep.md").write_text("keep", encoding="utf-8")
        if kind != "no-marker":
            identity = {
                "tool": "kapa-mcp-setup",
                "repository": "kapa_exam" if kind == "extra-file" else "other",
            }
            (lookalike / "kapa-setup-staging.json").write_text(
                json.dumps(identity), encoding="utf-8"
            )
    with pytest.raises(SetupError, match="staging|inspect"):
        setup_workspace(workspace, pins)
    assert lookalike.exists() and not (workspace / "kapa_exam").exists()
    keep = lookalike if kind == "file" else lookalike / "keep.md"
    assert keep.read_text("utf-8") == "keep"


def test_unrelated_and_other_repository_staging_untouched(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    other = (
        workspace / ".kapa-setup-kapa_skills-abc.partial"
    )  # not in the requested pins
    unrelated = workspace / ".kapa-setup-notes"
    for path in (other, unrelated):
        path.mkdir()
        (path / "keep.md").write_text("keep", encoding="utf-8")
    setup_workspace(workspace, pins)
    assert (other / "keep.md").read_text("utf-8") == "keep" and (
        unrelated / "keep.md"
    ).read_text("utf-8") == "keep"


def test_interrupted_staging_does_not_bypass_preflight(tmp_path, upstream, monkeypatch):
    """Stale staging is removed only after every target passed its safety checks."""
    from kapa_mcp import setup

    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    original = setup._git
    with monkeypatch.context() as patch:
        patch.setattr(
            setup,
            "_git",
            lambda root, *args: (
                original(root, *args),
                args[0] == "checkout" and (_ for _ in ()).throw(KeyboardInterrupt()),
            )[0],
        )
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins)
    staged = _staging(workspace)
    target = workspace / "kapa_exam"
    target.mkdir()
    (target / "keep.md").write_text("keep", encoding="utf-8")
    with pytest.raises(SetupError, match="non-empty"):
        setup_workspace(workspace, pins)
    assert (
        _staging(workspace) == staged
        and (target / "keep.md").read_text("utf-8") == "keep"
    )


def test_preflight_rejects_before_cloning(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    target = workspace / "kapa_skills"
    target.mkdir(parents=True)
    (target / "keep.md").write_text("keep", encoding="utf-8")
    pins["kapa_skills"] = dict(pins["kapa_exam"])
    with pytest.raises(SetupError):
        setup_workspace(workspace, pins)
    assert not (workspace / "kapa_exam").exists()


def test_invalid_pin_and_failed_clone_preserve_files(tmp_path, upstream):
    _, _, pins = upstream
    pins["kapa_exam"]["commit"] = "0" * 40
    with pytest.raises(SetupError):
        setup_workspace(tmp_path / "workspace", pins)
    # The failed clone stays in owned staging until the next run; no target is left half-made.
    assert not (tmp_path / "workspace/kapa_exam").exists()
    assert len(_staging(tmp_path / "workspace")) == 1
    pins["kapa_exam"]["commit"] = "--bad"
    with pytest.raises(SetupError, match="Invalid"):
        setup_workspace(tmp_path / "other", pins)


def test_old_checkouts_are_never_touched(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    old = workspace / "kapa_edu_1"
    old.mkdir(parents=True)
    (old / "keep.md").write_text("keep", encoding="utf-8")
    setup_workspace(workspace, pins)
    assert [p.name for p in old.iterdir()] == ["keep.md"]
    assert (old / "keep.md").read_text("utf-8") == "keep"


def test_layout_rejects_foreign_repositories(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / "workspace"
    with pytest.raises(SetupError, match="Invalid upstream pin"):
        setup_workspace(workspace, {"kapa_edu_1": pins["kapa_exam"]})
    for layout in ("legacy", "kapa_exam"):
        with pytest.raises(SetupError, match="Invalid layout"):
            setup_workspace(workspace, pins, layout=layout)
    assert (
        not (workspace / "kapa_exam").exists()
        and not (workspace / "kapa_edu_1").exists()
    )


def _manifest(tmp_path, layout, names=("kapa_exam", "kapa_skills", "kapa_knowledge")):
    manifest = tmp_path / "pins.json"
    manifest.write_text(
        json.dumps(
            {
                "layout": layout,
                "repositories": {
                    name: {
                        "url": f"https://github.com/kapanet-dev/{name}",
                        "commit": "b" * 40,
                    }
                    for name in names
                },
            }
        ),
        encoding="utf-8",
    )
    return manifest


@pytest.mark.parametrize("layout", [None, "kapa_exam-first-second-shared"])
def test_main_prints_layout(tmp_path, monkeypatch, capsys, layout):
    from kapa_mcp import setup

    calls = []
    monkeypatch.setattr(
        setup,
        "setup_workspace",
        lambda workspace, pins, **kw: calls.append((pins, kw)) or workspace,
    )
    argv = ["kapa-mcp-setup", "--workspace", str(tmp_path / "workspace")]
    if layout:
        argv += ["--pins", str(_manifest(tmp_path, layout))]
    monkeypatch.setattr("sys.argv", argv)
    assert setup.main() == 0
    output = capsys.readouterr().out
    expected = "kapa_exam-first-second-shared"
    assert calls[0][1]["layout"] == expected
    assert set(calls[0][0]) == {"kapa_exam", "kapa_skills", "kapa_knowledge"}
    assert (
        f"$env:KAPA_LAYOUT = '{expected}'" in output
        and f"export KAPA_LAYOUT={expected}" in output
    )


def test_main_rejects_removed_legacy_manifest(tmp_path, monkeypatch, capsys):
    from kapa_mcp import setup

    monkeypatch.setattr(
        setup, "setup_workspace", lambda *a, **k: pytest.fail("must not set up")
    )
    manifest = _manifest(
        tmp_path,
        "legacy",
        ("kapa_edu_1", "kapa_edu_2", "kapa_skills", "kapa_knowledge"),
    )
    monkeypatch.setattr(
        "sys.argv",
        ["kapa-mcp-setup", "--workspace", str(tmp_path / "w"), "--pins", str(manifest)],
    )
    assert setup.main() == 2
    assert "unknown layout tag" in capsys.readouterr().err


def _apply_output(output, env):
    # Emulates the POSIX lines of the printed configuration over an existing env.
    for line in output.splitlines():
        if line.startswith("export "):
            name, _, value = line[len("export ") :].partition("=")
            env[name] = shlex.split(value)[0]
    return env


@pytest.mark.parametrize("manifest_layout", [None, "kapa_exam-first-second-shared"])
def test_applied_setup_output_overrides_stale_layout(
    tmp_path, monkeypatch, capsys, manifest_layout
):
    from kapa_mcp import setup
    from kapa_mcp.config import Settings

    (tmp_path / "workspace" / "_kapa_jobs").mkdir(parents=True)
    monkeypatch.setattr(
        setup, "setup_workspace", lambda workspace, pins, **kw: workspace
    )
    argv = ["kapa-mcp-setup", "--workspace", str(tmp_path / "workspace")]
    if manifest_layout:
        argv += ["--pins", str(_manifest(tmp_path, manifest_layout))]
    monkeypatch.setattr("sys.argv", argv)
    assert setup.main() == 0
    # A stale KAPA_LAYOUT=legacy in the shell is replaced by the printed value.
    env = _apply_output(capsys.readouterr().out, {"KAPA_LAYOUT": "legacy"})
    for name in ("KAPA_WORKSPACE", "KAPA_JOBS_DIR", "KAPA_LAYOUT"):
        monkeypatch.setenv(name, env[name])
    assert Settings.from_env().layout == "kapa_exam-first-second-shared"


def test_main_rejects_manifest_without_layout(tmp_path, monkeypatch, capsys):
    from kapa_mcp import setup

    monkeypatch.setattr(
        setup, "setup_workspace", lambda *a, **k: pytest.fail("must not set up")
    )
    manifest = tmp_path / "pins.json"
    manifest.write_text(json.dumps({"repositories": {}}), encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        ["kapa-mcp-setup", "--workspace", str(tmp_path / "w"), "--pins", str(manifest)],
    )
    assert setup.main() == 2
    assert "layout" in capsys.readouterr().err


def _advance(source, remote):
    """A second upstream commit that modifies, adds and deletes files."""
    (source / "document.md").write_text("second\n", encoding="utf-8")
    (source / "added.md").write_text("added\n", encoding="utf-8")
    git(source, "rm", "-q", "removed.md")
    git(source, "add", ".")
    git(source, "commit", "-m", "fixture two")
    git(source, "push", "-q", str(remote), "HEAD:refs/heads/main")
    return git(source, "rev-parse", "HEAD")


@pytest.fixture
def installed(tmp_path, upstream):
    """An installed snapshot whose upstream has a newer pin with mixed changes."""
    source, remote, pins = upstream
    (source / "removed.md").write_text("removed\n", encoding="utf-8")
    (source / "stable.md").write_text("stable\n", encoding="utf-8")
    git(source, "add", ".")
    git(source, "commit", "-m", "fixture with removable file")
    git(source, "push", "-q", str(remote), "HEAD:refs/heads/main")
    pins["kapa_exam"]["commit"] = git(source, "rev-parse", "HEAD")
    workspace = tmp_path / "workspace"
    setup_workspace(workspace, pins)
    old = pins["kapa_exam"]["commit"]
    new = dict(pins["kapa_exam"], commit=_advance(source, remote))
    return workspace, workspace / "kapa_exam", old, {"kapa_exam": new}


def _journal(target):
    return target / ".git/kapa-setup-update.json"


def _assert_updated(target, pins):
    assert git(target, "rev-parse", "HEAD") == pins["kapa_exam"]["commit"]
    assert (
        git(target, "status", "--porcelain", "--untracked-files=all", "--ignored") == ""
    )
    assert git(target, "branch", "--show-current") == ""
    assert (
        json.loads((target / ".git/kapa-setup.json").read_text("utf-8"))
        == pins["kapa_exam"]
    )
    assert not _journal(target).exists()
    assert (target / "document.md").read_text("utf-8") == "second\n"
    assert (target / "added.md").read_text("utf-8") == "added\n"
    assert not (target / "removed.md").exists()


def _half_checkout(target, old, new, *, lock=True):
    """Emulate a kill inside ``git checkout``: worktree partly new, index/HEAD old."""
    git(target, "fetch", "-q", "origin", new)  # the update fetched before checking out
    git(target, "checkout", "-q", "--detach", new)
    git(target, "update-ref", "--no-deref", "HEAD", old)
    git(target, "read-tree", old)
    (target / "removed.md").write_text("removed\n", encoding="utf-8")  # not yet deleted
    (target / "document.md").write_text(
        "first\n", encoding="utf-8"
    )  # not yet rewritten
    if lock:
        (target / ".git/index.lock").write_bytes(b"")


@pytest.mark.parametrize(
    "stage",
    [
        "during-fetch",
        "after-fetch",
        "before-checkout",
        "during-checkout",
        "after-checkout",
        "after-marker",
    ],
)
def test_interrupted_update_resumes(installed, monkeypatch, stage):
    """A stop at any update step leaves a state the next ``--update`` completes."""
    from kapa_mcp import setup

    workspace, target, old, pins = installed
    original_git, original_write = setup._git, setup._write_json_atomic

    def stopping_git(root, *args, **kwargs):
        if stage == "during-fetch" and args[0] == "fetch":
            raise KeyboardInterrupt("simulated kill during fetch")
        if stage in {"before-checkout", "during-checkout"} and args[0] == "checkout":
            if stage == "during-checkout":
                _half_checkout(target, old, pins["kapa_exam"]["commit"])
            raise KeyboardInterrupt("simulated kill in checkout")
        result = original_git(root, *args, **kwargs)
        if (stage, args[0]) in {
            ("after-fetch", "fetch"),
            ("after-checkout", "checkout"),
        }:
            raise KeyboardInterrupt("simulated kill after " + args[0])
        return result

    def stopping_write(path, data):
        original_write(path, data)
        if stage == "after-marker" and path.name == "kapa-setup.json":
            raise KeyboardInterrupt("simulated kill before journal removal")

    with monkeypatch.context() as patch:
        patch.setattr(setup, "_git", stopping_git)
        patch.setattr(setup, "_write_json_atomic", stopping_write)
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins, update=True)
    journaled = stage not in {"during-fetch", "after-fetch"}
    assert _journal(target).exists() == journaled
    if journaled:
        with pytest.raises(SetupError, match="rerun with --update"):
            setup_workspace(workspace, pins)
    else:  # the old checkout and marker are intact
        assert git(target, "rev-parse", "HEAD") == old
        assert (
            git(target, "status", "--porcelain", "--untracked-files=all", "--ignored")
            == ""
        )
    setup_workspace(workspace, pins, update=True)
    _assert_updated(target, pins)
    setup_workspace(workspace, pins)  # finished: an ordinary rerun accepts it


def _write_journal(target, old, pins):
    _journal(target).write_text(
        json.dumps(
            {
                "tool": "kapa-mcp-setup",
                "url": pins["kapa_exam"]["url"],
                "from": old,
                "to": pins["kapa_exam"]["commit"],
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    "kind",
    [
        "edited-changed-file",
        "edited-removed-file",
        "edited-stable-file",
        "deleted-stable-file",
        "new-file",
        "ignored-file",
    ],
)
def test_interrupted_update_still_refuses_user_changes(installed, kind):
    workspace, target, old, pins = installed
    _half_checkout(target, old, pins["kapa_exam"]["commit"])
    _write_journal(target, old, pins)
    if kind == "ignored-file":
        (target / ".git/info/exclude").write_text("local.md\n", encoding="utf-8")
    name = {
        "edited-changed-file": "document.md",
        "edited-removed-file": "removed.md",
        "edited-stable-file": "stable.md",
        "deleted-stable-file": "stable.md",
    }.get(kind, "local.md")
    path = target / name
    if kind == "deleted-stable-file":
        path.unlink()
    else:
        path.write_text("user edit\n", encoding="utf-8")
    journal = _journal(target).read_bytes()
    with pytest.raises(SetupError, match="local changes"):
        setup_workspace(workspace, pins, update=True)
    if kind == "deleted-stable-file":
        assert not path.exists()
    else:
        assert path.read_text("utf-8") == "user edit\n"
    assert (
        _journal(target).read_bytes() == journal
        and git(target, "rev-parse", "HEAD") == old
    )
    # Once the user reverts their change the interrupted update completes.
    original = {
        "document.md": "first\n",
        "removed.md": "removed\n",
        "stable.md": "stable\n",
    }
    if name in original:
        path.write_text(original[name], encoding="utf-8")
    else:
        path.unlink()
    setup_workspace(workspace, pins, update=True)
    _assert_updated(target, pins)


def test_interrupted_update_refuses_restored_staged_edit(installed):
    """A staged edit hidden by restoring the working-tree file (``MM``) is kept."""
    workspace, target, old, pins = installed
    _half_checkout(target, old, pins["kapa_exam"]["commit"], lock=False)
    _write_journal(target, old, pins)
    document = target / "document.md"
    document.write_text("user edit\n", encoding="utf-8")
    git(target, "add", "document.md")
    document.write_text("first\n", encoding="utf-8")
    staged = git(target, "ls-files", "-s", "document.md")
    with pytest.raises(SetupError, match="staged"):
        setup_workspace(workspace, pins, update=True)
    assert git(target, "ls-files", "-s", "document.md") == staged
    assert git(target, "show", ":document.md") == "user edit"
    assert _journal(target).exists() and git(target, "rev-parse", "HEAD") == old


@pytest.mark.parametrize("name", ["document.md", "stable.md"])
def test_interrupted_update_refuses_staged_mode_change(installed, name):
    """A staged executable-bit change (same content) is refused and kept."""
    workspace, target, old, pins = installed
    _half_checkout(target, old, pins["kapa_exam"]["commit"], lock=False)
    _write_journal(target, old, pins)
    git(target, "update-index", "--chmod=+x", name)
    staged = git(target, "ls-files", "-s", name)
    assert staged.startswith("100755 ")
    with pytest.raises(SetupError, match="staged"):
        setup_workspace(workspace, pins, update=True)
    assert git(target, "ls-files", "-s", name) == staged
    assert _journal(target).exists() and git(target, "rev-parse", "HEAD") == old


_INDEX_CASES = {
    "staged-removal": "staged",
    "staged-rename": "staged",
    "staged-new-file": "staged",
    "intent-to-add": "staged",
    "conflict-stages": "staged",
    "skip-worktree": "hidden",
    "assume-unchanged": "hidden",
    "sparse-checkout": "sparse",
    "split-index": "split",
}


@pytest.mark.parametrize("kind", sorted(_INDEX_CASES))
def test_interrupted_update_refuses_index_states(installed, kind):
    """Every index state other than exactly one journaled tree is refused and kept."""
    workspace, target, old, pins = installed
    _half_checkout(target, old, pins["kapa_exam"]["commit"], lock=False)
    _write_journal(target, old, pins)
    if kind == "staged-removal":
        git(target, "rm", "-q", "--cached", "stable.md")
    elif kind == "staged-rename":
        git(target, "mv", "stable.md", "moved.md")
    elif kind in {"staged-new-file", "intent-to-add"}:
        (target / "local.md").write_text("keep me\n", encoding="utf-8")
        git(target, "add", *(["-N"] if kind == "intent-to-add" else []), "local.md")
    elif kind == "conflict-stages":
        blob = git(target, "rev-parse", f"{old}:stable.md")
        git(target, "update-index", "--force-remove", "stable.md")
        subprocess.run(
            ["git", "-C", str(target), "update-index", "--index-info"],
            check=True,
            text=True,
            input="".join(f"100644 {blob} {stage}\tstable.md\n" for stage in (1, 2, 3)),
        )
    elif kind in {"skip-worktree", "assume-unchanged"}:
        git(target, "update-index", f"--{kind}", "stable.md")
    elif kind == "sparse-checkout":
        git(target, "config", "core.sparseCheckout", "true")
    else:
        git(target, "update-index", "--split-index")
    index = git(target, "ls-files", "-s"), git(target, "ls-files", "-v")
    files = {
        path.name: path.read_bytes() for path in target.iterdir() if path.is_file()
    }
    with pytest.raises(SetupError, match=_INDEX_CASES[kind]):
        setup_workspace(workspace, pins, update=True)
    assert (git(target, "ls-files", "-s"), git(target, "ls-files", "-v")) == index
    assert {
        path.name: path.read_bytes() for path in target.iterdir() if path.is_file()
    } == files
    assert _journal(target).exists() and git(target, "rev-parse", "HEAD") == old


def test_interrupted_update_refuses_working_tree_mode_change(installed):
    """Where Git tracks the executable bit, an unstaged mode change is refused and kept."""
    import os

    workspace, target, old, pins = installed
    if git(target, "config", "--bool", "core.fileMode") != "true":
        pytest.skip("core.fileMode is false on this platform")
    _half_checkout(target, old, pins["kapa_exam"]["commit"], lock=False)
    _write_journal(target, old, pins)
    stable = target / "stable.md"
    os.chmod(stable, 0o755)
    with pytest.raises(SetupError, match="local changes"):
        setup_workspace(workspace, pins, update=True)
    assert os.stat(stable).st_mode & 0o100 and _journal(target).exists()


@pytest.mark.parametrize("state", ["absent", "empty", "truncated"])
def test_interrupted_update_resumes_file_being_replaced(installed, state):
    """A changed file left absent or partly written by a killed checkout is completed."""
    workspace, target, old, pins = installed
    _half_checkout(target, old, pins["kapa_exam"]["commit"])
    _write_journal(target, old, pins)
    document = target / "document.md"
    if state == "absent":
        document.unlink()
    else:
        document.write_bytes(b"" if state == "empty" else b"sec")
    setup_workspace(workspace, pins, update=True)
    _assert_updated(target, pins)


def test_interrupted_update_refuses_non_prefix_partial_content(installed):
    """Content that is not a prefix of the new file cannot come from the checkout."""
    workspace, target, old, pins = installed
    _half_checkout(target, old, pins["kapa_exam"]["commit"])
    _write_journal(target, old, pins)
    document = target / "document.md"
    document.write_bytes(b"seX")
    with pytest.raises(SetupError, match="local changes"):
        setup_workspace(workspace, pins, update=True)
    assert document.read_bytes() == b"seX" and _journal(target).exists()


@pytest.mark.parametrize(
    "kind", ["corrupt", "foreign-tool", "other-url", "unknown-commit", "branch"]
)
def test_invalid_update_journal_refused_and_kept(installed, kind):
    workspace, target, old, pins = installed
    new = pins["kapa_exam"]["commit"]
    journal = {
        "tool": "kapa-mcp-setup",
        "url": pins["kapa_exam"]["url"],
        "from": old,
        "to": new,
    }
    if kind == "foreign-tool":
        journal["tool"] = "other"
    elif kind == "other-url":
        journal["url"] = "https://example.invalid/repo"
    elif kind == "unknown-commit":
        journal["to"] = "c" * 40
    elif kind == "branch":
        git(target, "switch", "-q", "-c", "local-work")
    text = "{broken" if kind == "corrupt" else json.dumps(journal)
    _journal(target).write_text(text, encoding="utf-8")
    with pytest.raises(SetupError, match="journal|branch"):
        setup_workspace(workspace, pins, update=True)
    assert _journal(target).read_text("utf-8") == text
    assert git(target, "rev-parse", "HEAD") == old


def test_interrupted_update_completes_then_moves_to_newer_pin(installed, monkeypatch):
    """A rerun with a newer pin finishes the journaled update, then updates again."""
    from kapa_mcp import setup

    workspace, target, old, pins = installed
    original_git = setup._git

    def stop(root, *args, **kwargs):
        if args[0] == "checkout":
            _half_checkout(target, old, pins["kapa_exam"]["commit"], lock=False)
            raise KeyboardInterrupt("simulated kill in checkout")
        return original_git(root, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(setup, "_git", stop)
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins, update=True)
    source = Path(pins["kapa_exam"]["url"]).parent / "source"
    (source / "document.md").write_text("third\n", encoding="utf-8")
    git(source, "commit", "-qam", "fixture three")
    git(source, "push", "-q", pins["kapa_exam"]["url"], "HEAD:refs/heads/main")
    newer = {
        "kapa_exam": dict(pins["kapa_exam"], commit=git(source, "rev-parse", "HEAD"))
    }
    setup_workspace(workspace, newer, update=True)
    assert git(target, "rev-parse", "HEAD") == newer["kapa_exam"]["commit"]
    assert (target / "document.md").read_text("utf-8") == "third\n"
    assert (
        json.loads((target / ".git/kapa-setup.json").read_text("utf-8"))
        == newer["kapa_exam"]
    )
    assert not _journal(target).exists()
    assert (
        git(target, "status", "--porcelain", "--untracked-files=all", "--ignored") == ""
    )


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Git metadata")
def test_refresh_git_before_publish(tmp_path, upstream, monkeypatch):
    import os
    import stat

    pins = upstream[2]
    target = tmp_path / "kapa_exam"
    rename = os.rename
    observed = []

    def simulate_lock(source, destination):
        if source.name == ".git":
            assert (source / "kapa-setup.json").is_file()
            observed.append(source.stat())
        if destination.name == ".git":
            assert source == destination.parent.parent / "prepared"
            assert (source / "HEAD").is_file()
            observed.append(source.stat())
        if destination == target:
            current = (source / ".git").stat()
            old = observed[0]
            if current.st_ino == old.st_ino:
                raise PermissionError("original Git directory blocks parent rename")
            assert (
                not (current.st_file_attributes ^ old.st_file_attributes)
                & stat.FILE_ATTRIBUTE_HIDDEN
            )
            assert not list(source.glob(".kapa-git-*"))
            assert source.name == "repository"
            assert source.parent.name == "checkout"
            original = source.parent / "original.git"
            assert original.stat().st_ino == old.st_ino
            assert not any(original.iterdir())
            assert current.st_ino == observed[1].st_ino
            assert not target.exists()
            assert (source / ".git/kapa-setup.json").is_file()
        rename(source, destination)

    monkeypatch.setattr(os, "rename", simulate_lock)
    setup_workspace(tmp_path, pins)
    assert len(observed) == 2
    assert git(target, "rev-parse", "HEAD") == pins["kapa_exam"]["commit"]
    assert git(target, "status", "--porcelain") == ""
    assert not _staging(tmp_path)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Git metadata")
def test_interrupted_metadata_move(tmp_path, upstream, monkeypatch):
    import os

    rename = os.rename

    def interrupt(source, destination):
        rename(source, destination)
        if source.parent.name == "original.git":
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(os, "rename", interrupt)
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(tmp_path, upstream[2])
    assert not (tmp_path / "kapa_exam").exists()
    setup_workspace(tmp_path, upstream[2])
    assert git(tmp_path / "kapa_exam", "status", "--porcelain") == ""
    assert not _staging(tmp_path)


@pytest.mark.parametrize("kind", ["file", "directory", "checkout-file"])
def test_legacy_marker_never_owns_extra_data(tmp_path, kind):
    from kapa_mcp import setup

    stage = tmp_path / ".kapa-setup-kapa_exam-test.partial"
    stage.mkdir()
    (stage / "kapa-setup-staging.json").write_text(
        json.dumps({"tool": "kapa-mcp-setup", "repository": "kapa_exam"}),
        encoding="utf-8",
    )
    data = stage / ("checkout" if kind == "checkout-file" else "original.git")
    if kind == "directory":
        data.mkdir()
        data = data / "keep"
    data.write_bytes(b"personal")
    with pytest.raises(SetupError, match="inspect"):
        setup._remove_stale_staging(tmp_path, {"kapa_exam"})
    assert data.read_bytes() == b"personal"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Git metadata")
@pytest.mark.parametrize("blocked", [".git", "prepared", "repository"])
def test_metadata_rename_denied(tmp_path, upstream, monkeypatch, blocked):
    import os

    rename = os.rename
    target = tmp_path / "kapa_exam"

    def deny(source, destination):
        if source.name == blocked:
            raise PermissionError("metadata locked")
        rename(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(os, "rename", deny)
        with pytest.raises(PermissionError, match="metadata locked"):
            setup_workspace(tmp_path, upstream[2])
    assert not target.exists()
    checkout = tmp_path / _staging(tmp_path)[0] / "checkout"
    metadata = checkout / ("prepared" if blocked == "prepared" else "repository/.git")
    assert (metadata / "HEAD").is_file()
    assert (metadata / "kapa-setup.json").is_file()
    setup_workspace(tmp_path, upstream[2])
    assert git(target, "rev-parse", "HEAD") == upstream[2]["kapa_exam"]["commit"]
    assert not _staging(tmp_path)


def test_final_cleanup_denied_then_resume(tmp_path, upstream, monkeypatch):
    import shutil
    from kapa_mcp import setup

    target = tmp_path / "kapa_exam"

    def deny(stage, **kwargs):
        assert target.is_dir()
        (stage / "kapa-setup-staging.json").unlink()
        raise PermissionError("cleanup locked")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "rmtree", deny)
        with pytest.raises(PermissionError, match="cleanup locked"):
            setup_workspace(tmp_path, upstream[2])
    assert not list((tmp_path / _staging(tmp_path)[0]).iterdir())
    assert git(target, "status", "--porcelain") == ""
    monkeypatch.setattr(setup, "_clone", lambda *args: pytest.fail("recloned"))
    setup_workspace(tmp_path, upstream[2])
    assert git(target, "rev-parse", "HEAD") == upstream[2]["kapa_exam"]["commit"]
    assert not _staging(tmp_path)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Git metadata")
@pytest.mark.parametrize("mode", ["success", "limit", "appeared", "other", "unsafe"])
def test_windows_publish_retry(tmp_path, upstream, monkeypatch, mode):
    import os
    from kapa_mcp import setup

    target = tmp_path / "kapa_exam"
    rename = os.rename
    plain = setup._plain_path
    seen = set()
    attempts = 0

    def check(path):
        if mode == "unsafe" and attempts and path == target:
            raise SetupError("unsafe path")
        plain(path)

    def publish(source, destination):
        nonlocal attempts
        if destination != target:
            return rename(source, destination)
        attempts += 1
        originals = list(source.parent.glob("original*.git"))
        assert len(originals) == attempts
        assert {p.stat().st_ino for p in originals} == seen | {
            (source.parent / "original.git").stat().st_ino
        }
        current = (source / ".git").stat().st_ino
        assert current not in seen
        seen.add(current)
        if mode == "success" and attempts == 4:
            return rename(source, destination)
        if mode == "appeared":
            target.mkdir()
        code = 87 if mode == "other" else (5 if attempts % 2 else 32)
        raise OSError(0, "publish denied", None, code)

    monkeypatch.setattr(os, "rename", publish)
    monkeypatch.setattr(setup, "_plain_path", check)
    if mode == "success":
        setup_workspace(tmp_path, upstream[2])
        assert not _staging(tmp_path)
        assert git(target, "rev-parse", "HEAD") == upstream[2]["kapa_exam"]["commit"]
        assert git(target, "status", "--porcelain") == ""
    else:
        with pytest.raises(SetupError if mode in ("appeared", "unsafe") else OSError):
            setup_workspace(tmp_path, upstream[2])
        assert target.exists() == (mode == "appeared")
        if target.exists():
            assert not list(target.iterdir())
    assert attempts == (4 if mode in ("limit", "success") else 1)
