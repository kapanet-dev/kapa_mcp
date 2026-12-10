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
    return source, remote, {'kapa_edu_1': {'url': str(remote), 'commit': first}}


def test_manifest():
    assert list(load_pins()) == ['kapa_exam', 'kapa_skills', 'kapa_knowledge']


def test_clone_idempotent_update(tmp_path, upstream):
    source, remote, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_edu_1']['commit']
    setup_workspace(workspace, pins, layout='legacy')
    (source / 'document.md').write_text('second\n', encoding='utf-8')
    git(source, 'commit', '-am', 'fixture two')
    git(source, 'push', str(remote), 'HEAD:refs/heads/main')
    pins['kapa_edu_1']['commit'] = git(source, 'rev-parse', 'HEAD')
    with pytest.raises(SetupError, match='HEAD differs'):
        setup_workspace(workspace, pins, layout='legacy')
    setup_workspace(workspace, pins, update=True, layout='legacy')
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_edu_1']['commit']
    assert (target / 'document.md').read_text() == 'second\n'


@pytest.mark.parametrize('update', [False, True])
def test_matching_pin_valid_rerun_is_read_only(tmp_path, upstream, monkeypatch, update):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
    marker = target / '.git/kapa-setup.json'
    before = marker.read_bytes(), marker.stat().st_mtime_ns
    assert json.loads(before[0]) == pins['kapa_edu_1']
    assert git(target, 'branch', '--show-current') == ''
    from kapa_mcp import setup
    original_git = setup._git

    def read_only_git(root, *args):
        assert args[0] not in {'clone', 'fetch', 'checkout'}
        return original_git(root, *args)

    monkeypatch.setattr(setup, '_git', read_only_git)
    assert setup_workspace(workspace, pins, update=update, layout='legacy') == workspace
    assert (marker.read_bytes(), marker.stat().st_mtime_ns) == before


@pytest.mark.parametrize('update', [False, True])
@pytest.mark.parametrize('kind', ['branch', 'missing', 'corrupt', 'wrong-marker'])
def test_matching_pin_requires_managed_detached_state(tmp_path, upstream, update, kind):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
    marker = target / '.git/kapa-setup.json'
    if kind == 'branch':
        git(target, 'switch', '-c', 'local-work')
    elif kind == 'missing':
        marker.unlink()
    elif kind == 'corrupt':
        marker.write_text('{broken', encoding='utf-8')
    else:
        marker.write_text(json.dumps({'url': pins['kapa_edu_1']['url'], 'commit': '0' * 40}),
                          encoding='utf-8')
    before = marker.read_bytes() if marker.exists() else None
    message = 'modified HEAD or branch' if kind in {'branch', 'wrong-marker'} else 'missing or invalid installer marker'
    with pytest.raises(SetupError, match=message):
        setup_workspace(workspace, pins, update=update, layout='legacy')
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_edu_1']['commit']
    assert (marker.read_bytes() if marker.exists() else None) == before
    assert git(target, 'branch', '--show-current') == ('local-work' if kind == 'branch' else '')


@pytest.mark.parametrize('kind', ['tracked', 'untracked', 'ignored', 'hidden', 'skip-worktree'])
def test_refuse_changes(tmp_path, upstream, kind):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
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
        setup_workspace(workspace, pins, update=True, layout='legacy')
    changed = target / ('document.md' if kind in ('tracked', 'hidden', 'skip-worktree') else 'local.md')
    assert changed.read_text() == ('local change' if kind in ('tracked', 'hidden', 'skip-worktree') else 'keep me')


