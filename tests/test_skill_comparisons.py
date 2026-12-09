# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic tracked snapshots exercise the public skill reader boundaries."""
import hashlib
import json
import subprocess
from unittest.mock import patch

import pytest

from kapa_mcp.config import Settings
from kapa_mcp import readers, skill_comparisons as consumer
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
def pilot(tmp_path, monkeypatch):
    workspace = tmp_path.resolve()
    skills, knowledge = workspace / "kapa_skills", workspace / "kapa_knowledge"
    for root in (skills, knowledge):
        root.mkdir()
        git(root, "init", "-q")
        save(root, ".gitattributes", "* text=auto eol=lf\n")
    source = ("부 칙 <법률 제123호, 2007. 10. 17.> ① 본문이다. 다만, " + QUOTE +
              " 부 칙 <법률 제123호, 2008. 10. 17.> ① 본문이다. 다만, 다른 공포 묶음이다.\n")
    source_hash = hashlib.sha256(save(skills, ADDENDUM, source).read_bytes()).hexdigest()
    save(skills, "00-kapa-start/SKILL.md", f"[Workflow](../{WORKFLOW})\n[Practitioner](../docs/PRACTITIONER.md)\n")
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
    index_path = write_json(skills, INDEX, data)
    revision = commit(skills)
    # Substitute a reviewed producer fixture, never a trust-on-first-use production path.
    monkeypatch.setattr(consumer, "PRODUCER_REVISION", revision)
    monkeypatch.setattr(consumer, "PRODUCER_HASHES", {INDEX: consumer.digest(index_path.read_bytes()), PAGE: page_hash})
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
    entry = catalog.read_document(route["entry_documents"][0])["content"]
    assert WORKFLOW in entry and consumer.PRACTITIONER in entry
    guide = catalog.read_document(candidate["practitioner_id"])
    assert guide["head_verified"] and guide["revision"] == revision
    assert "(comparisons/land.md)" in guide["content"]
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


@pytest.mark.parametrize("changed_repo", ["skills", "knowledge"])
@pytest.mark.parametrize("stage", ["search-skills", "search-lock", "search-knowledge", INDEX, RELATIONS, PAGE,
                                   ADDENDUM, "final-lock", "recheck-skills", "recheck-knowledge"])
def test_revision_change_between_reads_falls_back(pilot, changed_repo, stage):
    catalog, skills, knowledge, _, _ = pilot
    root = skills if changed_repo == "skills" else knowledge
    changed = False
    counts = {}
    legacy = Catalog._read
    comparison = Snapshot.read

    def mutate():
        nonlocal changed
        if not changed:
            changed = True
            save(root, "new.txt", "new revision")
            commit(root)

    def read_legacy(self, repo, path):
        result = legacy(self, repo, path)
        if (stage, repo, path) in {
            ("search-skills", "kapa_skills", "00-kapa-start/SKILL.md"),
            ("search-lock", "kapa_knowledge", "deps.lock"),
            ("search-knowledge", "kapa_knowledge", "issues/land/README.md"),
        }:
            mutate()
        return result

    def read_comparison(self, path, oid):
        result = comparison(self, path, oid)
        counts[path] = counts.get(path, 0) + 1
        boundary = path
        if path == "deps.lock":
            boundary = "final-lock" if counts[path] == 1 else "recheck-knowledge"
        elif path == INDEX and counts[path] == 2:
            boundary = "recheck-skills"
        if boundary == stage:
            mutate()
        return result

    with patch.object(Catalog, "_read", read_legacy), patch.object(Snapshot, "read", read_comparison):
        route = catalog.route_task("토지")
    assert changed and route["entry_documents"] == list(ENTRY_DOCUMENTS)
    if stage == "search-skills" and changed_repo == "knowledge":
        # Legacy has not observed knowledge yet: both phases use its new HEAD.
        # A move after its first read must still withhold enrichment.
        comparison, = route["comparisons"]
        observed = next(r for r in route["repositories"] if r["repo"] == "kapa_knowledge")
        assert observed["revision"] == git(knowledge, "rev-parse", "HEAD")
        assert comparison["knowledge_join_allowed"] is True
    else:
        assert route["comparisons"] == []
        assert any(w.startswith("skill_comparisons_withheld:") for w in route["warnings"])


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


