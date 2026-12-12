# SPDX-License-Identifier: AGPL-3.0-only
"""Installer tests use only local bare repositories, with no network calls."""
import json
from pathlib import Path
import shlex
import subprocess

import pytest

from kapa_mcp.setup import SetupError, load_pins, setup_workspace


def git(root, *args):
    return subprocess.check_output(
        ['git', '-c', f'safe.directory={root.as_posix()}', '-C', str(root), *args],
        text=True).strip()


@pytest.fixture
def upstream(tmp_path, monkeypatch):
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', str(tmp_path / 'no-config'))
    for key in ('GIT_AUTHOR_NAME', 'GIT_COMMITTER_NAME'):
        monkeypatch.setenv(key, 'Synthetic fixture')
    for key in ('GIT_AUTHOR_EMAIL', 'GIT_COMMITTER_EMAIL'):
        monkeypatch.setenv(key, 'fixture@example.invalid')
    source = tmp_path / 'source'
    source.mkdir()
    git(source, 'init')
    (source / 'document.md').write_text('first\n', encoding='utf-8')
    git(source, 'add', '.')
    git(source, 'commit', '-m', 'fixture one')
    first = git(source, 'rev-parse', 'HEAD')
    remote = tmp_path / 'remote.git'
    git(tmp_path, 'clone', '--bare', str(source), str(remote))
    return source, remote, {'kapa_exam': {'url': str(remote), 'commit': first}}


def test_manifest():
    assert list(load_pins()) == ['kapa_exam', 'kapa_skills', 'kapa_knowledge']


def test_clone_idempotent_update(tmp_path, upstream):
    source, remote, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_exam']['commit']
    setup_workspace(workspace, pins)
    (source / 'document.md').write_text('second\n', encoding='utf-8')
    git(source, 'commit', '-am', 'fixture two')
    git(source, 'push', str(remote), 'HEAD:refs/heads/main')
    pins['kapa_exam']['commit'] = git(source, 'rev-parse', 'HEAD')
    with pytest.raises(SetupError, match='HEAD differs'):
        setup_workspace(workspace, pins)
    setup_workspace(workspace, pins, update=True)
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_exam']['commit']
    assert (target / 'document.md').read_text() == 'second\n'


@pytest.mark.parametrize('update', [False, True])
def test_matching_pin_valid_rerun_is_read_only(tmp_path, upstream, monkeypatch, update):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    marker = target / '.git/kapa-setup.json'
    before = marker.read_bytes(), marker.stat().st_mtime_ns
    assert json.loads(before[0]) == pins['kapa_exam']
    assert git(target, 'branch', '--show-current') == ''
    from kapa_mcp import setup
    original_git = setup._git

    def read_only_git(root, *args):
        assert args[0] not in {'clone', 'fetch', 'checkout'}
        return original_git(root, *args)

    monkeypatch.setattr(setup, '_git', read_only_git)
    assert setup_workspace(workspace, pins, update=update) == workspace
    assert (marker.read_bytes(), marker.stat().st_mtime_ns) == before


@pytest.mark.parametrize('update', [False, True])
@pytest.mark.parametrize('kind', ['branch', 'missing', 'corrupt', 'wrong-marker'])
def test_matching_pin_requires_managed_detached_state(tmp_path, upstream, update, kind):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    marker = target / '.git/kapa-setup.json'
    if kind == 'branch':
        git(target, 'switch', '-c', 'local-work')
    elif kind == 'missing':
        marker.unlink()
    elif kind == 'corrupt':
        marker.write_text('{broken', encoding='utf-8')
    else:
        marker.write_text(json.dumps({'url': pins['kapa_exam']['url'], 'commit': '0' * 40}),
                          encoding='utf-8')
    before = marker.read_bytes() if marker.exists() else None
    message = 'modified HEAD or branch' if kind in {'branch', 'wrong-marker'} else 'missing or invalid installer marker'
    with pytest.raises(SetupError, match=message):
        setup_workspace(workspace, pins, update=update)
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_exam']['commit']
    assert (marker.read_bytes() if marker.exists() else None) == before
    assert git(target, 'branch', '--show-current') == ('local-work' if kind == 'branch' else '')


