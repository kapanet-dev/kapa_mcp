# SPDX-License-Identifier: AGPL-3.0-only
import os
from pathlib import Path

import pytest

from kapa_mcp import skill_comparisons

from kapa_mcp.__main__ import main
from kapa_mcp.config import ConfigurationError, Settings
from kapa_mcp.readers import Catalog, _PINS


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    root.mkdir()
    monkeypatch.setenv("KAPA_WORKSPACE", str(root))
    monkeypatch.setenv("KAPA_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.delenv("KAPA_INTEGRATED_SNAPSHOT", raising=False)
    return root


def test_split_default(workspace, monkeypatch):
    (workspace / "SOURCES.json").touch()
    for value in (None, "0"):
        if value:
            monkeypatch.setenv("KAPA_INTEGRATED_SNAPSHOT", value)
        assert Catalog(Settings.from_env())._location("kapa_skills") == (
            "kapa_skills",
            "",
        )


@pytest.mark.parametrize("value", ["", "true", " 1", "1 ", "unknown-value"])
def test_invalid_mode(workspace, monkeypatch, capsys, value):
    monkeypatch.setenv("KAPA_INTEGRATED_SNAPSHOT", value)
    assert main() == 2
    out = capsys.readouterr()
    assert not out.out and "KAPA_INTEGRATED_SNAPSHOT" in out.err
    assert "unknown-value" not in out.err


def test_invalid_snapshot(workspace, monkeypatch, capsys):
    monkeypatch.setenv("KAPA_INTEGRATED_SNAPSHOT", "1")
    assert main() == 2
    out = capsys.readouterr()
    assert not out.out and str(workspace) not in out.err
    monkeypatch.setenv("KAPA_JOBS_DIR", str(workspace / "jobs"))
    with pytest.raises(ConfigurationError):
        Settings.from_env()


@pytest.mark.parametrize(
    "failure", [None, "dirty", "revision", "content_head_verified"]
)
def test_verify_both(workspace, monkeypatch, failure):
    monkeypatch.setenv("KAPA_INTEGRATED_SNAPSHOT", "1")
    checked = []

    def state(self, repo):
        checked.append(repo)
        result = dict(revision=_PINS[repo][0], dirty=False, content_head_verified=True)
        if failure and len(checked) == 2:
            result[failure] = None
        return result

    monkeypatch.setattr(Catalog, "_git_state", state)
    if failure:
        with pytest.raises(ConfigurationError):
            Catalog(Settings.from_env())
    else:
        catalog = Catalog(Settings.from_env())
        for repo in _PINS:
            assert catalog._location(repo) == (".", repo)
    assert set(checked) == set(_PINS)


def test_sibling_comparison(workspace, monkeypatch):
    reference = workspace / "kapa_reference"
    reference.mkdir()
    monkeypatch.setenv("KAPA_INTEGRATED_SNAPSHOT", "1")
    seen = []

    def state(self, repo):
        assert self._root_path(repo) == reference / repo
        return dict(revision=_PINS[repo][0], dirty=False, content_head_verified=True)

    class Probe:
        def __init__(self, root, revision):
            seen.append((root, revision))
            self.revision = revision

    monkeypatch.setattr(Catalog, "_git_state", state)
    monkeypatch.setattr(skill_comparisons, "Snapshot", Probe)
    catalog = Catalog(Settings.from_env())
    catalog.get_comparisons("토지 보상")
    assert seen == [(reference, _PINS[r][0]) for r in ("kapa_skills", "kapa_knowledge")]
    for number, folder in enumerate(("first", "second"), 1):
        assert (
            catalog._root_path(f"kapa_edu_{number}") == workspace / "kapa_exam" / folder
        )


def test_invalid_child_no_fallback(workspace, monkeypatch):
    monkeypatch.setenv("KAPA_INTEGRATED_SNAPSHOT", "1")
    (workspace / "kapa_reference").touch()
    with pytest.raises(ConfigurationError):
        Catalog(Settings.from_env())


def test_real_sibling_sources(tmp_path, monkeypatch):
    path = os.getenv("KAPA_TEST_SIBLING_WORKSPACE")
    if not path:
        pytest.skip("requires pinned reference and exam checkouts")
    root = Path(path)
    catalog = Catalog(Settings(root, tmp_path / "jobs", integrated_snapshot=True))
    for repo, name in (("kapa_skills", "kapa"), ("kapa_knowledge", "knowledge")):
        doc = catalog.read_document(f"{repo}:00-{name}-start/SKILL.md")
        assert doc["head_verified"] and doc["revision"] == _PINS[repo][0]
    for qid in ("edu/1/accounting/35/01", "edu/2/appraisal_theory/35/01"):
        assert catalog.read_question(qid)["head_verified"]
    seen = []
    original = skill_comparisons.Snapshot

    def snapshot(directory, revision):
        result = original(directory, revision)
        seen.append((directory, result.revision))
        return result

    monkeypatch.setattr(skill_comparisons, "Snapshot", snapshot)
    assert catalog.get_comparisons("토지 보상")["status"] == "withheld"
    assert seen == [
        (root / "kapa_reference", _PINS[r][0])
        for r in ("kapa_skills", "kapa_knowledge")
    ]
