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

from .config import ConfigurationError, DEFAULT_LAYOUT, LAYOUT_REPOSITORIES, validate_layout


class SetupError(ValueError):
    """Fail closed without deleting or resetting a user's files."""


def _plain_path(path):
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise SetupError('Links and reparse points are not supported')


def _git(root, *args):
    env = {k: v for k, v in os.environ.items() if k.upper() in
           {'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATHEXT'}}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_LAZY_FETCH='1')
    result = subprocess.run(
        ['git', '--no-replace-objects', '-c', 'core.hooksPath=' + os.devnull,
         '-c', 'core.fsmonitor=false', '-c', 'core.autocrlf=false',
         '-C', str(root), *args], env=env, capture_output=True, text=True,
        encoding='utf-8', errors='replace', timeout=300, check=False)
    if result.returncode:
        raise SetupError('Git operation failed; check permissions, git installation and remote availability')
    return result.stdout.removesuffix('\n')


_MANIFEST_KEYS = {'SPDX-License-Identifier', 'layout', 'repositories'}


def parse_manifest(text):
    """Validate a pin manifest; return (layout, pins).

    The layout tag is mandatory and exact: a missing, unknown or misplaced tag
    (for example inside a repository entry) and any repository set other than
    that layout's are rejected rather than guessed.
    """
    try:
        data = json.loads(text)
        layout = data['layout'] if isinstance(data, dict) else None
        pins = data['repositories']
    except (ValueError, KeyError, TypeError):
        raise SetupError('Invalid repository manifest: an explicit layout tag and repositories are required') from None
    if not isinstance(data, dict) or set(data) - _MANIFEST_KEYS or not isinstance(pins, dict):
        raise SetupError('Invalid repository manifest')
    try:
        validate_layout(layout)
    except ConfigurationError:
        raise SetupError('Invalid repository manifest: unknown layout tag') from None
    if set(pins) != set(LAYOUT_REPOSITORIES[layout]):
        raise SetupError('Invalid repository manifest: repositories do not match the layout')
    for name, pin in pins.items():
        if (not isinstance(pin, dict) or set(pin) != {'url', 'commit'}
                or pin['url'] != f'https://github.com/kapanet-dev/{name}'
                or not isinstance(pin['commit'], str) or not re.fullmatch(r'[0-9a-f]{40}', pin['commit'])):
            raise SetupError('Invalid upstream pin')
    return layout, pins


def load_manifest(path=None):
    """The bundled manifest, or an explicitly selected opt-in manifest file."""
    if path is None:
        text = files('kapa_mcp').joinpath('upstream_pins.json').read_text('utf-8')
    else:
        _plain_path(Path(os.path.abspath(path)))
        text = Path(path).read_text('utf-8')
    return parse_manifest(text)


def load_pins():
    return load_manifest()[1]


def validate_dependency_pins(pins, deps_lock_text):
    """Offline maintainer check against the exact knowledge commit's deps.lock."""
    try:
        dependency = json.loads(deps_lock_text)['kapa_skills']
        commit = dependency['commit']
        vendor_commit = dependency['vendor']['commit']
        matches = (isinstance(commit, str)
                   and re.fullmatch(r'[0-9a-f]{40}', commit)
                   and commit == pins['kapa_skills']['commit'] == vendor_commit)
    except (ValueError, KeyError, TypeError):
        matches = False
    if not matches:
        raise SetupError('Knowledge deps.lock must match the skills pin and vendor revision')