@pytest.mark.parametrize("field", ["table", "scope", "intake", "method-role", "claim", "locator", "gate-edge",
                                   "wrong-target", "evidence", "coverage", "external", "relation-ref"])
def test_rehashed_producer_mutations_do_not_become_approved(pilot, field):
    catalog, skills, _, _, data = pilot
    asset = data["assets"][0]
    use = asset["uses"][0]
    page = (skills / PAGE).read_text(encoding="utf-8")
    claim = asset["claims"][0]
    evidence = asset["evidence"][0]
    target = VERSION + "#a70-p5"
    if field == "table":
        page = page.replace("# Pilot", "# Pilot\n| stale | table |")
    elif field in {"scope", "intake"}:
        use[{"scope": "object_scope", "intake": "intake"}[field]] = "changed"
        page = page.replace("### general", "### general\n| changed |")
    elif field == "method-role":
        use["method_uses"] = [{"id": "method_use/land/general/fixture", "role": "cross_check",
                               "label": "Fixture", "claim_refs": [claim["claim_id"]]}]
        page = page.replace("### general", "### general\n| Fixture (cross_check) |")
    elif field == "claim":
        claim["text"] = "changed"
        page = page.replace("fixture → fixture", "fixture → changed")
    elif field == "locator":
        evidence["locator"]["paragraph"] = 2
        evidence["locator_label"] = evidence["locator_label"].replace("①", "②")
        page = page.replace("①", "②")
    elif field in {"gate-edge", "wrong-target"}:
        source = "use/land/tax" if field == "gate-edge" else NODE
        asset["edges"].append({"type": "governed_by", "from": source, "to": target, "role": "primary",
                               "status": "source_checked", "claim_refs": [claim["claim_id"]]})
        page = page.replace("### tax" if source.endswith("tax") else "### general", f"### {source.split('/')[-1]}\n{target}")
        registry = json.loads((skills / RELATIONS).read_bytes())
        registry[0]["from"] = target
        data["relations_sha256"] = consumer.digest(write_json(skills, RELATIONS, registry).read_bytes())
    elif field == "evidence":
        excerpt = QUOTE.replace("선택한 ", "")
        evidence["quote"] = evidence["sentences"][0]["quote"] = excerpt
        page = page.replace(QUOTE, excerpt)
    elif field == "coverage":
        asset["uses"][-1]["coverage"] = "direct"
        page = page.replace("### tax", "### tax\nDirect")
    elif field == "external":
        asset["external_checks"]["tax"] = [{"label": "Unreviewed"}]
        page = page.replace("### tax", "### tax\nUnreviewed")
    else:
        asset["relation_refs"][0]["to"] = "skill/item-2"
        page = page.replace("### general", "### general\nskill/item-2")
    data["page_sha256"] = consumer.digest(save(skills, PAGE, page).read_bytes())
    write_json(skills, INDEX, data)
    commit(skills)
    assert_fallback(catalog)


