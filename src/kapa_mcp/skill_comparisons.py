# SPDX-License-Identifier: AGPL-3.0-only
"""Verified local skills pilot; never use a request identifier as a file path."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from copy import deepcopy
from datetime import date
from functools import lru_cache

from .readers import ENTRY_DOCUMENTS, _capture_git, _json, _no_links, _parts, _read_bytes, _request_budget

INDEX = "docs/comparison-index.json"
RELATIONS = "docs/relations.json"
PAGE = "docs/comparisons/land.md"
WORKFLOW = "appraisal-practice-standards/workflows/workflow-appraisal/SKILL.md"
COMPENSATION = "laws/workflow-compensation-chain/SKILL.md"
BLOB_URL = "https://github.com/kapanet-dev/kapa_skills/blob"
REPO = "kapa_skills"
PURPOSES = {
    "general": ("일반", "시가", "매도", "general", "market value"),
    "public-acquisition": ("취득", "수용", "public acquisition", "expropriation"),
    "public-use": ("사용", "지하", "지상", "public use"),
    "collateral": ("담보", "대출", "collateral", "mortgage"),
    "execution-auction": ("경매", "auction"),
    "tax": ("과세", "세무", "tax"),
}
INDEX_TYPES = {"same_asset_other_purpose", "prerequisite", "governed_by", "alternative_method", "reference"}
REGISTRY_TYPES = {"applies_by_analogy", "cited_by", "cites", "coverage_tier", "delegates_to", "overrides",
                  "owned_by", "read_with", "renumbered_to", "routes_to", "same_rule"}
ADDENDA = {f"sources/laws/land-compensation-act/{file}.addenda.txt": version for file, version in (
    ("act", "law/009295@289333"), ("decree", "law/009451@291739"), ("rule", "law/009471@261727"))}
CIRCLES = "①②③④⑤⑥⑦⑧⑨⑩"
PAGE_SIZE = 20
CURSOR_TTL = 600
_DATA_ERRORS = (ValueError, OSError, UnicodeError, KeyError, TypeError, AttributeError, RecursionError)


class Withheld(ValueError):
    """Safe, static diagnostic; never echo repository content in errors."""


def require(ok, reason="schema_or_consistency"):
    if not ok:
        raise Withheld(reason)


def obj(value, required, optional=""):
    keys = set(required.split())
    require(type(value) is dict and keys <= value.keys() <= keys | set(optional.split()))
    return value


def seq(value, cap, minimum=0):
    require(type(value) is list and minimum <= len(value) <= cap)
    return value


def text(value, cap=4096):
    require(type(value) is str and 0 < len(value) <= cap and value.strip() and "\x00" not in value)
    return value


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def uint(value, limit=10**9):
    require(type(value) is int and 1 <= value <= limit)
    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def anchor(namespace, value):
    return namespace + "-" + re.sub(r"[^a-z0-9-]", "-", value.lower())


def edge_key(edge):
    return edge["type"], edge["from"], edge["to"]


def word_present(query, word):
    if word.isascii():
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", query))
    return word in query


class Snapshot:
    """One clean HEAD bracket; expose only bytes independently matched to tracked objects."""

    def __init__(self, root):
        _no_links(root / ".git")
        require((root / ".git").is_dir(), "git_unavailable")
        self.root = root
        self.env = {k: v for k, v in os.environ.items() if k.upper() in
                    {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATHEXT"}}
        self.env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.command = ["git", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
                        "-c", "protocol.allow=never", "-c", f"safe.directory={root.as_posix()}",
                        "--no-replace-objects", "--literal-pathspecs", "-C", str(root)]
        self.fmt = self.git("rev-parse", "--show-object-format").decode("ascii").strip()
        require(self.fmt in {"sha1", "sha256"}, "git_unavailable")
        self.oid_pattern = r"[a-f0-9]{%d}" % (hashlib.new(self.fmt).digest_size * 2)
        self.revision = self.state()
        self.files = {}

    def git(self, *args):
        return _capture_git(self.command + list(args), self.env)

    def head(self):
        raw = self.git("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
        require(matches(self.oid_pattern, raw), "git_unavailable")
        return raw

    def state(self):
        _no_links(self.root / ".git")
        before = self.head()
        require(not self.git("status", "--porcelain=v1", "--untracked-files=normal", "--ignore-submodules=none"),
                "dirty_checkout")
        require(self.head() == before, "revision_changed")
        return before

    def manifest(self, revision, paths):
        require(matches(self.oid_pattern, revision), "revision_unavailable")
        result = {}
        for row in self.git("ls-tree", "-rz", "--full-tree", revision, "--", *sorted(paths)).split(b"\0"):
            if not row:
                continue
            header, sep, name = row.partition(b"\t")
            mode, kind, oid = header.decode("ascii").split(" ")
            path = name.decode("utf-8")
            require(sep and path in paths and path not in result and mode in {"100644", "100755"}
                    and kind == "blob" and matches(self.oid_pattern, oid), "unsafe_tracked_path")
            result[path] = oid
        require(result.keys() == paths, "missing_tracked_content")
        return result

    def read(self, path, oid):
        raw = _read_bytes(self.root, path)
        actual = hashlib.new(self.fmt, f"blob {len(raw)}\0".encode() + raw).hexdigest()
        require(actual == oid, "head_content_mismatch")
        value = raw.decode("utf-8")
        self.files[path] = (oid, digest(raw))
        return value, self.files[path][1]

    def finish(self):
        # Check even paths with assume-unchanged/skip-worktree bits; status is not proof.
        expected = self.files.copy()
        for path, (oid, _) in expected.items():
            self.read(path, oid)
        require(self.files == expected and self.state() == self.revision, "revision_changed")


def evidence_path(path, kind):
    _parts(path)
    if kind == "navigation":
        require(path in {WORKFLOW, COMPENSATION}, "unregistered_source_path")
    else:
        require(path in ADDENDA or matches(r"(?:laws|appraisal-practice-standards)/(?:[a-z0-9-]+/){2,5}source\.md", path),
                "unregistered_source_path")


def evidence_schema(record, pin):
    obj(record, "id kind locator_label path sentences snapshot_commit source_sha256", "locator quote")
    require(matches(r"[a-z0-9][a-z0-9.-]{0,127}", record["id"]))
    kind = text(record["kind"])
    require(kind in {"source", "navigation"} and record["snapshot_commit"] == pin
            and matches(r"[a-f0-9]{64}", record["source_sha256"]))
    text(record["locator_label"], 400)
    path = text(record["path"], 300)
    evidence_path(path, kind)
    require(("locator" in record) == ("quote" in record))
    if "locator" in record:
        text(record["quote"])
    for sentence in seq(record["sentences"], 32, 1):
        obj(sentence, "kind line quote", "heading instrument locator promulgation version")
        uint(sentence["line"], 100000)
        text(sentence["quote"])
        if path in ADDENDA:
            require(sentence["kind"] == "addendum" and sentence.get("version") == ADDENDA[path]
                    and "heading" not in sentence and "instrument" not in sentence)
            promulgation(text(sentence.get("promulgation"), 160))
        else:
            require("promulgation" not in sentence and matches(r"#{2,6} .+", text(sentence.get("heading"), 400)))
            if re.match(r"laws/", path) and kind == "source" or "instrument" in sentence:
                require(sentence["kind"] == "law" and matches(r"law/\d{6}@\d+", sentence.get("version"))
                        and matches(r"## .+", text(sentence.get("instrument"), 400)))
            elif kind == "source":
                require(sentence["kind"] == "standard" and matches(r"apps@\d+", sentence.get("version")))
            else:
                require(sentence["kind"] == "heading" and "version" not in sentence)


def promulgation(marker):
    match = re.fullmatch(r"부 칙 <([가-힣]+) 제(\d+)호, (\d{4})\. (\d{1,2})\. (\d{1,2})\.>", marker)
    require(match, "invalid_addendum_locator")
    instrument, number, year, month, day = match.groups()
    return instrument, int(number), date(int(year), int(month), int(day)).isoformat()


def norm(value):
    return " ".join(value.split())


def heading_span(lines, heading, start=0, end=None):
    end = len(lines) if end is None else end
    hits = [i for i in range(start, end) if lines[i] == heading]
    require(len(hits) == 1, "invalid_evidence_heading")
    start = hits[0] + 1
    level = heading.index(" ")
    tail = re.compile(rf"^#{{1,{level}}} ")
    return start, next((i for i in range(start, end) if tail.match(lines[i])), end)


def addendum_articles(unit):
    heads = []
    for hit in re.finditer(r"(?:^|\s)제(\d+)조\s*\([^)]*\)\s*", unit):
        if int(hit[1]) == len(heads) + 1:
            heads.append(hit)
    return {i + 1: unit[head.end():heads[i + 1].start() if i + 1 < len(heads) else len(unit)]
            for i, head in enumerate(heads)}


def paragraph_unit(unit, number, *, packed=False):
    token = CIRCLES[uint(number, len(CIRCLES)) - 1]
    pattern = rf"{token}\s*" if packed else rf"(?m)^\s*{token}\s*"
    hits = list(re.finditer(pattern, unit))
    require(len(hits) == 1, "invalid_evidence_paragraph")
    tail = unit[hits[0].end():]
    next_token = rf"[{CIRCLES}]" if packed else rf"(?m)^\s*[{CIRCLES}]"
    return re.sub(r"^\([^)]*\)\s*", "", re.split(next_token, tail, 1)[0]) if packed else re.split(next_token, tail, 1)[0]


def select_unit(unit, locator, *, packed=False):
    if "paragraph" in locator:
        unit = paragraph_unit(unit, locator["paragraph"], packed=packed)
    if "item" in locator:
        item = str(uint(locator["item"], 999))
        if "item_branch" in locator:
            item += f'의{uint(locator["item_branch"], 999)}'
        hits = list(re.finditer(rf"(?m)^\s*{item}\. [^\n]+", unit))
        require(len(hits) == 1, "invalid_evidence_item")
        # Keep the exact source line, including the item number if indexed.
        unit = unit[hits[0].start():hits[0].end()]
    unit = norm(unit)
    part = locator.get("sentence_part")
    if part:
        marker = {"body": "다만, ", "proviso": "다만, ", "latter_sentence": "이 경우 "}.get(part)
        require(marker is not None and unit.count(" " + marker) == 1, "invalid_evidence_sentence")
        before, after = unit.split(" " + marker, 1)
        unit = before if part == "body" else marker + after
    return unit


def evidence_ranges(record, source):
    lines = source.splitlines()
    spans = {}
    out = []
    top_quote_found = False
    for sentence in record["sentences"]:
        _request_budget()
        line = sentence["line"] - 1
        require(line < len(lines) and not re.match(r"^#{1,6} ", lines[line]), "invalid_evidence_line")
        quote = norm(sentence["quote"])
        raw_line = norm(lines[line])
        require(quote in raw_line, "evidence_quote_mismatch")
        version = sentence.get("version")
        kind = sentence["kind"]
        top = record.get("locator") if quote == norm(record.get("quote", "")) else None
        if top is not None:
            top_quote_found = True
        locator = sentence.get("locator", top)
        if locator is not None:
            obj(locator, "kind", "version heading article paragraph item item_branch section sentence_part instrument number promulgated")
            require(locator["kind"] == kind and locator.get("version") == version)
        promulgation_id = None
        source_url = None
        if kind == "addendum":
            marker = sentence["promulgation"]
            instrument, number, day = promulgation(marker)
            require(raw_line.count(marker) == 1, "invalid_addendum_locator")
            promulgation_id = {"instrument": instrument, "number": number, "date": day}
            unit = raw_line.split(marker, 1)[1].split("부 칙 <", 1)[0].split("'); return false;", 1)[0]
            if locator is not None:
                require((locator.get("instrument"), locator.get("number"), locator.get("promulgated"))
                        == (instrument, number, day) and type(locator["number"]) is int, "invalid_addendum_locator")
                if "article" in locator:
                    unit = addendum_articles(unit).get(uint(locator["article"]), "")
                unit = select_unit(unit, locator, packed=True)
            else:
                label = record["locator_label"]
                require(f"{instrument} 제{number}호" in label and "부칙" in label, "invalid_addendum_locator")
                match = re.search(r"제(\d+(?:·\d+)*)조", label.split("부칙", 1)[1])
                require(match, "invalid_addendum_article")
                articles = {int(n) for n in match[1].split("·")}
                require(sum(quote in part for number, part in addendum_articles(unit).items() if number in articles) == 1,
                        "invalid_addendum_article")
            require(quote in unit, "evidence_locator_mismatch")
            # Official database edition that supplied this archived addendum, not its applicability date.
            source_url = f'https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq={version.split("@")[1]}'
        else:
            key = sentence["heading"], sentence.get("instrument")
            if key not in spans:
                scope = heading_span(lines, key[1]) if key[1] else (0, len(lines))
                spans[key] = heading_span(lines, key[0], *scope), scope
            (start, end), (scope_start, scope_end) = spans[key]
            require(start <= line < end, "invalid_evidence_heading")
            if version:
                field = "lsiSeq" if kind == "law" else "admRulSeq"
                edition = version.split("@")[1]
                # Restrict to the version declaration above the indexed provision.
                metadata = "\n".join(lines[scope_start:start - 1 if kind == "law" else min(scope_end, 8)])
                if kind == "law":
                    metadata = re.split(r"(?m)^### ", metadata, 1)[0]
                urls = re.findall(rf"https://www\.law\.go\.kr/LSW/[A-Za-z]+\.do\?{field}={edition}(?:&[a-zA-Z]+=[0-9]+)*\b", metadata)
                require(len(set(urls)) == 1, "evidence_edition_mismatch")
                source_url = urls[0]
                if locator is not None:
                    heading = (f'제{uint(locator["article"])}조(' if kind == "law"
                               else f'[{text(locator["section"], 40)}]')
                    require(re.sub(r"^#+ ", "", key[0]).startswith(heading), "evidence_locator_mismatch")
                    # The indexed sentence is always on the exact registered line as well.
                    require(quote in select_unit("\n".join(lines[start:end]), locator), "evidence_locator_mismatch")
        # Verify the normalized range against the blob, then return only that range.
        out.append({"content": quote, "line": line + 1, "edition": version, "source_url": source_url,
                    "promulgation_id": promulgation_id})
    if "locator" in record:
        if record["kind"] == "navigation":
            locator = obj(record["locator"], "kind heading")
            require(locator["kind"] == "heading" and locator["heading"] == record["quote"])
            heading_span(lines, "## " + text(locator["heading"]))
        else:
            require(top_quote_found, "evidence_locator_mismatch")
    return out


def unique(rows, field):
    out = {}
    for row in rows:
        key = text(row[field], 400)
        require(key not in out)
        out[key] = row
    return out


def refs(value, known, minimum=0):
    values = [text(key, 400) for key in seq(value, 192, minimum)]
    require(len(set(values)) == len(values) and set(values) <= known)
    return values


def verify_edge(edge, types):
    kind, src, dst = (text(edge[k], 400) for k in ("type", "from", "to"))
    require(kind in types and src != dst)
    return kind, src, dst


@lru_cache(maxsize=2)
def parse_index(revision, checksum, raw):
    """Cache only parsed fixed blobs; callers must still reverify all file identities."""
    del revision, checksum
    index = obj(_json(raw), "assets fixture_sha256 law_index_sha256 license page_sha256 relations_sha256 schema_version source_commit")
    require(type(index["schema_version"]) is int and index["schema_version"] == 1 and index["license"] == "AGPL-3.0-only")
    for key in ("fixture_sha256", "law_index_sha256", "page_sha256", "relations_sha256"):
        require(matches(r"[a-f0-9]{64}", index[key]))
    asset, = seq(index["assets"], 1, 1)
    obj(asset, "aliases asset_id checks claims edges entrypoints evidence external_checks fixture page relation_refs review uses")
    require(asset["asset_id"] == "land" and asset["page"] == PAGE and asset["entrypoints"] == [WORKFLOW, "docs/PRACTITIONER.md"]
            and asset["fixture"] == "comparisons/fixtures/pilot-land-fixtures.json")
    review = obj(asset["review"], "baseline legal_verified")
    require(review["legal_verified"] is False)
    text(review["baseline"], 80)
    for alias in seq(asset["aliases"], 16, 1):
        text(alias, 80)
    evidence = unique((obj(e, "id kind locator_label path sentences snapshot_commit source_sha256", "locator quote")
                       for e in seq(asset["evidence"], 200, 1)), "id")
    for e in evidence.values():
        evidence_schema(e, index["source_commit"])
    claims = unique((obj(c, "claim_id conditions effect evidence_refs kind status text", "requirement_refs transaction_age")
                     for c in seq(asset["claims"], 200, 1)), "claim_id")
    for cid, c in claims.items():
        require(matches(r"land\.[a-z0-9.-]+", cid))
        text(c["text"])
        require(type(c["conditions"]) is dict)
        text(c["conditions"].get("summary"))
        bound = refs(c["evidence_refs"], evidence.keys())
        require((c["kind"] == "law" and c["status"] == "source_checked" and c["effect"] in ("must", "may", "must-not")
                 and any(evidence[key]["kind"] == "source" for key in bound))
                or (c["kind"], c["status"], c["effect"]) in (("pilot_policy", "candidate", None), ("out_of_scope", "hold", None)))
    uses = unique((obj(u, "claim_refs context_refs coverage id intake label method_uses object_scope purpose skill_ids")
                   for u in seq(asset["uses"], len(PURPOSES), len(PURPOSES))), "purpose")
    require(uses.keys() == PURPOSES.keys())
    methods = {}
    for purpose, u in uses.items():
        require(u["id"] == f"use/land/{purpose}" and u["coverage"] == ("gateway_only" if purpose == "tax" else "direct"))
        for key in ("intake", "label", "object_scope"):
            text(u[key])
        for skill in seq(u["skill_ids"], 20, 1):
            require(matches(r"skill/[a-z0-9-]+", skill))
        claimed = set(refs(u["claim_refs"], claims.keys(), 1))
        refs(u["context_refs"], claimed)
        for m in seq(u["method_uses"], 0 if purpose == "tax" else 20):
            obj(m, "claim_refs id label role", "applies_when")
            require(matches(rf"method_use/land/{purpose}/[a-z0-9-]+", m["id"]) and m["id"] not in methods
                    and m["role"] in ("primary", "conditional", "cross_check", "adjustment_input"))
            text(m["label"])
            refs(m["claim_refs"], claimed, 1)
            methods[m["id"]] = m
    checks = unique((obj(c, "allowed_values claim_refs fact_key id question unknown_action")
                     for c in seq(asset["checks"], 32, 1)), "id")
    for cid, c in checks.items():
        require(matches(r"check/land/[a-z0-9-]+", cid) and c["unknown_action"] == "hold")
        require(all(type(v) in (str, bool, int) for v in seq(c["allowed_values"], 20, 1)))
        text(c["fact_key"], 80)
        text(c["question"])
        refs(c["claim_refs"], claims.keys(), 1)
    external = obj(asset["external_checks"], "", " ".join(PURPOSES))
    for items in external.values():
        for item in seq(items, 20, 1):
            obj(item, "label", "url")
            text(item["label"])
            if "url" in item:
                require(text(item["url"]).startswith("https://www.law.go.kr/"))
    use_nodes = {u["id"] for u in uses.values()}
    edges = {}
    for edge in seq(asset["edges"], 256, 1):
        obj(edge, "claim_refs from status to type", "role")
        key = kind, src, dst = verify_edge(edge, INDEX_TYPES)
        require(key not in edges and edge["status"] in ("source_checked", "candidate"))
        refs(edge["claim_refs"], claims.keys(), int(kind != "same_asset_other_purpose"))
        if kind == "same_asset_other_purpose":
            require(src in use_nodes and dst in use_nodes and not edge["claim_refs"])
        elif kind == "prerequisite":
            require(src in use_nodes | methods.keys() | checks.keys() and dst in checks)
        elif kind == "alternative_method":
            require(src in methods and dst in methods and src.rsplit("/", 1)[0] == dst.rsplit("/", 1)[0])
        else:
            require(src in use_nodes | methods.keys() and matches(r"(?:law/\d{6}@\d+|apps@\d+)#[a-z0-9.-]+", dst))
            if kind == "governed_by":
                require(edge.get("role") in ("primary", "cross_check", "exception"))
        edges[key] = edge
    for src in use_nodes:
        for dst in use_nodes - {src}:
            fwd = edges.get(("same_asset_other_purpose", src, dst))
            rev = edges.get(("same_asset_other_purpose", dst, src))
            require(fwd is not None and rev == fwd | {"from": dst, "to": src})
    relation_refs = set()
    for edge in seq(asset["relation_refs"], 128, 1):
        obj(edge, "from to type")
        key = verify_edge(edge, REGISTRY_TYPES)
        require(key not in relation_refs)
        relation_refs.add(key)
    return index, asset, uses, evidence, claims, edges, relation_refs


@lru_cache(maxsize=2)
def parse_registry(revision, checksum, raw):
    del revision, checksum
    registry = {}
    for edge in seq(_json(raw), 15000, 1):
        obj(edge, "evidence from status to type",
            "actor decision modality note object route_basis source_version target_evidence when")
        key = verify_edge(edge, REGISTRY_TYPES)
        require(key not in registry and edge["status"] in ("candidate", "confirmed", "derived"))
        for name, value in edge.items():
            if name in {"evidence", "route_basis", "target_evidence"}:
                obj(value, "clause_id path quote")
                for field in value.values():
                    text(field, 12000)
                require(matches(r"[a-zA-Z0-9_./-]+", value["path"])
                        and not any(p in ("", ".", "..") for p in value["path"].split("/")))
            else:
                text(value)
        registry[key] = edge
    return registry


def verify_page(page, index, uses, evidence, claims):
    pin = index["source_commit"]
    require(f"`{pin}`" in page and "legal_verified=false" in page, "page_index_mismatch")
    for workflow in (WORKFLOW, COMPENSATION):
        require(f"](../../{workflow})" in page, "page_index_mismatch")
    anchors = re.findall(r'<a id="([a-z0-9-]+)"></a>', page)
    expected = {"claims"} | {f"purpose-{p}" for p in uses} | {anchor("claim", c) for c in claims} | {
        anchor("evidence", e) for e in evidence}
    by_anchor = dict(zip(anchors, re.split(r'<a id="[a-z0-9-]+"></a>', page)[1:]))
    require(len(anchors) == len(expected) and set(anchors) == expected, "page_index_mismatch")
    for purpose, use in uses.items():
        section = by_anchor[f"purpose-{purpose}"]
        require(f'### {use["label"]}\n' in section and all(f'(#{anchor("claim", cid)})' in section for cid in use["claim_refs"]),
                "page_index_mismatch")
    def cell(value):
        return value.replace("|", "&#124;").replace("\n", " ")

    for cid, c in claims.items():
        section = by_anchor[anchor("claim", cid)].splitlines()[0]
        links = "; ".join(f'[{eid}](#{anchor("evidence", eid)})' for eid in c["evidence_refs"])
        require(section == (f'`{cid}` | {c["kind"]} / {c["effect"] or "—"} | '
                            f'{cell(c["conditions"]["summary"])} → {cell(c["text"])} | {links} | {c["status"]} |'),
                "page_index_mismatch")
    for eid, e in evidence.items():
        section = by_anchor[anchor("evidence", eid)]
        require(f'### `{eid}` — {e["locator_label"]}\n\n`{e["kind"]}`\n' in section, "page_index_mismatch")
        for s in e["sentences"]:
            label = s.get("version", "탐색")
            if "promulgation" in s:
                label += " · " + s["promulgation"]
            link = f'- [{label} · 원문 {s["line"]}행]({BLOB_URL}/{pin}/{e["path"]}#L{s["line"]}): «{s["quote"]}»'
            require(link in section.splitlines(), "page_index_mismatch")


class SkillComparisons:
    def __init__(self, catalog):
        self.catalog = catalog
        self.cursor_key = secrets.token_bytes(32)

    @staticmethod
    def is_page_id(path):
        return path == PAGE

    def load(self, expected_revision=None):
        root = self.catalog._root(REPO)
        # Missing indexes are ordinary on pre-pilot installations.
        try:
            _no_links(root / INDEX)
        except ValueError:
            require(not (root / INDEX).exists(), "unsafe_index_path")
            raise Withheld("index_missing") from None
        snapshot = Snapshot(root)
        revision = snapshot.revision
        require(expected_revision is None or revision == expected_revision, "revision_changed")
        fixed_paths = {INDEX, RELATIONS}
        fixed = snapshot.manifest(revision, fixed_paths)
        raw, index_hash = snapshot.read(INDEX, fixed[INDEX])
        index, asset, uses, evidence, claims, edges, relation_refs = parse_index(revision, index_hash, raw)
        pin = index["source_commit"]
        require(matches(snapshot.oid_pattern, pin), "revision_unavailable")
        # Producer provenance is historical; require it to be in this checkout's history.
        snapshot.git("merge-base", "--is-ancestor", pin, revision)
        raw, registry_hash = snapshot.read(RELATIONS, fixed[RELATIONS])
        require(registry_hash == index["relations_sha256"], "relations_hash_mismatch")
        registry = parse_registry(revision, registry_hash, raw)
        require(all(key in registry and registry[key]["status"] == "confirmed" for key in relation_refs), "registry_index_mismatch")
        nodes = {node for _, source, target in registry for node in (source, target)}
        require(all(target in nodes for kind, _, target in edges if kind in {"governed_by", "reference"})
                and all(skill in nodes for use in uses.values() for skill in use["skill_ids"]), "registry_index_mismatch")
        evidence_paths = {e["path"] for e in evidence.values()}
        live = snapshot.manifest(revision, evidence_paths | {asset["page"]})
        baseline = snapshot.manifest(pin, evidence_paths)
        page, page_hash = snapshot.read(asset["page"], live[asset["page"]])
        require(page_hash == index["page_sha256"], "page_hash_mismatch")
        verify_page(page, index, uses, evidence, claims)
        # Pin and clean HEAD can differ, but every exposed source blob must be identical.
        sources = {path: snapshot.read(path, live[path]) for path in sorted(evidence_paths)}
        ranges = {}
        for eid, e in evidence.items():
            source, sha = sources[e["path"]]
            # Navigation workflow can gain a comparison backlink after the source baseline.
            if e["kind"] != "source" and live[e["path"]] != baseline[e["path"]]:
                require(snapshot.git("cat-file", "-t", baseline[e["path"]]).strip() == b"blob", "unsafe_tracked_path")
                raw = snapshot.git("cat-file", "blob", baseline[e["path"]])
                source, sha = raw.decode("utf-8"), digest(raw)
            else:
                require(live[e["path"]] == baseline[e["path"]], "source_revision_mismatch")
            require(sha == e["source_sha256"], "source_hash_mismatch")
            ranges[eid] = evidence_ranges(e, source)
        snapshot.finish()
        return revision, pin, asset, uses, evidence, ranges, edges, registry, page, page_hash

    @staticmethod
    def fallback(error):
        code = str(error) if isinstance(error, Withheld) else "comparison_content_unavailable"
        return {"status": "withheld", "warnings": [f"skill_comparisons_withheld: {code}"],
                "entry_documents": list(ENTRY_DOCUMENTS), "legal_verified": False}

    def route(self, task, dependency):
        query = task.casefold()
        matched = [p for p, words in PURPOSES.items() if any(word_present(query, word) for word in words)]
        if not any(word_present(query, word) for word in ("토지", "land", "보상", "compensation", "용지")):
            return [], []
        try:
            require(dependency.get("checkout_revision") is not None and dependency.get("checkout_dirty") is False,
                    "skills_snapshot_unavailable")
            revision, pin, asset, uses, *_ = self.load(dependency["checkout_revision"])
        except _DATA_ERRORS as error:
            return [], self.fallback(error)["warnings"]
        if not any(word_present(query, word.casefold()) for word in (*asset["aliases"], "용지")):
            return [], []
        if not matched and any(word_present(query, word) for word in ("보상", "compensation")):
            matched = ["public-acquisition", "public-use"]
        candidates = [uses[p] for p in matched or uses]
        warnings = ["comparison_candidates_only: do not infer the purpose, methods, law, or applicability from keywords"]
        if len(matched) > 1:
            warnings.append("multiple_purpose_candidates: confirm purpose with the client; separate distinct assignments")
        # Existing search may have observed a verified lock earlier in this request. Check
        # the actual tracked lock again before allowing any cross-repository combination.
        joined = bool(dependency["resolved"] and self.lock_still_matches(revision))
        if not joined:
            warnings.append("knowledge_join_withheld: the knowledge lock does not verify this skills revision")
        page_id = f"{REPO}:{asset['page']}"
        return [{"page_id": page_id, "asset_candidates": [asset["asset_id"]],
                 "purpose_candidates": [{"id": u["id"], "purpose": u["purpose"], "label": u["label"],
                                         "coverage": u["coverage"], "intake": u["intake"]} for u in candidates],
                 "clarifying_questions": ["상담·자문인가, 감정평가서 의뢰인가?", "물건·기준가치·조건·기준시점은 무엇인가?"]
                 + [c["question"] for c in asset["checks"] if c["id"].endswith("/purpose")
                    or ("/project-" in c["id"] and any(u["purpose"].startswith("public-") for u in candidates))
                    or (c["id"].endswith("/collateral-rights") and any(u["purpose"] == "collateral" for u in candidates))],
                 "coverage": {u["purpose"]: u["coverage"] for u in candidates}, "revision": revision,
                 "source_revision": pin, "locked_revision": dependency["locked_revision"],
                 "knowledge_join_allowed": joined, "warnings": warnings,
                 "workflow_id": f"{REPO}:{WORKFLOW}", "compensation_workflow_id": f"{REPO}:{COMPENSATION}",
                 "review": dict(asset["review"]), "legal_verified": False}], warnings

    def lock_still_matches(self, skills_revision):
        try:
            snapshot = Snapshot(self.catalog._root("kapa_knowledge"))
            path = "deps.lock"
            oid = snapshot.manifest(snapshot.revision, {path})[path]
            raw, _ = snapshot.read(path, oid)
            snapshot.finish()
            return _json(raw)[REPO]["commit"] == skills_revision
        except _DATA_ERRORS:
            return False

    def read_page(self, path, offset, max_chars):
        try:
            revision, pin, asset, _, _, _, _, _, page, sha = self.load()
            require(path == asset["page"], "unregistered_page")
        except _DATA_ERRORS as error:
            return self.fallback(error) | {"content": "", "next_offset": None, "next_cursor": None}
        end = min(offset + max_chars, len(page))
        nxt = end if end < len(page) else None
        return {"id": f"{REPO}:{path}", "repo": REPO, "path": path, "revision": revision,
                "source_revision": pin, "dirty": False, "head_verified": True, "sha256": sha,
                "content_kind": "summary", "coverage": "land pilot only", "metadata": {"review": dict(asset["review"])},
                "source_url": None, "version": None, "progress": None, "reference_status": None,
                "warnings": [], "content": page[offset:end], "offset": offset, "total_chars": len(page),
                "next_offset": nxt, "next_cursor": nxt, "truncated": nxt is not None, "legal_verified": False}

    def token(self, revision, node, types, offset, expiry):
        parts = json.dumps([revision, node, types, offset, expiry], ensure_ascii=True, separators=(",", ":")).encode()
        return f"{offset}.{expiry}.{hmac.new(self.cursor_key, parts, 'sha256').hexdigest()}"

    def relations(self, node, types, cursor):
        if not isinstance(node, str) or not re.fullmatch(r"[a-z0-9][\w/.@#-]{0,399}", node):
            raise ValueError("Invalid skill relation node ID")
        allowed = INDEX_TYPES | REGISTRY_TYPES
        if types is not None and (not isinstance(types, list) or not 1 <= len(types) <= 32
                                  or any(not isinstance(t, str) or len(t) > 40 or t.strip().lower() not in allowed for t in types)):
            raise ValueError("Invalid skill relation type filter")
        normalized = sorted({t.strip().lower() for t in types}) if types else sorted(allowed)
        try:
            revision, _, _, _, _, _, edges, registry, _, _ = self.load()
            offset = 0
            now = int(time.monotonic())
            if cursor is not None:
                require(matches(r"[1-9][0-9]{0,5}\.[0-9]{1,12}\.[a-f0-9]{64}", cursor), "invalid_cursor")
                offset, expiry = map(int, cursor.split(".")[:2])
                require(now < expiry <= now + CURSOR_TTL and offset % PAGE_SIZE == 0
                        and hmac.compare_digest(cursor, self.token(revision, node, normalized, offset, expiry)), "invalid_cursor")
            items = [edge for (kind, source, target), edge in sorted((edges | registry).items())
                     if kind in normalized and node in (source, target)]
            require(offset == 0 or offset < len(items), "invalid_cursor")
        except _DATA_ERRORS as error:
            return self.fallback(error) | {"items": [], "next_cursor": None}
        end = offset + PAGE_SIZE
        return {"node_id": node, "types": normalized, "revision": revision, "items": deepcopy(items[offset:end]), "total": len(items),
                "next_cursor": self.token(revision, node, normalized, end, now + CURSOR_TTL) if end < len(items) else None,
                "warnings": [], "status": "ok", "legal_verified": False}

    def evidence(self, eid, revision):
        try:
            require(matches(r"[a-z0-9][a-z0-9.-]{0,127}", eid), "unregistered_evidence")
            require(matches(r"[a-f0-9]{40}|[a-f0-9]{64}", revision), "revision_unavailable")
            _, pin, _, _, evidence, ranges, *_ = self.load(revision)
            require(eid in evidence and evidence[eid]["kind"] == "source", "unregistered_source_evidence")
            e = evidence[eid]
            selected = ranges[eid]
            require(all(r["source_url"] for r in selected), "evidence_edition_mismatch")
        except _DATA_ERRORS as error:
            return self.fallback(error)
        return {"evidence_id": eid, "revision": revision, "source_revision": pin,
                "path": e["path"], "locator": e["locator_label"], "sha256": e["source_sha256"],
                "content_kind": "source", "content": "\n".join(r["content"] for r in selected), "ranges": selected,
                "edition": selected[0]["edition"], "source_url": selected[0]["source_url"],
                "promulgation_id": selected[0]["promulgation_id"], "warnings": [], "status": "ok", "legal_verified": False}
