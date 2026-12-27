# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic tracked snapshots exercise the public skill reader boundaries."""

import hashlib
import json
import subprocess
from unittest.mock import patch

import pytest

from kapa_mcp.config import MIN_SKILL_RESPONSE_BYTES, Settings
from kapa_mcp import readers, skill_comparisons as consumer
from kapa_mcp.readers import Catalog
from kapa_mcp.skill_comparisons import ENTRY_DOCUMENTS
from kapa_mcp.skill_comparisons import (
    BLOB_URL,
    COMPENSATION,
    INDEX,
    PAGE,
    PURPOSES,
    RELATIONS,
    WORKFLOW,
)

ADDENDUM = "sources/laws/land-compensation-act/act.addenda.txt"
QUOTE = "선택한 공포 묶음의 문장이다."
VERSION = "law/009295@289333"
NODE = "use/land/general"
PAGE_ID = "kapa_skills:" + PAGE


def git(root, *args):
    return (
        subprocess.check_output(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "-c",
                "commit.gpgsign=false",
                "-C",
                str(root),
                *args,
            ],
            stderr=subprocess.DEVNULL,
        )
        .decode()
        .strip()
    )


def save(root, path, content):
    dest = root / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return dest


def write_json(root, path, data):
    return save(root, path, json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def commit(root):
    git(root, "add", "-A")
    git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-qm",
        "fixture",
    )
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    workspace = tmp_path.resolve()
    skills, knowledge = workspace / "kapa_skills", workspace / "kapa_knowledge"
    for root in (skills, knowledge):
        root.mkdir()
        git(root, "init", "-q")
        save(root, ".gitattributes", "* text=auto eol=lf\n")
    source = (
        "부 칙 <법률 제123호, 2007. 10. 17.> ① 본문이다. 다만, "
        + QUOTE
        + " 부 칙 <법률 제123호, 2008. 10. 17.> ① 본문이다. 다만, 다른 공포 묶음이다.\n"
    )
    source_hash = hashlib.sha256(
        save(skills, ADDENDUM, source).read_bytes()
    ).hexdigest()
    save(
        skills,
        "00-kapa-start/SKILL.md",
        f"[Workflow](../{WORKFLOW})\n[Practitioner](../docs/PRACTITIONER.md)\n",
    )
    save(skills, COMPENSATION, "Compensation chain\n")
    save(skills, WORKFLOW, "[Land](../../../docs/comparisons/land.md)\n")
    save(skills, "docs/PRACTITIONER.md", "[Land](comparisons/land.md)\n")
    pin = commit(skills)
    eid = "addendum.selected"
    evidence = {
        "id": eid,
        "path": ADDENDUM,
        "snapshot_commit": pin,
        "kind": "source",
        "source_sha256": source_hash,
        "locator_label": "법률 제123호 부칙 ① 단서",
        "quote": QUOTE,
        "locator": {
            "kind": "addendum",
            "instrument": "법률",
            "number": 123,
            "promulgated": "2007-10-17",
            "paragraph": 1,
            "sentence_part": "proviso",
            "version": VERSION,
        },
        "sentences": [
            {
                "kind": "addendum",
                "line": 1,
                "promulgation": "부 칙 <법률 제123호, 2007. 10. 17.>",
                "quote": QUOTE,
                "version": VERSION,
            }
        ],
    }
    cid = "land.claim"
    claim = {
        "claim_id": cid,
        "kind": "law",
        "effect": "must",
        "status": "source_checked",
        "text": "fixture",
        "conditions": {"summary": "fixture"},
        "evidence_refs": [eid],
    }
    uses = [
        {
            "id": f"use/land/{p}",
            "purpose": p,
            "label": p,
            "intake": "confirm",
            "object_scope": "land",
            "coverage": "gateway_only" if p == "tax" else "direct",
            "claim_refs": [cid],
            "context_refs": [],
            "skill_ids": ["skill/land"],
            "method_uses": [],
        }
        for p in PURPOSES
    ]
    edges = [
        {
            "type": "same_asset_other_purpose",
            "from": a["id"],
            "to": b["id"],
            "status": "candidate",
            "claim_refs": [],
        }
        for a in uses
        for b in uses
        if a != b
    ]
    registry = [
        {
            "type": "cites",
            "from": NODE,
            "to": f"skill/item-{i}",
            "status": "confirmed",
            "evidence": {"path": WORKFLOW, "quote": "fixture", "clause_id": VERSION},
        }
        for i in range(25)
    ]
    registry[0]["to"] = "skill/land"
    registry_hash = hashlib.sha256(
        write_json(skills, RELATIONS, registry).read_bytes()
    ).hexdigest()
    page = f"# Pilot\n`{pin}` legal_verified=false\n" + "".join(
        f"[Entry](../../{p})\n" for p in (WORKFLOW, COMPENSATION)
    )
    for u in uses:
        purpose = u["purpose"]
        page += f'<a id="purpose-{purpose}"></a>\n### {purpose}\n[Claim](#claim-land-claim)\n'
    page += (
        '<a id="claims"></a>\n| <a id="claim-land-claim"></a>`land.claim` | law / must | fixture → fixture | '
        '[addendum.selected](#evidence-addendum-selected) | source_checked |\n<a id="evidence-addendum-selected"></a>\n\n'
        f"### `{eid}` — {evidence['locator_label']}\n\n`source`\n"
        f"- [{VERSION} · 부 칙 <법률 제123호, 2007. 10. 17.> · 원문 1행]({BLOB_URL}/{pin}/{ADDENDUM}#L1): «{QUOTE}»\n"
    )
    page_hash = hashlib.sha256(save(skills, PAGE, page).read_bytes()).hexdigest()
    data = {
        "schema_version": 1,
        "license": "AGPL-3.0-only",
        "source_commit": pin,
        "fixture_sha256": "a" * 64,
        "law_index_sha256": "a" * 64,
        "relations_sha256": registry_hash,
        "page_sha256": page_hash,
        "assets": [
            {
                "asset_id": "land",
                "aliases": ["토지", "land"],
                "page": PAGE,
                "entrypoints": [WORKFLOW, "docs/PRACTITIONER.md"],
                "fixture": "comparisons/fixtures/pilot-land-fixtures.json",
                "review": {"baseline": "fixture", "legal_verified": False},
                "evidence": [evidence],
                "uses": uses,
                "claims": [claim],
                "edges": edges,
                "external_checks": {},
                "checks": [
                    {
                        "id": "check/land/purpose",
                        "claim_refs": [cid],
                        "allowed_values": [1],
                        "fact_key": "purpose_count",
                        "question": "Confirm purpose?",
                        "unknown_action": "hold",
                    }
                ],
                "relation_refs": [{"type": "cites", "from": NODE, "to": "skill/land"}],
            }
        ],
    }
    index_path = write_json(skills, INDEX, data)
    revision = commit(skills)
    # Substitute a reviewed producer fixture, never a trust-on-first-use production path.
    monkeypatch.setattr(consumer, "PRODUCER_REVISION", revision)
    monkeypatch.setattr(
        consumer,
        "PRODUCER_HASHES",
        {INDEX: consumer.digest(index_path.read_bytes()), PAGE: page_hash},
    )
    write_json(knowledge, "deps.lock", {"kapa_skills": {"commit": revision}})
    save(knowledge, "issues/land/README.md", "# 토지\n보상 근거\n")
    save(knowledge, "relations/relations.jsonl", "")
    commit(knowledge)
    return (
        Catalog(Settings(workspace, workspace / "jobs")),
        skills,
        knowledge,
        revision,
        data,
    )