@pytest.mark.parametrize('kind', ['tracked', 'untracked', 'ignored', 'hidden', 'skip-worktree'])
def test_refuse_changes(tmp_path, upstream, kind):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    if kind in ('hidden', 'skip-worktree'):
        flag = '--assume-unchanged' if kind == 'hidden' else '--skip-worktree'
        git(target, 'update-index', flag, 'document.md')
    if kind in ('tracked', 'hidden', 'skip-worktree'):
        (target / 'document.md').write_text('local change', encoding='utf-8')
    else:
        if kind == 'ignored':
            (target / '.git/info/exclude').write_text('local.md\n', encoding='utf-8')
        (target / 'local.md').write_text('keep me', encoding='utf-8')
    with pytest.raises(SetupError):
        setup_workspace(workspace, pins, update=True)
    changed = target / ('document.md' if kind in ('tracked', 'hidden', 'skip-worktree') else 'local.md')
    assert changed.read_text() == ('local change' if kind in ('tracked', 'hidden', 'skip-worktree') else 'keep me')


def test_refuse_nonempty_and_wrong_origin(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    target = workspace / 'kapa_exam'
    target.mkdir(parents=True)
    (target / 'keep.md').write_text('keep', encoding='utf-8')
    with pytest.raises(SetupError, match='non-empty'):
        setup_workspace(workspace, pins)
    (target / 'keep.md').unlink()
    setup_workspace(workspace, pins)
    git(target, 'remote', 'set-url', 'origin', str(tmp_path / 'other.git'))
    with pytest.raises(SetupError, match='origin'):
        setup_workspace(workspace, pins, update=True)


def test_unmanaged_head_refused(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    git(target, 'commit', '--allow-empty', '-m', 'local commit')
    with pytest.raises(SetupError, match='modified HEAD'):
        setup_workspace(workspace, pins, update=True)


def test_refuse_symlink_workspace(tmp_path, upstream):
    _, _, pins = upstream
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'link'
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip('symlink creation unavailable')
    with pytest.raises(SetupError, match='Links'):
        setup_workspace(link, pins)
    assert not list(real.iterdir())


@pytest.mark.parametrize('location', ['marker', 'metadata'])
def test_matching_pin_refuses_links(tmp_path, upstream, location):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    marker = target / '.git/kapa-setup.json'
    real = tmp_path / 'preserved-marker.json'
    real.write_bytes(marker.read_bytes())
    link = marker if location == 'marker' else target / '.git/linked-metadata'
    if location == 'marker':
        marker.unlink()
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip('symlink creation unavailable')
    with pytest.raises(SetupError, match='Links'):
        setup_workspace(workspace, pins)
    assert real.read_bytes() == (json.dumps(pins['kapa_exam']) + '\n').encode()


def _staging(workspace):
    return sorted(p.name for p in workspace.iterdir() if p.name.startswith('.kapa-setup-'))


def test_failed_marker_write_leaves_no_target_and_retry_completes(tmp_path, upstream, monkeypatch):
    from pathlib import Path

    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    original_write = Path.write_text

    def fail_marker_write(path, *args, **kwargs):
        if path.name == 'kapa-setup.json':
            raise OSError('simulated marker write failure')
        return original_write(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, 'write_text', fail_marker_write)
        with pytest.raises(OSError, match='simulated'):
            setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    assert not target.exists() and len(_staging(workspace)) == 1
    setup_workspace(workspace, pins)
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_exam']['commit']
    assert json.loads((target / '.git/kapa-setup.json').read_text('utf-8')) == pins['kapa_exam']
    assert _staging(workspace) == []


@pytest.mark.parametrize('stage', ['clone', 'checkout', 'rename'])
def test_interrupted_clone_resumes(tmp_path, upstream, monkeypatch, stage):
    """A stop at any point before the rename leaves only owned staging; the rerun completes."""
    import os
    from kapa_mcp import setup

    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    if stage == 'rename':
        patch_target, original = os, os.rename

        def stop(*args, **kwargs):
            raise KeyboardInterrupt('simulated kill before rename')
        name = 'rename'
    else:
        patch_target, original = setup, setup._git

        def stop(root, *args):
            result = original(root, *args)
            if args[0] == stage:
                raise KeyboardInterrupt('simulated kill after ' + stage)
            return result
        name = '_git'
    with monkeypatch.context() as patch:
        patch.setattr(patch_target, name, stop)
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins)
    target = workspace / 'kapa_exam'
    assert not target.exists() and len(_staging(workspace)) == 1
    setup_workspace(workspace, pins)
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_exam']['commit']
    assert git(target, 'status', '--porcelain', '--untracked-files=all', '--ignored') == ''
    assert _staging(workspace) == []
    setup_workspace(workspace, pins)  # complete checkout: rerun is read-only and accepted


def test_stopped_after_rename_cleans_staging(tmp_path, upstream, monkeypatch):
    import shutil

    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    with monkeypatch.context() as patch:
        patch.setattr(shutil, 'rmtree', lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt()))
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins)
    assert (workspace / 'kapa_exam/.git/kapa-setup.json').is_file() and len(_staging(workspace)) == 1
    setup_workspace(workspace, pins)
    assert _staging(workspace) == []


