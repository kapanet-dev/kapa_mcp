# SPDX-License-Identifier: AGPL-3.0-only
"""Explicit installer for dedicated upstream snapshots; never run by the server."""

import argparse
from importlib.resources import files
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile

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
    legacy_url = f'https://github.com/pacappkor/{target.name}'
    legacy_urls = (legacy_url, legacy_url + '.git')
    allow_migration = update and pin['url'] == f'https://github.com/kapanet-dev/{target.name}'
    if origin != pin['url'] and not (allow_migration and origin in legacy_urls):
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
    if (allow_migration and head == pin['commit']
            and any(previous == {'url': url, 'commit': head} for url in legacy_urls)):
        # Validate the literal, single local URL as well as Git's effective URL
        # (which can be rewritten by insteadOf). ls-remote --get-url expands
        # the destination without contacting it.
        configured = _git(target, 'config', '--local', '--no-includes', '--null',
                          '--get-all', 'remote.origin.url')
        if (configured != origin + '\0'
                or _git(target, 'remote', 'get-url', '--all', 'origin') != origin
                or _git(target, 'ls-remote', '--get-url', pin['url']) != pin['url']):
            raise SetupError(f'{target.name}: origin does not match')
        action = 'migrate'
    elif origin == pin['url'] and previous == {'url': pin['url'], 'commit': head}:
        action = None if head == pin['commit'] else 'checkout'
    else:
        if origin != pin['url']:
            raise SetupError(f'{target.name}: origin does not match')
        raise SetupError(f'{target.name}: modified HEAD or branch; use a new workspace')
    if _git(target, 'branch', '--show-current'):
        raise SetupError(f'{target.name}: modified HEAD or branch; use a new workspace')
    if action == 'checkout' and not update:
        raise SetupError(f'{target.name}: HEAD differs; use --update only for managed snapshots')
    return action


def _migrate_origin(target, pin):
    marker = target / '.git' / 'kapa-setup.json'
    # Change origin first: if replacing the marker fails, the old marker plus
    # the new origin is still eligible for migration on a later --update.
    temp = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', dir=marker.parent,
                                prefix='kapa-setup-', suffix='.tmp', delete=False) as handle:
            temp = Path(handle.name)
            handle.write(json.dumps(pin) + '\n')
        _git(target, 'remote', 'set-url', 'origin', pin['url'])
        temp.replace(marker)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def setup_workspace(workspace, pins, *, update=False, layout=DEFAULT_LAYOUT):
    """Pins injected by tests may refer to local bare remotes, never the network.

    Only the checkouts named by ``pins`` are touched. Checkouts of another
    layout in the same workspace (kapa_edu_1/2 or kapa_exam) are never
    modified, so either layout can be selected again with KAPA_LAYOUT.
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
    for target, pin, action in pending:
        if action is None:
            continue
        if action != 'clone':
            # Recheck immediately before modification. Operators must stop servers
            # and other writers; this is not a hostile concurrent-writer sandbox.
            if _check_existing(target, pin, update) != action:
                raise SetupError(f'{target.name}: checkout changed during setup; inspect before retrying')
            if action == 'migrate':
                _migrate_origin(target, pin)
                continue
            _git(target, 'fetch', '--no-tags', '--no-recurse-submodules', 'origin', pin['commit'])
        else:
            _git(workspace, 'clone', '--no-checkout', '--no-recurse-submodules', '--', pin['url'], str(target))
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
    parser.add_argument('--pins', type=Path, help='Opt-in pin manifest with an explicit layout tag (default: bundled kapa_exam pins; legacy restore: restore/legacy-4pin.json)')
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