def assert_fallback(catalog):
    route = catalog.get_comparisons("토지 경매")
    assert route["status"] == "withheld"
    assert encoded(route) == readers.COMPARISON_FALLBACK_BYTES
    assert any(
        item["repo"] == "kapa_knowledge"
        for item in catalog.route_task("토지 경매")["candidates"]
    )
    relations = catalog.get_skill_relations(NODE)
    assert "items" not in relations and relations["status"] == "withheld"
    assert encoded(relations) == readers.COMPARISON_FALLBACK_BYTES
    assert not catalog.get_relations("issue/land")["items"]


def test_navigation_and_exact_source_range(pilot):
    catalog, _, _, revision, _ = pilot
    route = catalog.get_comparisons("토지 일반 또는 담보")
    (candidate,) = route["comparisons"]
    assert {p["purpose"] for p in candidate["purpose_candidates"]} == {
        "general",
        "collateral",
    }
    assert candidate["knowledge_join_allowed"] is True
    entry = catalog.read_skill_page(route["entry_documents"][0], revision)["content"]
    assert WORKFLOW in entry and consumer.PRACTITIONER in entry
    guide = catalog.read_skill_page(candidate["practitioner_id"], revision)
    assert guide["head_verified"] and guide["revision"] == revision
    first = catalog.read_skill_page(candidate["practitioner_id"], revision, max_chars=5)
    assert first["next_offset"] == 5 and "next_cursor" not in first
    assert "(comparisons/land.md)" in guide["content"]
    assert (
        PAGE in catalog.read_skill_page(candidate["workflow_id"], revision)["content"]
    )
    chain = candidate["compensation_workflow_id"]
    assert chain == f"kapa_skills:{COMPENSATION}"
    assert "Compensation chain" in catalog.read_skill_page(chain, revision)["content"]
    for other in ENTRY_DOCUMENTS[1:]:
        assert catalog.read_skill_page(other, revision)["status"] == "withheld"
    assert candidate["page_id"] == PAGE_ID
    assert (
        "`addendum.selected`" in catalog.read_skill_page(PAGE_ID, revision)["content"]
    )
    response = catalog.read_skill_evidence("addendum.selected", revision)
    assert response["content"] == QUOTE and response["content_kind"] == "source"
    assert (
        response["edition"] == VERSION
        and response["promulgation_id"]["date"] == "2007-10-17"
    )
    assert (
        response["source_url"].startswith("https://www.law.go.kr/")
        and response["legal_verified"] is False
    )
    assert (
        catalog.read_skill_evidence("addendum.selected", "f" * 40)["status"]
        == "withheld"
    )
    assert catalog.read_skill_evidence("unregistered", revision)["status"] == "withheld"
    for path in (
        ADDENDUM,
        INDEX,
        RELATIONS,
        consumer.PRACTITIONER,
        PAGE,
        "docs/comparisons/unregistered.md",
    ):
        with pytest.raises(ValueError, match="allowlist"):
            catalog.read_document("kapa_skills:" + path)
        if path != PAGE and path != consumer.PRACTITIONER:
            assert (
                catalog.read_skill_page("kapa_skills:" + path, revision)["status"]
                == "withheld"
            )


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "parse",
        "schema",
        "page_hash",
        "page_consistency",
        "claim_consistency",
        "source_hash",
        "registry_hash",
        "escape",
        "symlink",
        "wrong_promulgation",
    ],
)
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
        page = path.read_text(encoding="utf-8").replace(
            "evidence-addendum-selected", "evidence-unknown"
        )
        data["page_sha256"] = hashlib.sha256(
            save(skills, PAGE, page).read_bytes()
        ).hexdigest()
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
        link = (
            subprocess.check_output(
                ["git", "-C", str(skills), "hash-object", "-w", "--stdin"],
                input=b"../outside",
            )
            .decode()
            .strip()
        )
        save(skills, PAGE, "../outside")
        git(
            skills,
            "-c",
            "core.symlinks=false",
            "update-index",
            "--cacheinfo",
            f"120000,{link},{PAGE}",
        )
        git(
            skills,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-qm",
            "link",
        )
        git(skills, "-c", "core.symlinks=false", "checkout-index", "-f", "--", PAGE)
    else:
        e["locator"]["promulgated"] = "2008-10-17"
    if failure not in {"missing", "parse", "symlink"}:
        write_json(skills, INDEX, data)
    if failure != "symlink":
        commit(skills)
    assert_fallback(catalog)


