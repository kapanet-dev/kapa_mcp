# SPDX-License-Identifier: AGPL-3.0-only
"""Offline pin contract; fixture copied from knowledge 6196877847116d66cb9cf5129c0975c4432e23dc."""
import json
from pathlib import Path

import pytest

from kapa_mcp.config import ConfigurationError, Settings
from kapa_mcp.setup import SetupError, load_manifest, load_pins, parse_manifest, validate_dependency_pins


def test_packaged_pins_match_knowledge_dependency():
    text = Path(__file__).with_name('fixtures').joinpath('knowledge-deps.lock').read_text('utf-8')
    validate_dependency_pins(load_pins(), text)


@pytest.mark.parametrize('kind', ['skills', 'vendor', 'worktree', 'missing', 'malformed'])
def test_inconsistent_dependency_pins_rejected(kind):
    pins = load_pins()
    commit = pins['kapa_skills']['commit']
    lock = {'kapa_skills': {'commit': commit, 'vendor': {'commit': commit}}}
    if kind == 'skills':
        pins['kapa_skills']['commit'] = '0' * 40
    elif kind == 'vendor':
        lock['kapa_skills']['vendor']['commit'] = '0' * 40
    elif kind == 'worktree':
        lock['kapa_skills']['commit'] = 'WORKTREE'
    elif kind == 'missing':
        lock = {}
    text = 'not JSON' if kind == 'malformed' else json.dumps(lock)
    with pytest.raises(SetupError, match='deps.lock must match'):
        validate_dependency_pins(pins, text)


LEGACY_EDU_PINS = {'kapa_edu_1': '48dccdd83fe017927c58c3f57e0dde0e23225ae8',
                   'kapa_edu_2': 'a51ff471a90d2676bd474b26e4e95f1f73d1aa61'}


def _manifest(layout, names, **extra):
    data = {'SPDX-License-Identifier': 'AGPL-3.0-only', 'layout': layout,
            'repositories': {name: {'url': f'https://github.com/kapanet-dev/{name}', 'commit': 'a' * 40}
                             for name in names}}
    data.update(extra)
    return data


def test_bundled_pins_use_kapa_exam_layout():
    layout, pins = load_manifest()
    assert layout == 'kapa_exam-first-second-shared'
    assert list(pins) == ['kapa_exam', 'kapa_skills', 'kapa_knowledge']


def test_legacy_restore_manifest_validates_and_selects_legacy():
    path = Path(__file__).resolve().parents[1] / 'restore' / 'legacy-4pin.json'
    layout, pins = load_manifest(path)
    assert layout == 'legacy'
    assert list(pins) == ['kapa_edu_1', 'kapa_edu_2', 'kapa_skills', 'kapa_knowledge']
    assert {name: pins[name]['commit'] for name in LEGACY_EDU_PINS} == LEGACY_EDU_PINS
    # The restore manifest still agrees with the knowledge deps.lock fixture's skills pin.
    assert pins['kapa_skills']['commit'] == load_manifest()[1]['kapa_skills']['commit']


def test_old_workspace_without_layout_env_fails_clearly(tmp_path, monkeypatch):
    (tmp_path / 'ws' / 'kapa_edu_1').mkdir(parents=True)
    monkeypatch.setenv('KAPA_WORKSPACE', str(tmp_path / 'ws'))
    monkeypatch.setenv('KAPA_JOBS_DIR', str(tmp_path / 'jobs'))
    monkeypatch.delenv('KAPA_LAYOUT', raising=False)
    with pytest.raises(ConfigurationError, match='re-run kapa-mcp-setup'):
        Settings.from_env()
    monkeypatch.setenv('KAPA_LAYOUT', 'legacy')
    assert Settings.from_env().layout == 'legacy'


def test_kapa_exam_manifest_is_accepted_and_checks_dependency_pins():
    data = _manifest('kapa_exam-first-second-shared', ['kapa_exam', 'kapa_skills', 'kapa_knowledge'])
    layout, pins = parse_manifest(json.dumps(data))
    assert layout == 'kapa_exam-first-second-shared' and set(pins) == {'kapa_exam', 'kapa_skills', 'kapa_knowledge'}
    commit = pins['kapa_skills']['commit']
    validate_dependency_pins(pins, json.dumps({'kapa_skills': {'commit': commit, 'vendor': {'commit': commit}}}))


LEGACY = ['kapa_edu_1', 'kapa_edu_2', 'kapa_skills', 'kapa_knowledge']
NEW = ['kapa_exam', 'kapa_skills', 'kapa_knowledge']


@pytest.mark.parametrize('kind', ['missing', 'null', 'unknown', 'alias', 'in-entry', 'extra-key',
                                  'legacy-with-exam', 'new-with-edu', 'new-plus-edu', 'not-object'])
def test_missing_or_extra_layout_tag_rejected(kind):
    if kind == 'missing':
        data = _manifest('legacy', LEGACY)
        del data['layout']
    elif kind == 'null':
        data = _manifest(None, LEGACY)
    elif kind == 'unknown':
        data = _manifest('kapa_exam', NEW)
    elif kind == 'alias':
        data = _manifest('Legacy', LEGACY)
    elif kind == 'in-entry':
        data = _manifest('legacy', LEGACY)
        data['repositories']['kapa_edu_1']['layout'] = 'legacy'
    elif kind == 'extra-key':
        data = _manifest('legacy', LEGACY, layouts=['legacy'])
    elif kind == 'legacy-with-exam':
        data = _manifest('legacy', NEW)
    elif kind == 'new-with-edu':
        data = _manifest('kapa_exam-first-second-shared', LEGACY)
    elif kind == 'new-plus-edu':
        data = _manifest('kapa_exam-first-second-shared', NEW + ['kapa_edu_1'])
    else:
        data = [_manifest('legacy', LEGACY)]
    with pytest.raises(SetupError, match='manifest|pin'):
        parse_manifest(json.dumps(data))