def _check_existing(target, pin, update):
    _plain_path(target / '.git')
    # Inspect without following links, including metadata that Git status omits.
    def walk_error(error):
        raise SetupError('Cannot inspect checkout for links') from error

    for root, directories, filenames in os.walk(target, followlinks=False, onerror=walk_error):
        for name in directories + filenames:
            _plain_path(Path(root) / name)
    if not (target / '.git').is_dir():
        raise SetupError(f'{target.name}: non-empty target is not a standalone checkout')
    if Path(_git(target, 'rev-parse', '--show-toplevel')).resolve() != target.resolve():
        raise SetupError('Unexpected checkout root')
    origin = _git(target, 'remote', 'get-url', 'origin')
    if origin != pin['url']:
        raise SetupError(f'{target.name}: origin does not match')
    # Include ignored files and reject index flags that could hide local changes.
    if _git(target, 'status', '--porcelain', '--untracked-files=all', '--ignored'):
        raise SetupError(f'{target.name}: local changes or ignored files; refusing to overwrite')
    if any(not line.startswith('H ') for line in _git(target, 'ls-files', '-v').splitlines()):
        raise SetupError(f'{target.name}: hidden index entries are unsupported')
    head = _git(target, 'rev-parse', 'HEAD')
    marker = target / '.git' / 'kapa-setup.json'
    _plain_path(marker)
    try:
        previous = json.loads(marker.read_text('utf-8'))
    except (OSError, ValueError):
        raise SetupError(f'{target.name}: missing or invalid installer marker; not a managed snapshot; use a new workspace') from None
    if previous != {'url': pin['url'], 'commit': head}:
        raise SetupError(f'{target.name}: modified HEAD or branch; use a new workspace')
    action = None if head == pin['commit'] else 'checkout'
    if _git(target, 'branch', '--show-current'):
        raise SetupError(f'{target.name}: modified HEAD or branch; use a new workspace')
    if action == 'checkout' and not update:
        raise SetupError(f'{target.name}: HEAD differs; use --update only for managed snapshots')
    return action


# A clone is staged in ``.kapa-setup-<name>-<random>.partial/checkout`` beside its
# target and renamed into place only after the pinned checkout and marker exist, so an
# interrupted run never leaves a half-made target. The staging directory carries the
# tool's own marker; a rerun removes only directories that match both.
_STAGING = re.compile(r'\.kapa-setup-(?P<name>[a-z_]+)-[A-Za-z0-9_]+\.partial')
_STAGING_MARKER = 'kapa-setup-staging.json'


def _staging_identity(name):
    return {'tool': 'kapa-mcp-setup', 'repository': name}


def _remove_stale_staging(workspace, names):
    """Delete interrupted staging directories created by this tool, nothing else."""
    for entry in sorted(workspace.iterdir()):
        match = _STAGING.fullmatch(entry.name)
        if not match or match['name'] not in names:
            continue
        _plain_path(entry)
        if not entry.is_dir():
            raise SetupError(f'{entry.name}: unexpected file with installer staging name; inspect before retrying')
        children = list(entry.iterdir())
        if not children:
            entry.rmdir()  # interrupted before the staging marker was written
            continue
        marker = entry / _STAGING_MARKER
        _plain_path(marker)
        try:
            owned = json.loads(marker.read_text('utf-8')) == _staging_identity(match['name'])
        except (OSError, ValueError):
            owned = False
        if not owned or any(child.name not in {_STAGING_MARKER, 'checkout'} for child in children):
            raise SetupError(f'{entry.name}: not an installer staging directory; inspect before retrying')

        def walk_error(error):
            raise SetupError('Cannot inspect staging directory for links') from error

        for root, directories, filenames in os.walk(entry, followlinks=False, onerror=walk_error):
            for child in directories + filenames:
                _plain_path(Path(root) / child)

        shutil.rmtree(entry, onexc=_writable)


def _writable(function, path, _error):
    os.chmod(path, stat.S_IWRITE)  # Git object files are read-only on Windows
    function(path)