def test_lock_mismatch_keeps_skills_only(pilot):
    catalog, _, knowledge, revision, _ = pilot
    locked = "f" * 40
    write_json(knowledge, "deps.lock", {"kapa_skills": {"commit": locked}})
    commit(knowledge)
    (comparison,) = catalog.get_comparisons("토지 보상")["comparisons"]
    assert (
        comparison["revision"] == revision and comparison["locked_revision"] == locked
    )
    assert comparison["knowledge_join_allowed"] is False
    assert any(s.startswith("knowledge_join_withheld:") for s in comparison["warnings"])
    assert (
        catalog.read_skill_evidence("addendum.selected", revision)["content"] == QUOTE
    )


def test_relation_cursor_is_bound_and_expires(pilot):
    catalog, skills, _, _, _ = pilot
    first = catalog.get_skill_relations(NODE, ["CITES ", "cites"])
    cursor = first["next_cursor"]
    assert len(first["items"]) == 20
    assert len(catalog.get_skill_relations(NODE, ["cites"], cursor)["items"]) == 5
    for node, types, token in (
        ("use/land/tax", ["cites"], cursor),
        (NODE, ["cites", "overrides"], cursor),
        (NODE, ["cites"], cursor[:-1] + ("0" if cursor[-1] != "0" else "1")),
    ):
        failed = catalog.get_skill_relations(node, types, token)
        assert "items" not in failed
        assert failed["warnings"] == ["comparison_withheld"]
    with patch("kapa_mcp.skill_comparisons.time", wraps=__import__("time")) as clock:
        clock.monotonic.return_value = int(cursor.split(".")[1])
        assert (
            catalog.get_skill_relations(NODE, ["cites"], cursor)["status"] == "withheld"
        )
    save(skills, "new.txt", "different revision")
    commit(skills)
    assert catalog.get_skill_relations(NODE, ["cites"], cursor)["status"] == "withheld"