@pytest.mark.parametrize('kind', ['no-marker', 'foreign-marker', 'extra-file', 'file'])
def test_foreign_staging_lookalikes_are_refused_and_kept(tmp_path, upstream, kind):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    lookalike = workspace / '.kapa-setup-kapa_exam-abc123.partial'
    if kind == 'file':
        lookalike.write_text('keep', encoding='utf-8')
    else:
        lookalike.mkdir()
        (lookalike / 'keep.md').write_text('keep', encoding='utf-8')
        if kind != 'no-marker':
            identity = {'tool': 'kapa-mcp-setup', 'repository': 'kapa_exam' if kind == 'extra-file' else 'other'}
            (lookalike / 'kapa-setup-staging.json').write_text(json.dumps(identity), encoding='utf-8')
    with pytest.raises(SetupError, match='staging|inspect'):
        setup_workspace(workspace, pins)
    assert lookalike.exists() and not (workspace / 'kapa_exam').exists()
    keep = lookalike if kind == 'file' else lookalike / 'keep.md'
    assert keep.read_text('utf-8') == 'keep'


def test_unrelated_and_other_repository_staging_untouched(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    other = workspace / '.kapa-setup-kapa_skills-abc.partial'  # not in the requested pins
    unrelated = workspace / '.kapa-setup-notes'
    for path in (other, unrelated):
        path.mkdir()
        (path / 'keep.md').write_text('keep', encoding='utf-8')
    setup_workspace(workspace, pins)
    assert (other / 'keep.md').read_text('utf-8') == 'keep' and (unrelated / 'keep.md').read_text('utf-8') == 'keep'


def test_interrupted_staging_does_not_bypass_preflight(tmp_path, upstream, monkeypatch):
    """Stale staging is removed only after every target passed its safety checks."""
    from kapa_mcp import setup

    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    original = setup._git
    with monkeypatch.context() as patch:
        patch.setattr(setup, '_git', lambda root, *args: (original(root, *args), args[0] == 'checkout' and (_ for _ in ()).throw(KeyboardInterrupt()))[0])
        with pytest.raises(KeyboardInterrupt):
            setup_workspace(workspace, pins)
    staged = _staging(workspace)
    target = workspace / 'kapa_exam'
    target.mkdir()
    (target / 'keep.md').write_text('keep', encoding='utf-8')
    with pytest.raises(SetupError, match='non-empty'):
        setup_workspace(workspace, pins)
    assert _staging(workspace) == staged and (target / 'keep.md').read_text('utf-8') == 'keep'


def test_preflight_rejects_before_cloning(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    target = workspace / 'kapa_skills'
    target.mkdir(parents=True)
    (target / 'keep.md').write_text('keep', encoding='utf-8')
    pins['kapa_skills'] = dict(pins['kapa_exam'])
    with pytest.raises(SetupError):
        setup_workspace(workspace, pins)
    assert not (workspace / 'kapa_exam').exists()


def test_invalid_pin_and_failed_clone_preserve_files(tmp_path, upstream):
    _, _, pins = upstream
    pins['kapa_exam']['commit'] = '0' * 40
    with pytest.raises(SetupError):
        setup_workspace(tmp_path / 'workspace', pins)
    # The failed clone stays in owned staging until the next run; no target is left half-made.
    assert not (tmp_path / 'workspace/kapa_exam').exists()
    assert len(_staging(tmp_path / 'workspace')) == 1
    pins['kapa_exam']['commit'] = '--bad'
    with pytest.raises(SetupError, match='Invalid'):
        setup_workspace(tmp_path / 'other', pins)


def test_old_checkouts_are_never_touched(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    old = workspace / 'kapa_edu_1'
    old.mkdir(parents=True)
    (old / 'keep.md').write_text('keep', encoding='utf-8')
    setup_workspace(workspace, pins)
    assert [p.name for p in old.iterdir()] == ['keep.md']
    assert (old / 'keep.md').read_text('utf-8') == 'keep'


def test_layout_rejects_foreign_repositories(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    with pytest.raises(SetupError, match='Invalid upstream pin'):
        setup_workspace(workspace, {'kapa_edu_1': pins['kapa_exam']})
    for layout in ('legacy', 'kapa_exam'):
        with pytest.raises(SetupError, match='Invalid layout'):
            setup_workspace(workspace, pins, layout=layout)
    assert not (workspace / 'kapa_exam').exists() and not (workspace / 'kapa_edu_1').exists()


def _manifest(tmp_path, layout, names=('kapa_exam', 'kapa_skills', 'kapa_knowledge')):
    manifest = tmp_path / 'pins.json'
    manifest.write_text(json.dumps({'layout': layout, 'repositories': {
        name: {'url': f'https://github.com/kapanet-dev/{name}', 'commit': 'b' * 40} for name in names}}),
        encoding='utf-8')
    return manifest


@pytest.mark.parametrize('layout', [None, 'kapa_exam-first-second-shared'])
def test_main_prints_layout(tmp_path, monkeypatch, capsys, layout):
    from kapa_mcp import setup
    calls = []
    monkeypatch.setattr(setup, 'setup_workspace', lambda workspace, pins, **kw: calls.append((pins, kw)) or workspace)
    argv = ['kapa-mcp-setup', '--workspace', str(tmp_path / 'workspace')]
    if layout:
        argv += ['--pins', str(_manifest(tmp_path, layout))]
    monkeypatch.setattr('sys.argv', argv)
    assert setup.main() == 0
    output = capsys.readouterr().out
    expected = 'kapa_exam-first-second-shared'
    assert calls[0][1]['layout'] == expected
    assert set(calls[0][0]) == {'kapa_exam', 'kapa_skills', 'kapa_knowledge'}
    assert f"$env:KAPA_LAYOUT = '{expected}'" in output and f'export KAPA_LAYOUT={expected}' in output


def test_main_rejects_removed_legacy_manifest(tmp_path, monkeypatch, capsys):
    from kapa_mcp import setup
    monkeypatch.setattr(setup, 'setup_workspace', lambda *a, **k: pytest.fail('must not set up'))
    manifest = _manifest(tmp_path, 'legacy', ('kapa_edu_1', 'kapa_edu_2', 'kapa_skills', 'kapa_knowledge'))
    monkeypatch.setattr('sys.argv', ['kapa-mcp-setup', '--workspace', str(tmp_path / 'w'), '--pins', str(manifest)])
    assert setup.main() == 2
    assert 'unknown layout tag' in capsys.readouterr().err


def _apply_output(output, env):
    # Emulates the POSIX lines of the printed configuration over an existing env.
    for line in output.splitlines():
        if line.startswith('export '):
            name, _, value = line[len('export '):].partition('=')
            env[name] = shlex.split(value)[0]
    return env


@pytest.mark.parametrize('manifest_layout', [None, 'kapa_exam-first-second-shared'])
def test_applied_setup_output_overrides_stale_layout(tmp_path, monkeypatch, capsys, manifest_layout):
    from kapa_mcp import setup
    from kapa_mcp.config import Settings
    (tmp_path / 'workspace' / '_kapa_jobs').mkdir(parents=True)
    monkeypatch.setattr(setup, 'setup_workspace', lambda workspace, pins, **kw: workspace)
    argv = ['kapa-mcp-setup', '--workspace', str(tmp_path / 'workspace')]
    if manifest_layout:
        argv += ['--pins', str(_manifest(tmp_path, manifest_layout))]
    monkeypatch.setattr('sys.argv', argv)
    assert setup.main() == 0
    # A stale KAPA_LAYOUT=legacy in the shell is replaced by the printed value.
    env = _apply_output(capsys.readouterr().out, {'KAPA_LAYOUT': 'legacy'})
    for name in ('KAPA_WORKSPACE', 'KAPA_JOBS_DIR', 'KAPA_LAYOUT'):
        monkeypatch.setenv(name, env[name])
    assert Settings.from_env().layout == 'kapa_exam-first-second-shared'


def test_main_rejects_manifest_without_layout(tmp_path, monkeypatch, capsys):
    from kapa_mcp import setup
    monkeypatch.setattr(setup, 'setup_workspace', lambda *a, **k: pytest.fail('must not set up'))
    manifest = tmp_path / 'pins.json'
    manifest.write_text(json.dumps({'repositories': {}}), encoding='utf-8')
    monkeypatch.setattr('sys.argv', ['kapa-mcp-setup', '--workspace', str(tmp_path / 'w'), '--pins', str(manifest)])
    assert setup.main() == 2
    assert 'layout' in capsys.readouterr().err
