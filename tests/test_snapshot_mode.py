# SPDX-License-Identifier: AGPL-3.0-only
import pytest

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