@pytest.mark.parametrize(
    "field",
    [
        "table",
        "scope",
        "intake",
        "method-role",
        "claim",
        "locator",
        "gate-edge",
        "wrong-target",
        "evidence",
        "coverage",
        "external",
        "relation-ref",
    ],
)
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
        use["method_uses"] = [
            {
                "id": "method_use/land/general/fixture",
                "role": "cross_check",
                "label": "Fixture",
                "claim_refs": [claim["claim_id"]],
            }
        ]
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
        asset["edges"].append(
            {
                "type": "governed_by",
                "from": source,
                "to": target,
                "role": "primary",
                "status": "source_checked",
                "claim_refs": [claim["claim_id"]],
            }
        )
        page = page.replace(
            "### tax" if source.endswith("tax") else "### general",
            f"### {source.split('/')[-1]}\n{target}",
        )
        registry = json.loads((skills / RELATIONS).read_bytes())
        registry[0]["from"] = target
        data["relations_sha256"] = consumer.digest(
            write_json(skills, RELATIONS, registry).read_bytes()
        )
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
        (
            "law",
            "### 제12조(비교)",
            "law/006140@254883",
            "laws/example/example/source.md",
            "## 법 — 예\n<https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=254883>\n",
            {"article": 12},
        ),
        (
            "standard",
            "## [610-1] 비교",
            "apps@2100000229230",
            "appraisal-practice-standards/example/example/source.md",
            "# 예\n<https://www.law.go.kr/LSW/admRulInfoP.do?admRulSeq=2100000229230>\n",
            {"section": "610-1"},
        ),
    ):
        sentence = "다만, 조건을 모두 충족해야 예외를 적용한다."
        source = f"{prefix}{heading}\n\n① 본문이다. {sentence} <개정 2025. 1. 1.>\n\n1. 별도 항목\n"
        row = {
            "kind": kind,
            "line": 5,
            "quote": sentence,
            "heading": heading,
            "version": version,
        }
        if kind == "law":
            row["instrument"] = "## 법 — 예"
        data = {
            "kind": "source",
            "path": path,
            "quote": sentence,
            "sentences": [row],
            "locator": {
                "kind": kind,
                "version": version,
                "paragraph": 1,
                "sentence_part": "proviso",
                **selector,
            },
        }
        assert consumer.evidence_ranges(data, source)[0]["content"] == sentence
        data["quote"] = row["quote"] = "예외를 적용한다."
        with pytest.raises(consumer.Withheld, match="evidence_locator_mismatch"):
            consumer.evidence_ranges(data, source)


class BaseRouteCatalog(Catalog):
    """Frozen f9a1b9a route body with the common, unenriched hard guards."""

    @readers._bounded
    def route_task(self, task):
        result = self.search_knowledge(task, limit=10)
        entries = [
            "kapa_skills:00-kapa-start/SKILL.md",
            "kapa_skills:rules/skill-reading-rules/SKILL.md",
            "kapa_knowledge:00-knowledge-start/SKILL.md",
            "kapa_knowledge:rules/knowledge-reading-rules/SKILL.md",
        ]
        return {
            "task": task,
            "entry_documents": entries,
            "candidates": result["items"],
            "repositories": result["repositories"],
            "dependency": result["dependency"],
            "warnings": result["warnings"],
            "status": result["status"],
            "next_steps": [
                "Read entry and topic SKILL documents",
                "Read complete source sections and applicable versions",
                "Inspect relations and review evidence",
            ],
            "coverage": "keyword candidates only; source and applicable-version verification remain required",
        }


def encoded(result):
    return json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")