def _clone(workspace, target, pin):
    staging = Path(tempfile.mkdtemp(prefix=f'.kapa-setup-{target.name}-', suffix='.partial', dir=workspace))
    (staging / _STAGING_MARKER).write_text(
        json.dumps(_staging_identity(target.name)) + '\n', encoding='utf-8', newline='\n')
    checkout = staging / 'checkout'
    _git(workspace, 'clone', '--no-checkout', '--no-recurse-submodules', '--', pin['url'], str(checkout))
    _git(checkout, 'checkout', '--detach', pin['commit'])
    if _git(checkout, 'rev-parse', 'HEAD') != pin['commit']:
        raise SetupError('Checkout did not match pin')
    (checkout / '.git' / 'kapa-setup.json').write_text(
        json.dumps(pin) + '\n', encoding='utf-8', newline='\n')
    # Recheck the target just before the rename: only a missing or empty directory is replaced.
    _plain_path(target)
    if target.exists():
        if not target.is_dir() or any(target.iterdir()):
            raise SetupError(f'{target.name}: target appeared during setup; inspect before retrying')
        target.rmdir()
    os.rename(checkout, target)
    shutil.rmtree(staging, onexc=_writable)


def setup_workspace(workspace, pins, *, update=False, layout=DEFAULT_LAYOUT):
    """Pins injected by tests may refer to local bare remotes, never the network.

    Only the checkouts named by ``pins`` are touched. Interrupted clones are staged
    outside the target and are discarded and redone on the next run.
    """
    try:
        validate_layout(layout)
    except ConfigurationError:
        raise SetupError('Invalid layout') from None
    workspace = Path(os.path.abspath(workspace))
    _plain_path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    pending = []
    for name, pin in pins.items():
        if name not in LAYOUT_REPOSITORIES[layout] or not re.fullmatch(r'[0-9a-f]{40}', pin['commit']):
            raise SetupError('Invalid upstream pin')
        target = workspace / name
        _plain_path(target)
        exists = target.exists() and (not target.is_dir() or any(target.iterdir()))
        action = _check_existing(target, pin, update) if exists else 'clone'
        pending.append((target, pin, action))
    _remove_stale_staging(workspace, set(pins))
    for target, pin, action in pending:
        if action is None:
            continue
        if action == 'clone':
            _clone(workspace, target, pin)
            continue
        # Recheck immediately before modification. Operators must stop servers
        # and other writers; this is not a hostile concurrent-writer sandbox.
        if _check_existing(target, pin, update) != action:
            raise SetupError(f'{target.name}: checkout changed during setup; inspect before retrying')
        _git(target, 'fetch', '--no-tags', '--no-recurse-submodules', 'origin', pin['commit'])
        _git(target, 'checkout', '--detach', pin['commit'])
        if _git(target, 'rev-parse', 'HEAD') != pin['commit']:
            raise SetupError('Checkout did not match pin')
        (target / '.git' / 'kapa-setup.json').write_text(
            json.dumps(pin) + '\n', encoding='utf-8', newline='\n')
    return workspace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', required=True, type=Path)
    parser.add_argument('--update', action='store_true', help='Update clean, installer-managed detached snapshots to bundled pins')
    parser.add_argument('--pins', type=Path, help='Opt-in pin manifest with an explicit layout tag (default: bundled kapa_exam pins)')
    args = parser.parse_args()
    try:
        layout, pins = load_manifest(args.pins)
        workspace = setup_workspace(args.workspace, pins, update=args.update, layout=layout)
    except (SetupError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'kapa-mcp-setup: {error}', file=sys.stderr)
        return 2
    # KAPA_LAYOUT is always emitted so a stale value in the shell can never
    # override the layout of the manifest that was just installed.
    values = [('KAPA_WORKSPACE', workspace), ('KAPA_JOBS_DIR', workspace / '_kapa_jobs'),
              ('KAPA_LAYOUT', layout)]
    print('# PowerShell')
    for name, value in values:
        print(f"$env:{name} = '" + str(value).replace("'", "''") + "'")
    print('# macOS/Linux')
    for name, value in values:
        print(f'export {name}={shlex.quote(str(value))}')
    print('# Snapshots installed. Preserve dependency warnings; pins do not establish legal accuracy.')
    return 0
