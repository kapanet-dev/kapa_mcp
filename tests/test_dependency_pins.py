# SPDX-License-Identifier: AGPL-3.0-only
"""Offline pin contract; fixture copied from knowledge 6de04779899ca83eb94165bb93e624c1bb9c8142."""

import json
from pathlib import Path

import pytest

from kapa_mcp.config import ConfigurationError, Settings
from kapa_mcp.setup import (
    SetupError,
    load_manifest,
    load_pins,
    parse_manifest,
    validate_dependency_pins,
)


def test_packaged_pins_match_knowledge_dependency():
    text = (
        Path(__file__)
        .with_name("fixtures")
        .joinpath("knowledge-deps.lock")
        .read_text("utf-8")
    )
    validate_dependency_pins(load_pins(), text)


@pytest.mark.parametrize(
    "kind", ["skills", "vendor", "worktree", "missing", "malformed"]
)
def test_inconsistent_dependency_pins_rejected(kind):
    pins = load_pins()
    commit = pins["kapa_skills"]["commit"]
    lock = {"kapa_skills": {"commit": commit, "vendor": {"commit": commit}}}
    if kind == "skills":
        pins["kapa_skills"]["commit"] = "0" * 40
    elif kind == "vendor":
        lock["kapa_skills"]["vendor"]["commit"] = "0" * 40
    elif kind == "worktree":
        lock["kapa_skills"]["commit"] = "WORKTREE"
    elif kind == "missing":
        lock = {}
    text = "not JSON" if kind == "malformed" else json.dumps(lock)
    with pytest.raises(SetupError, match="deps.lock must match"):
        validate_dependency_pins(pins, text)


def _manifest(layout, names, **extra):
    data = {
        "SPDX-License-Identifier": "AGPL-3.0-only",
        "layout": layout,
        "repositories": {
            name: {"url": f"https://github.com/kapanet-dev/{name}", "commit": "a" * 40}
            for name in names
        },
    }
    data.update(extra)
    return data


def test_bundled_pins_use_kapa_exam_layout():
    layout, pins = load_manifest()
    assert layout == "kapa_exam-first-second-shared"
    assert list(pins) == ["kapa_exam", "kapa_skills", "kapa_knowledge"]


def test_old_workspace_fails_clearly_with_or_without_layout_env(tmp_path, monkeypatch):
    (tmp_path / "ws" / "kapa_edu_1").mkdir(parents=True)
    monkeypatch.setenv("KAPA_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setenv("KAPA_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.delenv("KAPA_LAYOUT", raising=False)
    with pytest.raises(
        ConfigurationError, match="run kapa-mcp-setup into a new workspace"
    ):
        Settings.from_env()
    monkeypatch.setenv("KAPA_LAYOUT", "legacy")
    with pytest.raises(
        ConfigurationError, match="KAPA_LAYOUT=legacy is no longer supported"
    ):
        Settings.from_env()
    (tmp_path / "ws" / "kapa_exam").mkdir()
    monkeypatch.delenv("KAPA_LAYOUT")
    assert Settings.from_env().layout == "kapa_exam-first-second-shared"


def test_kapa_exam_manifest_is_accepted_and_checks_dependency_pins():
    data = _manifest(
        "kapa_exam-first-second-shared", ["kapa_exam", "kapa_skills", "kapa_knowledge"]
    )
    layout, pins = parse_manifest(json.dumps(data))
    assert layout == "kapa_exam-first-second-shared" and set(pins) == {
        "kapa_exam",
        "kapa_skills",
        "kapa_knowledge",
    }
    commit = pins["kapa_skills"]["commit"]
    validate_dependency_pins(
        pins,
        json.dumps({"kapa_skills": {"commit": commit, "vendor": {"commit": commit}}}),
    )


# The removed four-checkout layout must be rejected like any unknown tag.
LEGACY = ["kapa_edu_1", "kapa_edu_2", "kapa_skills", "kapa_knowledge"]
NEW = ["kapa_exam", "kapa_skills", "kapa_knowledge"]


@pytest.mark.parametrize(
    "kind",
    [
        "missing",
        "null",
        "unknown",
        "alias",
        "in-entry",
        "extra-key",
        "legacy",
        "legacy-with-exam",
        "new-with-edu",
        "new-plus-edu",
        "not-object",
    ],
)
def test_missing_or_extra_layout_tag_rejected(kind):
    exam = "kapa_exam-first-second-shared"
    if kind == "missing":
        data = _manifest(exam, NEW)
        del data["layout"]
    elif kind == "null":
        data = _manifest(None, NEW)
    elif kind == "unknown":
        data = _manifest("kapa_exam", NEW)
    elif kind == "alias":
        data = _manifest("Kapa_exam-first-second-shared", NEW)
    elif kind == "in-entry":
        data = _manifest(exam, NEW)
        data["repositories"]["kapa_exam"]["layout"] = exam
    elif kind == "extra-key":
        data = _manifest(exam, NEW, layouts=[exam])
    elif kind == "legacy":
        data = _manifest("legacy", LEGACY)
    elif kind == "legacy-with-exam":
        data = _manifest("legacy", NEW)
    elif kind == "new-with-edu":
        data = _manifest(exam, LEGACY)
    elif kind == "new-plus-edu":
        data = _manifest(exam, NEW + ["kapa_edu_1"])
    else:
        data = [_manifest(exam, NEW)]
    with pytest.raises(SetupError, match="manifest|pin"):
        parse_manifest(json.dumps(data))