def test_legacy_route_differential(pilot, monkeypatch):
    catalog, _, _, _, _ = pilot
    base = BaseRouteCatalog(catalog.settings)

    def forbidden(*args):
        pytest.fail("legacy route consulted comparisons")

    monkeypatch.setattr(consumer.SkillComparisons, "comparisons", forbidden)
    for task in (
        "land",
        "토지 일반 또는 담보",
        "토지 경매",
        "토지 보상",
        "미불용지 보상 업무",
        "unrelated",
        "",
    ):
        assert encoded(catalog.route_task(task)) == encoded(base.route_task(task))
    task = "land"
    size = len(encoded(base.route_task(task)))
    for cap in (size - 1, size, size + 1, size + 18, size + 19, 1024 * 1024):
        monkeypatch.setattr(readers, "MAX_RESPONSE_BYTES", cap)
        if cap < size:
            for service in (base, catalog):
                with pytest.raises(ValueError, match="Response exceeds size limit"):
                    service.route_task(task)
        else:
            assert encoded(catalog.route_task(task)) == encoded(base.route_task(task))


@pytest.mark.parametrize("rejected", [INDEX, PAGE])
def test_bad_digest_never_enters_parse_cache(pilot, rejected):
    catalog, skills, _, _, data = pilot
    consumer.parse_index.cache_clear()
    approved = catalog.get_comparisons("land")
    assert approved["comparisons"]
    before = consumer.parse_index.cache_info()
    if rejected == INDEX:
        data["assets"][0]["aliases"].append("unreviewed alias")
        write_json(skills, INDEX, data)
    else:
        save(skills, PAGE, "# Unreviewed page")
    revision = commit(skills)
    result = catalog.read_skill_evidence("addendum.selected", revision)
    assert encoded(result) == readers.COMPARISON_FALLBACK_BYTES
    assert consumer.parse_index.cache_info() == before


def requests(catalog, revision):
    return {
        "comparisons": lambda: catalog.get_comparisons("land"),
        "relations": lambda: catalog.get_skill_relations(NODE),
        "evidence": lambda: catalog.read_skill_evidence("addendum.selected", revision),
        "page": lambda: catalog.read_skill_page(PAGE_ID, revision),
        "guide": lambda: catalog.read_skill_page(
            "kapa_skills:" + consumer.PRACTITIONER, revision
        ),
    }


@pytest.mark.parametrize(
    "operation", ["comparisons", "relations", "evidence", "page", "guide"]
)
def test_faults_between_every_git_call(pilot, monkeypatch, operation):
    from types import SimpleNamespace

    catalog, _, _, revision, _ = pilot
    request = requests(catalog, revision)[operation]
    real = consumer._capture_git
    tape = []

    def record(command, env):
        answer = real(command, env)
        tape.append((command, answer))
        return answer

    with patch.object(consumer, "_capture_git", record):
        assert request()["status"] == "ok"
    now = 0
    monkeypatch.setattr(consumer, "time", SimpleNamespace(monotonic=lambda: now))
    monkeypatch.setattr(readers, "time", consumer.time)
    for position in range(len(tape)):
        for fault in ("thread", "spawn", "bytes", "entries", "deadline"):
            now = 0
            calls = 0

            def inject(command, env):
                nonlocal calls, now
                index = calls
                calls += 1
                assert command == tape[index][0]
                if index == position:
                    if fault == "thread":
                        raise RuntimeError("can't start new thread")
                    if fault == "spawn":
                        raise OSError("spawn failed")
                    if fault == "deadline":
                        now = readers.REQUEST_TIMEOUT
                    else:
                        readers._request_budget(
                            **(
                                {"read_bytes": readers.MAX_REQUEST_BYTES + 1}
                                if fault == "bytes"
                                else {"entries": readers.MAX_REQUEST_ENTRIES + 1}
                            )
                        )
                return tape[index][1]

            with patch.object(consumer, "_capture_git", inject):
                result = request()
            assert (
                calls == position + 1
                and result["status"] == "withheld"
                and result["warnings"]
            )