def test_exact_law_and_standard_locators_reject_truncated_provisos():
    for kind, heading, version, path, prefix, selector in (
        ("law", "### 제12조(비교)", "law/006140@254883", "laws/example/example/source.md",
         "## 법 — 예\n<https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=254883>\n", {"article": 12}),
        ("standard", "## [610-1] 비교", "apps@2100000229230", "appraisal-practice-standards/example/example/source.md",
         "# 예\n<https://www.law.go.kr/LSW/admRulInfoP.do?admRulSeq=2100000229230>\n", {"section": "610-1"}),
    ):
        sentence = "다만, 조건을 모두 충족해야 예외를 적용한다."
        source = f"{prefix}{heading}\n\n① 본문이다. {sentence} <개정 2025. 1. 1.>\n\n1. 별도 항목\n"
        row = {"kind": kind, "line": 5, "quote": sentence, "heading": heading, "version": version}
        if kind == "law":
            row["instrument"] = "## 법 — 예"
        data = {"kind": "source", "path": path, "quote": sentence, "sentences": [row],
                "locator": {"kind": kind, "version": version, "paragraph": 1, "sentence_part": "proviso", **selector}}
        assert consumer.evidence_ranges(data, source)[0]["content"] == sentence
        data["quote"] = row["quote"] = "예외를 적용한다."
        with pytest.raises(consumer.Withheld, match="evidence_locator_mismatch"):
            consumer.evidence_ranges(data, source)


def legacy_route(catalog, task):
    with patch.object(consumer.SkillComparisons, "relevant", return_value=False):
        return catalog.route_task(task)


def assert_legacy_preserved(result, legacy, reason):
    assert result["warnings"] == legacy["warnings"] + [f"skill_comparisons_withheld: {reason}"]
    assert (result | {"warnings": legacy["warnings"]}) == legacy
    assert result["entry_documents"] == list(ENTRY_DOCUMENTS)
    assert result["comparisons"] == []