def test_refuse_nonempty_and_wrong_origin(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    target = workspace / 'kapa_edu_1'
    target.mkdir(parents=True)
    (target / 'keep.md').write_text('keep', encoding='utf-8')
    with pytest.raises(SetupError, match='non-empty'):
        setup_workspace(workspace, pins, layout='legacy')
    (target / 'keep.md').unlink()
    setup_workspace(workspace, pins, layout='legacy')
    git(target, 'remote', 'set-url', 'origin', str(tmp_path / 'other.git'))
    with pytest.raises(SetupError, match='origin'):
        setup_workspace(workspace, pins, update=True, layout='legacy')


@pytest.fixture
def legacy_snapshot(tmp_path, upstream, monkeypatch):
    from kapa_mcp import setup

    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
    legacy = 'https://github.com/pacappkor/kapa_edu_1'
    pin = dict(pins['kapa_edu_1'], url='https://github.com/kapanet-dev/kapa_edu_1')
    marker = target / '.git/kapa-setup.json'
    original_git = setup._git

    def offline_git(root, *args):
        assert args[0] not in {'clone', 'fetch', 'checkout'}
        if args[0] == 'ls-remote':
            assert args[1] == '--get-url'
        return original_git(root, *args)

    monkeypatch.setattr(setup, '_git', offline_git)

    def configure(origin, marker_url):
        git(target, 'remote', 'set-url', 'origin', origin)
        marker.write_text(json.dumps(dict(pin, url=marker_url)) + '\n', encoding='utf-8')

    return workspace, target, pin, marker, legacy, configure


@pytest.mark.parametrize(('origin_suffix', 'marker_suffix'), [('', ''), ('.git', '.git'), (None, '')])
def test_migrate_legacy_snapshot(legacy_snapshot, origin_suffix, marker_suffix):
    workspace, target, pin, marker, legacy, configure = legacy_snapshot
    configure(pin['url'] if origin_suffix is None else legacy + origin_suffix, legacy + marker_suffix)
    pins = {target.name: pin}
    setup_workspace(workspace, pins, update=True, layout='legacy')
    assert git(target, 'remote', 'get-url', 'origin') == pin['url']
    assert json.loads(marker.read_text('utf-8')) == pin
    assert git(target, 'rev-parse', 'HEAD') == pin['commit']
    assert git(target, 'status', '--porcelain') == ''
    setup_workspace(workspace, pins, layout='legacy')


@pytest.mark.parametrize('kind', ['no-update', 'pin', 'organization', 'case', 'repository',
                                 'marker-url', 'marker-commit', 'marker-extra', 'dirty',
                                 'branch', 'rewritten-origin', 'rewritten-destination',
                                 'multiple-origins'])
def test_refuse_ineligible_migration(legacy_snapshot, kind):
    workspace, target, pin, marker, legacy, configure = legacy_snapshot
    origin = {
        'organization': legacy.replace('pacappkor', 'other'),
        'case': legacy.replace('pacappkor', 'Pacappkor'),
        'repository': legacy.replace('kapa_edu_1', 'kapa_edu_2'),
        'rewritten-origin': 'https://example.invalid/kapa_edu_1',
    }.get(kind, legacy)
    marker_url = pin['url'] if kind == 'marker-url' else legacy
    configure(origin, marker_url)
    if kind == 'pin':
        pin = dict(pin, commit='0' * 40)
    elif kind in ('marker-commit', 'marker-extra'):
        previous = json.loads(marker.read_text('utf-8'))
        previous.update({'commit': '0' * 40} if kind == 'marker-commit' else {'extra': True})
        marker.write_text(json.dumps(previous), encoding='utf-8')
    elif kind == 'dirty':
        (target / 'document.md').write_text('local change', encoding='utf-8')
    elif kind == 'branch':
        git(target, 'switch', '-c', 'local-work')
    elif kind == 'rewritten-origin':
        git(target, 'config', f'url.{legacy}.insteadOf', origin)
    elif kind == 'rewritten-destination':
        git(target, 'config', 'url.https://example.invalid/kapa_edu_1.insteadOf', pin['url'])
    elif kind == 'multiple-origins':
        git(target, 'config', '--add', 'remote.origin.url', origin)
    config_before = (target / '.git/config').read_bytes()
    marker_before = marker.read_bytes()
    head_before = git(target, 'rev-parse', 'HEAD')
    with pytest.raises(SetupError):
        setup_workspace(workspace, {target.name: pin}, update=kind != 'no-update', layout='legacy')
    assert (target / '.git/config').read_bytes() == config_before
    assert marker.read_bytes() == marker_before
    assert git(target, 'rev-parse', 'HEAD') == head_before
    if kind == 'dirty':
        assert (target / 'document.md').read_text('utf-8') == 'local change'


def test_unmanaged_head_refused(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
    git(target, 'commit', '--allow-empty', '-m', 'local commit')
    with pytest.raises(SetupError, match='modified HEAD'):
        setup_workspace(workspace, pins, update=True, layout='legacy')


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
        setup_workspace(link, pins, layout='legacy')
    assert not list(real.iterdir())


@pytest.mark.parametrize('location', ['marker', 'metadata'])
def test_matching_pin_refuses_links(tmp_path, upstream, location):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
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
        setup_workspace(workspace, pins, layout='legacy')
    assert real.read_bytes() == (json.dumps(pins['kapa_edu_1']) + '\n').encode()


def test_failed_marker_write_is_not_adopted_on_retry(tmp_path, upstream, monkeypatch):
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
            setup_workspace(workspace, pins, layout='legacy')
    target = workspace / 'kapa_edu_1'
    assert git(target, 'rev-parse', 'HEAD') == pins['kapa_edu_1']['commit']
    assert git(target, 'branch', '--show-current') == ''
    with pytest.raises(SetupError, match='missing or invalid installer marker'):
        setup_workspace(workspace, pins, layout='legacy')
    assert not (target / '.git/kapa-setup.json').exists()


def test_preflight_rejects_before_cloning(tmp_path, upstream):
    _, _, pins = upstream
    workspace = tmp_path / 'workspace'
    target = workspace / 'kapa_edu_2'
    target.mkdir(parents=True)
    (target / 'keep.md').write_text('keep', encoding='utf-8')
    pins['kapa_edu_2'] = dict(pins['kapa_edu_1'])
    with pytest.raises(SetupError):
        setup_workspace(workspace, pins, layout='legacy')
    assert not (workspace / 'kapa_edu_1').exists()


def test_invalid_pin_and_failed_clone_preserve_files(tmp_path, upstream):
    _, _, pins = upstream
    pins['kapa_edu_1']['commit'] = '0' * 40
    with pytest.raises(SetupError):
        setup_workspace(tmp_path / 'workspace', pins, layout='legacy')
    assert (tmp_path / 'workspace/kapa_edu_1/.git').is_dir()
    pins['kapa_edu_1']['commit'] = '--bad'
    with pytest.raises(SetupError, match='Invalid'):
        setup_workspace(tmp_path / 'other', pins, layout='legacy')


def _local_upstream(tmp_path, name, files):
    source = tmp_path / ('source-' + name)
    source.mkdir()
    git(source, 'init')
    for relative, text in files.items():
        (source / relative).parent.mkdir(parents=True, exist_ok=True)
        (source / relative).write_text(text, encoding='utf-8')
    git(source, 'add', '.')
    git(source, 'commit', '-m', 'fixture ' + name)
    remote = tmp_path / (name + '.git')
    git(tmp_path, 'clone', '--bare', str(source), str(remote))
    return {'url': str(remote), 'commit': git(source, 'rev-parse', 'HEAD')}


def _checkout_state(target):
    marker = target / '.git/kapa-setup.json'
    return git(target, 'rev-parse', 'HEAD'), marker.read_bytes(), marker.stat().st_mtime_ns


@pytest.mark.parametrize('update', [False, True])
def test_layout_switch_never_touches_other_layout_checkouts(tmp_path, upstream, update):
    from kapa_mcp.config import KAPA_EXAM_LAYOUT
    _, _, legacy = upstream
    exam = {'kapa_exam': _local_upstream(tmp_path, 'kapa_exam', {'first/subjects.json': '{}\n',
                                                                    'shared/tools/build.py': '# b\n'})}
    workspace = tmp_path / 'workspace'
    setup_workspace(workspace, legacy, layout='legacy')
    before = _checkout_state(workspace / 'kapa_edu_1')
    setup_workspace(workspace, exam, layout=KAPA_EXAM_LAYOUT)
    exam_state = _checkout_state(workspace / 'kapa_exam')
    assert _checkout_state(workspace / 'kapa_edu_1') == before
    # Switching back (and forth again) is read-only for already-managed snapshots.
    setup_workspace(workspace, legacy, update=update, layout='legacy')
    setup_workspace(workspace, exam, update=update, layout=KAPA_EXAM_LAYOUT)
    assert _checkout_state(workspace / 'kapa_edu_1') == before
    assert _checkout_state(workspace / 'kapa_exam') == exam_state
    assert (workspace / 'kapa_exam/first/subjects.json').read_text() == '{}\n'


def test_layout_rejects_foreign_repositories(tmp_path, upstream):
    from kapa_mcp.config import KAPA_EXAM_LAYOUT
    _, _, legacy = upstream
    workspace = tmp_path / 'workspace'
    with pytest.raises(SetupError, match='Invalid upstream pin'):
        setup_workspace(workspace, legacy, layout=KAPA_EXAM_LAYOUT)
    with pytest.raises(SetupError, match='Invalid upstream pin'):
        setup_workspace(workspace, {'kapa_exam': legacy['kapa_edu_1']}, layout='legacy')
    with pytest.raises(SetupError, match='Invalid layout'):
        setup_workspace(workspace, legacy, layout='kapa_exam')
    assert not (workspace / 'kapa_exam').exists() and not (workspace / 'kapa_edu_1').exists()


@pytest.mark.parametrize('layout', [None, 'kapa_exam-first-second-shared', 'legacy'])
def test_main_prints_layout_for_both_manifests(tmp_path, monkeypatch, capsys, layout):
    from kapa_mcp import setup
    calls = []
    monkeypatch.setattr(setup, 'setup_workspace', lambda workspace, pins, **kw: calls.append((pins, kw)) or workspace)
    argv = ['kapa-mcp-setup', '--workspace', str(tmp_path / 'workspace')]
    if layout == 'legacy':
        argv += ['--pins', str(Path(__file__).resolve().parents[1] / 'restore' / 'legacy-4pin.json')]
    elif layout:
        names = ('kapa_exam', 'kapa_skills', 'kapa_knowledge')
        manifest = tmp_path / 'pins.json'
        manifest.write_text(json.dumps({'layout': layout, 'repositories': {
            name: {'url': f'https://github.com/kapanet-dev/{name}', 'commit': 'b' * 40} for name in names}}),
            encoding='utf-8')
        argv += ['--pins', str(manifest)]
    monkeypatch.setattr('sys.argv', argv)
    assert setup.main() == 0
    output = capsys.readouterr().out
    expected = layout or 'kapa_exam-first-second-shared'
    assert calls[0][1]['layout'] == expected
    assert set(calls[0][0]) == ({'kapa_edu_1', 'kapa_edu_2', 'kapa_skills', 'kapa_knowledge'} if layout == 'legacy' else
                                {'kapa_exam', 'kapa_skills', 'kapa_knowledge'})
    assert f"$env:KAPA_LAYOUT = '{expected}'" in output and f'export KAPA_LAYOUT={expected}' in output


def _apply_output(output, env):
    # Emulates the POSIX lines of the printed configuration over an existing env.
    for line in output.splitlines():
        if line.startswith('export '):
            name, _, value = line[len('export '):].partition('=')
            env[name] = shlex.split(value)[0]
    return env


@pytest.mark.parametrize('preset,manifest_layout,expected', [
    ('legacy', None, 'kapa_exam-first-second-shared'),
    ('kapa_exam-first-second-shared', 'legacy', 'legacy'),
    ('legacy', 'kapa_exam-first-second-shared', 'kapa_exam-first-second-shared'),
])
def test_applied_setup_output_overrides_stale_layout(tmp_path, monkeypatch, capsys, preset, manifest_layout, expected):
    from kapa_mcp import setup
    from kapa_mcp.config import Settings
    (tmp_path / 'workspace' / '_kapa_jobs').mkdir(parents=True)
    monkeypatch.setattr(setup, 'setup_workspace', lambda workspace, pins, **kw: workspace)
    argv = ['kapa-mcp-setup', '--workspace', str(tmp_path / 'workspace')]
    if manifest_layout == 'legacy':
        argv += ['--pins', str(Path(__file__).resolve().parents[1] / 'restore' / 'legacy-4pin.json')]
    elif manifest_layout:
        names = ('kapa_exam', 'kapa_skills', 'kapa_knowledge')
        manifest = tmp_path / 'pins.json'
        manifest.write_text(json.dumps({'layout': manifest_layout, 'repositories': {
            name: {'url': f'https://github.com/kapanet-dev/{name}', 'commit': 'b' * 40} for name in names}}),
            encoding='utf-8')
        argv += ['--pins', str(manifest)]
    monkeypatch.setattr('sys.argv', argv)
    assert setup.main() == 0
    env = _apply_output(capsys.readouterr().out, {'KAPA_LAYOUT': preset})
    for name in ('KAPA_WORKSPACE', 'KAPA_JOBS_DIR', 'KAPA_LAYOUT'):
        monkeypatch.setenv(name, env[name])
    assert Settings.from_env().layout == expected


def test_main_rejects_manifest_without_layout(tmp_path, monkeypatch, capsys):
    from kapa_mcp import setup
    monkeypatch.setattr(setup, 'setup_workspace', lambda *a, **k: pytest.fail('must not set up'))
    manifest = tmp_path / 'pins.json'
    manifest.write_text(json.dumps({'repositories': {}}), encoding='utf-8')
    monkeypatch.setattr('sys.argv', ['kapa-mcp-setup', '--workspace', str(tmp_path / 'w'), '--pins', str(manifest)])
    assert setup.main() == 2
    assert 'layout' in capsys.readouterr().err