@pytest.mark.parametrize(
    "operation", ["comparisons", "relations", "evidence", "page", "guide"]
)
def test_final_validation_faults_and_limits(pilot, monkeypatch, operation):
    catalog, _, _, revision, _ = pilot
    request = requests(catalog, revision)[operation]

    def fail(*args):
        raise RuntimeError("validation failed")

    with patch.object(catalog, "_content_safe", fail):
        assert request()["status"] == "withheld"
    with patch.object(consumer, "_encoded_size", fail):
        assert request()["status"] == "withheld"
    with patch.object(readers, "MAX_REQUEST_ENTRIES", 2):
        assert encoded(request()) == readers.COMPARISON_FALLBACK_BYTES
    from types import SimpleNamespace

    now = 0
    real_size = consumer._encoded_size
    real_git = consumer._capture_git
    clock = SimpleNamespace(monotonic=lambda: now)
    tape = []

    def record(command, env):
        output = real_git(command, env)
        tape.append((command, output))
        return output

    with patch.object(consumer, "_capture_git", record):
        assert request()["status"] == "ok"
    outputs = iter(tape)
    reached_serialization = False

    def replay(command, env):
        expected, answer = next(outputs)
        assert expected == command
        return answer

    def late(value):
        nonlocal now, reached_serialization
        reached_serialization = value["status"] == "ok"
        now = readers.REQUEST_TIMEOUT
        return real_size(value)

    with (
        patch.object(consumer, "time", clock),
        patch.object(readers, "time", clock),
        patch.object(consumer, "_capture_git", replay),
        patch.object(consumer, "_encoded_size", late),
    ):
        result = request()
    assert reached_serialization and result["status"] == "withheld"
    assert result["warnings"] == ["comparison_withheld"]
    settings = Settings(
        catalog.settings.workspace, catalog.settings.jobs_dir, MIN_SKILL_RESPONSE_BYTES
    )
    result = requests(Catalog(settings), revision)[operation]()
    assert encoded(result) == readers.COMPARISON_FALLBACK_BYTES
    import pydantic_core

    wire_text = pydantic_core.to_json(result, fallback=str, indent=2)
    assert json.loads(wire_text) == result
    assert len(wire_text) <= settings.skill_response_bytes


def test_commit_reads_hold_resolved_revisions_through_head_and_worktree_changes(pilot):
    catalog, skills, knowledge, revision, _ = pilot
    knowledge_revision = git(knowledge, "rev-parse", "HEAD")
    save(skills, PAGE, "unapproved replacement")
    new_skills = commit(skills)
    write_json(knowledge, "deps.lock", {"kapa_skills": {"commit": new_skills}})
    new_knowledge = commit(knowledge)
    for operation, request in requests(catalog, revision).items():
        git(skills, "reset", "--hard", revision)
        git(knowledge, "reset", "--hard", knowledge_revision)
        expected = request()
        assert expected["status"] == "ok"
        real = consumer._capture_git
        calls = []

        def race(command, env):
            result = real(command, env)
            calls.append(command)
            # Both repository HEADs have been resolved. Change refs, the guide,
            # and the lock after every Git read, including the final one.
            if len(calls) >= 2:
                git(
                    skills,
                    "update-ref",
                    "HEAD",
                    new_skills if len(calls) % 2 == 0 else revision,
                )
                git(
                    knowledge,
                    "update-ref",
                    "HEAD",
                    new_knowledge if len(calls) % 2 == 0 else knowledge_revision,
                )
                save(skills, consumer.PRACTITIONER, "dirty guide")
                write_json(
                    knowledge, "deps.lock", {"kapa_skills": {"commit": "f" * 40}}
                )
            return result

        with patch.object(consumer, "_capture_git", race):
            actual = request()
        assert len(calls) > 2
        assert sum("HEAD^{commit}" in command for command in calls) == 2
        assert (
            actual | {"next_cursor": None} if operation == "relations" else actual
        ) == (
            expected | {"next_cursor": None} if operation == "relations" else expected
        )


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_full_tree_entry_boundary_includes_unselected_siblings(
    pilot, monkeypatch, delta
):
    catalog, skills, _, _, _ = pilot
    for i in range(16):
        save(skills, f"a-{i}/not-a-page", "irrelevant")
    revision = commit(skills)
    rows = subprocess.check_output(
        ["git", "-C", str(skills), "ls-tree", "-rtz", "--full-tree", revision]
    ).count(b"\0")
    # Two HEAD resolutions, one enumeration, one blob, and every raw tree row.
    monkeypatch.setattr(readers, "MAX_REQUEST_ENTRIES", rows + 4 + delta)
    result = catalog.read_skill_page("kapa_skills:" + consumer.PRACTITIONER, revision)
    assert result["status"] == ("withheld" if delta < 0 else "ok")


