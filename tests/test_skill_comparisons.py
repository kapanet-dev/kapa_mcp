# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic tracked snapshots exercise the public skill reader boundaries."""
import hashlib
import json
import subprocess
from unittest.mock import patch

import pytest

from kapa_mcp.config import Settings
from kapa_mcp.readers import Catalog, ENTRY_DOCUMENTS
from kapa_mcp.skill_comparisons import BLOB_URL, COMPENSATION, INDEX, PAGE, PURPOSES, RELATIONS, WORKFLOW, Snapshot

ADDENDUM = "sources/laws/land-compensation-act/act.addenda.txt"
QUOTE = "선택한 공포 묶음의 문장이다."
VERSION = "law/009295@289333"
NODE = "use/land/general"
PAGE_ID = "kapa_skills:" + PAGE


def git(root, *args):
    return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
                                    "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL).decode().strip()


def save(root, path, content):
    dest = root / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return dest


def write_json(root, path, data):
    return save(root, path, json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def commit(root):
    git(root, "add", "-A")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def pilot(tmp_path):
    workspace = tmp_path.resolve()
    skills, knowledge = workspace / "kapa_skills", workspace / "kapa_knowledge"
    for root in (skills, knowledge):
        root.mkdir()
        git(root, "init", "-q")
        save(root, ".gitattributes", "* text=auto eol=lf\n")
    source = ("부 칙 <법률 제123호, 2007. 10. 17.> ① 본문이다. 다만, " + QUOTE +
              " 부 칙 <법률 제123호, 2008. 10. 17.> ① 본문이다. 다만, 다른 공포 묶음이다.\n")
    source_hash = hashlib.sha256(save(skills, ADDENDUM, source).read_bytes()).hexdigest()
    save(skills, "00-kapa-start/SKILL.md", f"[Workflow](../{WORKFLOW})\n")
    save(skills, WORKFLOW, "[Land](../../../docs/comparisons/land.md)\n")
    save(skills, "docs/PRACTITIONER.md", "[Land](comparisons/land.md)\n")
    pin = commit(skills)
    eid = "addendum.selected"
    evidence = {"id": eid, "path": ADDENDUM, "snapshot_commit": pin, "kind": "source", "source_sha256": source_hash,
                "locator_label": "법률 제123호 부칙 ① 단서", "quote": QUOTE,
                "locator": {"kind": "addendum", "instrument": "법률", "number": 123, "promulgated": "2007-10-17",
                            "paragraph": 1, "sentence_part": "proviso", "version": VERSION},
                "sentences": [{"kind": "addendum", "line": 1, "promulgation": "부 칙 <법률 제123호, 2007. 10. 17.>",
                               "quote": QUOTE, "version": VERSION}]}
    cid = "land.claim"
    claim = {"claim_id": cid, "kind": "law", "effect": "must", "status": "source_checked", "text": "fixture",
             "conditions": {"summary": "fixture"}, "evidence_refs": [eid]}
    uses = [{"id": f"use/land/{p}", "purpose": p, "label": p, "intake": "confirm", "object_scope": "land",
             "coverage": "gateway_only" if p == "tax" else "direct", "claim_refs": [cid], "context_refs": [],
             "skill_ids": ["skill/land"], "method_uses": []} for p in PURPOSES]
    edges = [{"type": "same_asset_other_purpose", "from": a["id"], "to": b["id"], "status": "candidate", "claim_refs": []}
             for a in uses for b in uses if a != b]
    registry = [{"type": "cites", "from": NODE, "to": f"skill/item-{i}", "status": "confirmed",
                 "evidence": {"path": WORKFLOW, "quote": "fixture", "clause_id": VERSION}} for i in range(25)]
    registry[0]["to"] = "skill/land"
    registry_hash = hashlib.sha256(write_json(skills, RELATIONS, registry).read_bytes()).hexdigest()
    page = f"# Pilot\n`{pin}` legal_verified=false\n" + "".join(f"[Entry](../../{p})\n" for p in (WORKFLOW, COMPENSATION))
    for u in uses:
        purpose = u["purpose"]
        page += f'<a id="purpose-{purpose}"></a>\n### {purpose}\n[Claim](#claim-land-claim)\n'
    page += ('<a id="claims"></a>\n| <a id="claim-land-claim"></a>`land.claim` | law / must | fixture → fixture | '
             '[addendum.selected](#evidence-addendum-selected) | source_checked |\n<a id="evidence-addendum-selected"></a>\n\n'
             f'### `{eid}` — {evidence["locator_label"]}\n\n`source`\n'
             f'- [{VERSION} · 부 칙 <법률 제123호, 2007. 10. 17.> · 원문 1행]({BLOB_URL}/{pin}/{ADDENDUM}#L1): «{QUOTE}»\n')
    page_hash = hashlib.sha256(save(skills, PAGE, page).read_bytes()).hexdigest()
    data = {"schema_version": 1, "license": "AGPL-3.0-only", "source_commit": pin,
            "fixture_sha256": "a" * 64, "law_index_sha256": "a" * 64, "relations_sha256": registry_hash,
            "page_sha256": page_hash, "assets": [{"asset_id": "land", "aliases": ["토지", "land"], "page": PAGE,
                "entrypoints": [WORKFLOW, "docs/PRACTITIONER.md"], "fixture": "comparisons/fixtures/pilot-land-fixtures.json",
                "review": {"baseline": "fixture", "legal_verified": False}, "evidence": [evidence], "uses": uses,
                "claims": [claim], "edges": edges, "external_checks": {}, "checks": [{"id": "check/land/purpose",
                    "claim_refs": [cid], "allowed_values": [1], "fact_key": "purpose_count", "question": "Confirm purpose?",
                    "unknown_action": "hold"}], "relation_refs": [{"type": "cites", "from": NODE, "to": "skill/land"}]}]}
    write_json(skills, INDEX, data)
    revision = commit(skills)
    write_json(knowledge, "deps.lock", {"kapa_skills": {"commit": revision}})
    save(knowledge, "issues/land/README.md", "# 토지\n보상 근거\n")
    save(knowledge, "relations/relations.jsonl", "")
    commit(knowledge)
    return Catalog(Settings(workspace, workspace / "jobs")), skills, knowledge, revision, data


def assert_fallback(catalog):
    route = catalog.route_task("토지 경매")
    assert route["comparisons"] == []
    assert route["entry_documents"] == list(ENTRY_DOCUMENTS)
    assert any(s.startswith("skill_comparisons_withheld:") for s in route["warnings"])
    assert any(item["repo"] == "kapa_knowledge" for item in route["candidates"])
    relations = catalog.get_skill_relations(NODE)
    assert relations["items"] == [] and relations["status"] == "withheld"
    assert relations["entry_documents"] == list(ENTRY_DOCUMENTS)
    assert not catalog.get_relations("issue/land")["items"]


def test_navigation_and_exact_source_range(pilot):
    catalog, _, _, revision, _ = pilot
    route = catalog.route_task("토지 일반 또는 담보")
    candidate, = route["comparisons"]
    assert {p["purpose"] for p in candidate["purpose_candidates"]} == {"general", "collateral"}
    assert candidate["knowledge_join_allowed"] is True
    assert WORKFLOW in catalog.read_document(route["entry_documents"][0])["content"]
    assert PAGE in catalog.read_document(candidate["workflow_id"])["content"]
    assert candidate["page_id"] == PAGE_ID
    assert "`addendum.selected`" in catalog.read_document(PAGE_ID)["content"]
    response = catalog.read_skill_evidence("addendum.selected", revision)
    assert response["content"] == QUOTE and response["content_kind"] == "source"
    assert response["edition"] == VERSION and response["promulgation_id"]["date"] == "2007-10-17"
    assert response["source_url"].startswith("https://www.law.go.kr/") and response["legal_verified"] is False
    assert catalog.read_skill_evidence("addendum.selected", "f" * 40)["status"] == "withheld"
    assert catalog.read_skill_evidence("unregistered", revision)["status"] == "withheld"
    for path in (ADDENDUM, INDEX, RELATIONS, "docs/comparisons/unregistered.md"):
        with pytest.raises(ValueError, match="allowlist"):
            catalog.read_document("kapa_skills:" + path)


@pytest.mark.parametrize("failure", ["missing", "parse", "schema", "page_hash", "page_consistency", "claim_consistency", "source_hash",
                                    "registry_hash", "escape", "symlink", "dirty", "wrong_promulgation"])
def test_bad_snapshot_falls_back(pilot, failure):
    catalog, skills, _, _, data = pilot
    e = data["assets"][0]["evidence"][0]
    if failure == "missing":
        (skills / INDEX).unlink()
    elif failure == "parse":
        save(skills, INDEX, "{")
    elif failure == "schema":
        data["schema_version"] = True
    elif failure == "page_hash":
        data["page_sha256"] = "0" * 64
    elif failure == "page_consistency":
        path = skills / PAGE
        page = path.read_text(encoding="utf-8").replace("evidence-addendum-selected", "evidence-unknown")
        data["page_sha256"] = hashlib.sha256(save(skills, PAGE, page).read_bytes()).hexdigest()
    elif failure == "claim_consistency":
        data["assets"][0]["claims"][0]["text"] = "diverged claim"
    elif failure == "source_hash":
        e["source_sha256"] = "0" * 64
    elif failure == "registry_hash":
        data["relations_sha256"] = "0" * 64
    elif failure == "escape":
        e["path"] = "../outside/source.md"
    elif failure == "symlink":
        # A Git tracked symlink is refused even on Windows with core.symlinks=false.
        link = subprocess.check_output(["git", "-C", str(skills), "hash-object", "-w", "--stdin"], input=b"../outside").decode().strip()
        save(skills, PAGE, "../outside")
        git(skills, "-c", "core.symlinks=false", "update-index", "--cacheinfo", f"120000,{link},{PAGE}")
        git(skills, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "link")
        git(skills, "-c", "core.symlinks=false", "checkout-index", "-f", "--", PAGE)
    elif failure == "dirty":
        save(skills, "dirty.txt", "untracked")
    else:
        e["locator"]["promulgated"] = "2008-10-17"
    if failure not in {"missing", "parse", "symlink", "dirty"}:
        write_json(skills, INDEX, data)
    if failure not in {"dirty", "symlink"}:
        commit(skills)
    assert_fallback(catalog)


def test_revision_change_during_read_falls_back(pilot):
    catalog, skills, _, _, _ = pilot
    original = Snapshot.read
    changed = False

    def read(self, path, oid):
        nonlocal changed
        result = original(self, path, oid)
        if path == INDEX and not changed:
            changed = True
            save(skills, "new.txt", "new revision")
            commit(skills)
        return result

    with patch.object(Snapshot, "read", read):
        route = catalog.route_task("토지")
    assert changed and route["comparisons"] == []
    assert route["entry_documents"] == list(ENTRY_DOCUMENTS)
    assert "skill_comparisons_withheld: revision_changed" in route["warnings"]


def test_lock_mismatch_keeps_skills_only(pilot):
    catalog, _, knowledge, revision, _ = pilot
    locked = "f" * 40
    write_json(knowledge, "deps.lock", {"kapa_skills": {"commit": locked}})
    commit(knowledge)
    comparison, = catalog.route_task("토지 보상")["comparisons"]
    assert comparison["revision"] == revision and comparison["locked_revision"] == locked
    assert comparison["knowledge_join_allowed"] is False
    assert any(s.startswith("knowledge_join_withheld:") for s in comparison["warnings"])
    assert catalog.read_skill_evidence("addendum.selected", revision)["content"] == QUOTE


def test_relation_cursor_is_bound_and_expires(pilot):
    catalog, skills, _, _, _ = pilot
    first = catalog.get_skill_relations(NODE, ["CITES ", "cites"])
    cursor = first["next_cursor"]
    assert len(first["items"]) == 20
    assert len(catalog.get_skill_relations(NODE, ["cites"], cursor)["items"]) == 5
    for node, types, token in (("use/land/tax", ["cites"], cursor),
                               (NODE, ["cites", "overrides"], cursor),
                               (NODE, ["cites"], cursor[:-1] + ("0" if cursor[-1] != "0" else "1"))):
        failed = catalog.get_skill_relations(node, types, token)
        assert failed["items"] == [] and failed["entry_documents"] == list(ENTRY_DOCUMENTS)
        assert failed["warnings"] == ["skill_comparisons_withheld: invalid_cursor"]
    with patch("kapa_mcp.skill_comparisons.time", wraps=__import__("time")) as clock:
        clock.monotonic.return_value = int(cursor.split(".")[1])
        assert catalog.get_skill_relations(NODE, ["cites"], cursor)["status"] == "withheld"
    save(skills, "new.txt", "different revision")
    commit(skills)
    assert catalog.get_skill_relations(NODE, ["cites"], cursor)["status"] == "withheld"