def test_large_tracked_knowledge_keeps_legacy_route(pilot):
    catalog, _, knowledge, _, _ = pilot
    # Legacy reads these notes twice (verification and search), so it can finish
    # under 64 MiB but cannot afford the optional third read. No large fixture is committed.
    chunk = (b"fixture padding\n" * (2 * 1024 * 1024 // 16))
    for i in range(14):
        save(knowledge, f"issues/large-{i}/README.md", chunk)
    commit(knowledge)
    legacy = legacy_route(catalog, "토지")
    assert legacy["candidates"] and legacy["dependency"]["resolved"]
    assert_legacy_preserved(catalog.route_task("토지"), legacy, "optional_budget_exhausted")


@pytest.mark.parametrize("failure", ["budget", "io"])
@pytest.mark.parametrize("stage", ["begin_route", "check_route_search", "load", "final_lock", "verify_reads", "check"])
def test_optional_route_failure_does_not_spend_legacy_budget(pilot, stage, failure):
    catalog, _, _, _, _ = pilot
    task = "토지"
    legacy = legacy_route(catalog, task)
    calls = []

    def fail(*args, **kwargs):
        calls.append(stage)
        if failure == "budget":
            # Exercise a real child-context sticky failure, not just an exception stub.
            readers._request_budget(read_bytes=readers.MAX_REQUEST_BYTES)
        raise OSError("optional I/O unavailable")

    if stage == "final_lock":
        original = Snapshot.read

        def read(snapshot, path, oid):
            return fail() if path == "deps.lock" else original(snapshot, path, oid)

        injection = patch.object(Snapshot, "read", read)
    else:
        owner = Snapshot if stage in {"verify_reads", "check"} else consumer.SkillComparisons
        injection = patch.object(owner, stage, fail)
    with injection:
        result = catalog.route_task(task)
    assert calls
    reason = "optional_budget_exhausted" if failure == "budget" else "comparison_content_unavailable"
    assert_legacy_preserved(result, legacy, reason)


@pytest.mark.parametrize("failure", ["budget", "io"])
@pytest.mark.parametrize("operation", ["relations", "evidence", "page", "practitioner"])
def test_optional_readers_withhold_on_failure(pilot, operation, failure):
    catalog, _, _, revision, _ = pilot
    calls = []

    def fail(*args, **kwargs):
        calls.append(operation)
        if failure == "budget":
            readers._request_budget(read_bytes=readers.MAX_REQUEST_BYTES)
        raise OSError("optional I/O unavailable")

    request = {
        "relations": lambda: catalog.get_skill_relations(NODE),
        "evidence": lambda: catalog.read_skill_evidence("addendum.selected", revision),
        "page": lambda: catalog.read_document(PAGE_ID),
        "practitioner": lambda: catalog.read_document("kapa_skills:" + consumer.PRACTITIONER),
    }[operation]
    assert request().get("status") != "withheld"
    with patch.object(consumer.SkillComparisons, {"page": "read_page", "practitioner": "read_page"}.get(operation, operation), fail):
        result = request()
    assert calls and result["status"] == "withheld"
    assert result["entry_documents"] == list(ENTRY_DOCUMENTS)
    assert not result.get("items") and not result.get("content") and not result.get("next_cursor")
    reason = "optional_budget_exhausted" if failure == "budget" else "comparison_content_unavailable"
    assert result["warnings"] == [f"skill_comparisons_withheld: {reason}"]


class BaseRouteCatalog(Catalog):
    """Frozen f9a1b9a route body with the common, unenriched hard guards."""

    @readers._bounded
    def route_task(self, task):
        result = self.search_knowledge(task, limit=10)
        entries = ["kapa_skills:00-kapa-start/SKILL.md",
                   "kapa_skills:rules/skill-reading-rules/SKILL.md",
                   "kapa_knowledge:00-knowledge-start/SKILL.md",
                   "kapa_knowledge:rules/knowledge-reading-rules/SKILL.md"]
        return {"task": task, "entry_documents": entries, "candidates": result["items"],
                "repositories": result["repositories"],
                "dependency": result["dependency"], "warnings": result["warnings"],
                "status": result["status"], "next_steps": ["Read entry and topic SKILL documents", "Read complete source sections and applicable versions", "Inspect relations and review evidence"],
                "coverage": "keyword candidates only; source and applicable-version verification remain required"}


def encoded(result):
    return json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")


def test_route_is_legacy_at_response_ceiling(pilot, monkeypatch):
    from kapa_mcp import readers

    catalog, _, _, _, _ = pilot
    original = BaseRouteCatalog(catalog.settings)
    task = "land"
    baseline = original.route_task(task)
    warning = "skill_comparisons_withheld: comparison_content_unavailable"
    template = baseline | {"warnings": [""]}
    fallback = template | {"warnings": ["", warning], "comparisons": []}
    overhead = len(encoded(fallback)) - len(encoded(template))

    def search(self, task, *, limit):
        return {"items": baseline["candidates"], "repositories": baseline["repositories"],
                "dependency": baseline["dependency"], "status": baseline["status"],
                "warnings": ["a" * padding]}

    def unavailable(*args):
        raise OSError("optional I/O unavailable")

    monkeypatch.setattr(Catalog, "search_knowledge", search)
    monkeypatch.setattr(consumer.SkillComparisons, "try_begin_route", unavailable)
    # Sweep an identical base response toward the actual hard byte cap, including
    # the exact threshold for adding the optional fields and the exact hard cap.
    padding = 0
    size = len(encoded(original.route_task(task)))
    for remaining in sorted({0, 1, 18, 19, overhead - 20, overhead - 1, overhead, overhead + 1, overhead + 20}):
        padding = readers.MAX_RESPONSE_BYTES - size - remaining
        legacy = original.route_task(task)
        result = catalog.route_task(task)
        assert len(encoded(legacy)) == readers.MAX_RESPONSE_BYTES - remaining
        assert len(encoded(result)) <= readers.MAX_RESPONSE_BYTES
        assert encoded({k: legacy[k] if k == "warnings" else result[k] for k in legacy}) == encoded(legacy)
        if remaining == 0:
            assert encoded(result) == encoded(legacy)
        if remaining >= overhead:
            assert result["warnings"][-1] == warning and result["comparisons"] == []


@pytest.mark.parametrize("stage", ["before_optional", "begin_route", "check_route_search", "load", "final_lock",
                                   "verify_reads", "check", "validate_output", "serialize_fallback", "serialize_final"])
def test_late_enrichment_returns_validated_legacy(pilot, monkeypatch, stage):
    from types import SimpleNamespace

    catalog, _, _, _, _ = pilot
    task = "land"
    now = 0.0
    original = BaseRouteCatalog(catalog.settings)
    real_time = readers.time
    clock = SimpleNamespace(monotonic=lambda: now, sleep=real_time.sleep)
    monkeypatch.setattr(readers, "time", clock)
    base = original.route_task(task)
    arrived = []
    # Give legacy successful but nearly exhausted wall time on both code paths.
    search = Catalog.search_knowledge

    def slow_search(*args, **kwargs):
        nonlocal now
        result = search(*args, **kwargs)
        now = readers.REQUEST_TIMEOUT - 1
        return result

    monkeypatch.setattr(Catalog, "search_knowledge", slow_search)
    assert encoded(original.route_task(task)) == encoded(base)
    now = 0.0

    def late():
        arrived.append(stage)
        now_query = readers._QUERY.get()
        assert now_query["deadline"] <= readers.REQUEST_TIMEOUT
        nonlocal now
        now = float(readers.REQUEST_TIMEOUT)

    if stage in {"begin_route", "check_route_search", "load", "verify_reads", "check"}:
        owner = Snapshot if stage in {"verify_reads", "check"} else consumer.SkillComparisons
        original_stage = getattr(owner, stage)

        def delayed(*args, **kwargs):
            outcome = original_stage(*args, **kwargs)
            late()
            return outcome

        monkeypatch.setattr(owner, stage, delayed)
    elif stage == "final_lock":
        original_read = Snapshot.read

        def read(self, path, oid):
            outcome = original_read(self, path, oid)
            if path == "deps.lock" and not arrived:
                late()
            return outcome

        monkeypatch.setattr(Snapshot, "read", read)
    elif stage in {"before_optional", "validate_output"}:
        original_method = Catalog._finish_enrichment if stage == "before_optional" else Catalog._content_safe
        method = "_finish_enrichment" if stage == "before_optional" else "_content_safe"

        def delayed(self, result, *args):
            if stage == "before_optional" or result.get("comparisons"):
                late()
            return original_method(self, result, *args)

        monkeypatch.setattr(Catalog, method, delayed)
    else:
        original_size = readers._response_size
        seen = 0
        if stage == "serialize_fallback":
            def unavailable(*args):
                raise OSError("optional I/O unavailable")

            monkeypatch.setattr(consumer.SkillComparisons, "try_begin_route", unavailable)

        def size(result):
            nonlocal seen
            value = original_size(result)
            if "comparisons" in result:
                seen += 1
                if seen == (1 if stage == "serialize_fallback" else 2):
                    late()
            return value

        monkeypatch.setattr(readers, "_response_size", size)

    result = catalog.route_task(task)
    assert arrived and encoded(result) == encoded(base)


@pytest.mark.parametrize("rejected", [INDEX, PAGE])
def test_bad_digest_never_enters_parse_cache(pilot, rejected):
    catalog, skills, _, _, data = pilot
    consumer.parse_index.cache_clear()
    approved = catalog.route_task("land")
    assert approved["comparisons"]
    before = consumer.parse_index.cache_info()
    if rejected == INDEX:
        data["assets"][0]["aliases"].append("unreviewed alias")
        write_json(skills, INDEX, data)
        reason = "unapproved_comparison_index"
    else:
        save(skills, PAGE, "# Unreviewed page")
        reason = "page_hash_mismatch"
    revision = commit(skills)
    result = catalog.read_skill_evidence("addendum.selected", revision)
    assert result["warnings"] == [f"skill_comparisons_withheld: {reason}"]
    assert consumer.parse_index.cache_info() == before