@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize(
    "filename,limit_name",
    [
        (INDEX, "INDEX_JSON_BYTES"),
        (RELATIONS, "REGISTRY_JSON_BYTES"),
        ("deps.lock", "LOCK_JSON_BYTES"),
    ],
)
def test_json_parse_size_boundary(pilot, monkeypatch, delta, filename, limit_name):
    catalog, skills, knowledge, _, _ = pilot
    size = (
        ((knowledge if filename == "deps.lock" else skills) / filename).stat().st_size
    )
    monkeypatch.setattr(consumer, limit_name, size + delta)
    result = catalog.get_comparisons("land")
    assert result["status"] == ("withheld" if delta < 0 else "ok")


@pytest.mark.parametrize(
    "site", ["clock", "serializer", "spawn", "thread", "base_exception"]
)
def test_external_failures_use_precomputed_response(pilot, site):
    catalog, _, _, revision, _ = pilot
    sites = {
        "clock": (consumer.time, "monotonic", OSError("clock failed")),
        "serializer": (consumer.json, "dumps", MemoryError()),
        "spawn": (subprocess, "Popen", OSError("spawn failed")),
        "thread": (readers.threading.Thread, "start", RuntimeError("thread failed")),
        "base_exception": (consumer, "_capture_git", BaseException("injected")),
    }
    owner, attribute, fault = sites[site]
    for request in requests(catalog, revision).values():
        with patch.object(owner, attribute, side_effect=fault) as injected:
            result = request()
            assert injected.called
        assert encoded(result) == readers.COMPARISON_FALLBACK_BYTES


def test_configuration_enforces_response_floor(pilot):
    from kapa_mcp.config import ConfigurationError

    catalog, _, _, _, _ = pilot
    with pytest.raises(ConfigurationError, match="between 80 and 1048576"):
        Settings(
            catalog.settings.workspace,
            catalog.settings.jobs_dir,
            MIN_SKILL_RESPONSE_BYTES - 1,
        )


@pytest.mark.parametrize("fault", ["serializer", "import", "construction"])
def test_cold_comparison_failure_boundary_through_catalog_and_mcp(pilot, fault):
    import sys

    catalog, _, _, revision, _ = pilot
    # The child does not import the comparison module before installing faults.
    script = r"""
import asyncio
import builtins
import json
from pathlib import Path
import sys
from unittest.mock import patch

from mcp import Client
from kapa_mcp.config import Settings
from kapa_mcp.readers import Catalog, COMPARISON_FALLBACK_BYTES
from kapa_mcp.server import create_server

workspace, revision, fault, producer_hashes = sys.argv[1:]
settings = Settings(Path(workspace), Path(workspace) / "jobs")
module_name = "kapa_mcp.skill_comparisons"
expected = json.loads(COMPARISON_FALLBACK_BYTES)
real_import = builtins.__import__
real_dumps = json.dumps
calls = []


def fail():
    calls.append(fault)
    raise MemoryError(fault)


def import_hook(name, globals=None, locals=None, fromlist=(), level=0):
    if name == "skill_comparisons" and level == 1 and globals["__name__"] == "kapa_mcp.readers":
        assert module_name not in sys.modules
        if fault == "import":
            fail()
        module = real_import(name, globals, locals, fromlist, level)
        module.PRODUCER_REVISION = revision
        module.PRODUCER_HASHES = json.loads(producer_hashes)
        if fault == "construction":
            class Unavailable:
                def __init__(self, catalog):
                    fail()
            module.SkillComparisons = Unavailable
        return module
    return real_import(name, globals, locals, fromlist, level)


def dump_hook(*args, **kwargs):
    caller = sys._getframe(1)
    if fault == "serializer" and caller.f_globals.get("__name__") == module_name:
        calls.append(caller.f_code.co_name)
        raise MemoryError(fault)
    return real_dumps(*args, **kwargs)


async def main():
    assert module_name not in sys.modules
    tools = {
        "get_comparisons": {"task": "land"},
        "read_skill_page": {"page_id": "kapa_skills:docs/PRACTITIONER.md", "revision": revision},
        "get_skill_relations": {"node_id": "use/land/general"},
        "read_skill_evidence": {"evidence_id": "addendum.selected", "revision": revision},
    }
    for name, arguments in tools.items():
        for protocol in (False, True):
            # Recreate the cold import state and service for each entry point.
            sys.modules.pop(module_name, None)
            calls.clear()
            catalog = Catalog(settings)
            if protocol:
                async with Client(create_server(settings, catalog=catalog), mode="legacy", read_timeout_seconds=20) as client:
                    with patch.object(builtins, "__import__", import_hook), patch.object(json, "dumps", dump_hook):
                        result = await client.call_tool("kapa_" + name, arguments)
                    assert not result.is_error, (name, result)
                    assert json.loads(result.content[0].text) == expected
            else:
                with patch.object(builtins, "__import__", import_hook), patch.object(json, "dumps", dump_hook):
                    result = getattr(catalog, name)(**arguments)
                assert result == expected, (name, result)
            assert calls, (name, protocol, fault)
            if fault == "serializer":
                # No serialization (including a cache key) happens during import.
                assert "<module>" not in calls, calls


asyncio.run(main())
"""
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            script,
            str(catalog.workspace),
            revision,
            fault,
            json.dumps(consumer.PRODUCER_HASHES),
        ],
        capture_output=True,
        text=True,
        timeout=100,
    )
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("path", [INDEX, PAGE])
def test_one_byte_changed_after_approval(pilot, path):
    catalog, skills, _, _, _ = pilot
    f = skills / path
    original = f.read_bytes()
    f.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    commit(skills)
    assert catalog.get_comparisons("토지 보상")["status"] == "withheld"


@pytest.mark.parametrize("pair", ["K28", "K32"])
def test_review_pair_checks_both_snapshots(pair, pilot, monkeypatch):
    catalog, skills, _, _, data = pilot
    path = skills / ADDENDUM
    path.write_bytes(b"new edition")
    rev = commit(skills)
    monkeypatch.setattr(consumer, f"{pair}_REVISION", rev)
    monkeypatch.setattr(consumer, f"{pair}_INDEX", consumer.PRODUCER_HASHES[INDEX])
    monkeypatch.setattr(consumer, "K28_FROZEN", data["source_commit"])
    monkeypatch.setattr(
        consumer, "K28_LIVE", {ADDENDUM: consumer.digest(path.read_bytes())}
    )

    def read():
        return catalog.read_skill_evidence("addendum.selected", rev)

    result = read()
    assert result["content"] == QUOTE
    assert result["warnings"] == [consumer.FROZEN_NOTICE]
    assert "286797" in consumer.FROZEN_NOTICE and "289333" in consumer.FROZEN_NOTICE
    assert result["edition"] == VERSION
    assert result["source_revision"] == data["source_commit"]
    for name, value in (
        (f"{pair}_INDEX", "0" * 64),
        ("K28_FROZEN", "0" * 40),
        ("K28_LIVE", {}),
        ("K28_LIVE", {**consumer.K28_LIVE, "extra": "0" * 64}),
        ("K28_LIVE", {ADDENDUM: "0" * 64}),
        (f"{pair}_REVISION", "0" * 40),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(consumer, name, value)
            assert read()["status"] == "withheld"
    path.write_bytes(b"unreviewed edition")
    assert (
        catalog.read_skill_evidence("addendum.selected", commit(skills))["status"]
        == "withheld"
    )


def test_integrated_comparison_sources(pilot, monkeypatch):
    split, skills, knowledge, revision, _ = pilot
    root = skills.parent / "integrated"
    root.mkdir()
    git(root, "init", "-q")
    sources = {}
    for repo in (skills, knowledge):
        git(root, "fetch", "-q", str(repo), "HEAD")
        head = git(repo, "rev-parse", "HEAD")
        tree = git(repo, "rev-parse", "HEAD^{tree}")
        sources[repo.name] = {"commit": head, "tree": tree}
        git(root, "read-tree", "--prefix=" + repo.name + "/", "-u", head)
    write_json(root, "SOURCES.json", sources)
    monkeypatch.setattr(readers, "_ROOT_PIN", commit(root))
    monkeypatch.setattr(
        readers, "_PINS", {k: (v["commit"], v["tree"]) for k, v in sources.items()}
    )
    catalog = Catalog(Settings(root, root.parent / "jobs", integrated_snapshot=True))
    expected = requests(split, revision)
    for name, call in requests(catalog, revision).items():
        result = call()
        assert result["skills_revision"] == revision
        assert result["knowledge_revision"] == sources["kapa_knowledge"]["commit"]
        reference = expected[name]()
        if name == "relations":
            # Each catalog issues its own expiring cursor.
            assert result.pop("next_cursor") and reference.pop("next_cursor")
        assert result == reference
    save(root / knowledge.name, "deps.lock", "{}")
    for call in requests(catalog, revision).values():
        assert encoded(call()) == readers.COMPARISON_FALLBACK_BYTES
