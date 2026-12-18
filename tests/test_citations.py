# SPDX-License-Identifier: AGPL-3.0-only
"""Reviewer tables from synthetic, metadata-only evidence."""

import copy
import csv
from html import unescape
import io

import pytest

from kapa_mcp.citations import HEADERS, render_citation_table
from kapa_mcp.readers import MAX_RESPONSE_BYTES


def bundle(*items, gaps=()):
    common = {
        "as_of": "2011-11-01",
        "coverage": {
            "scope": "selected stored sources only",
            "legal_verified": False,
            "complete_legal_research": False,
        },
        "checks": [{"check": "legal_review", "passed": False}],
        "document_ids": [item["id"] for item in items],
        "question_ids": [],
        "missing_items": list(gaps),
    }
    snapshot = dict(
        copy.deepcopy(common),
        selected=list(items),
        dependency={"warnings": ["의존 경고"]},
        repositories=[{"repo": "예시", "warnings": ["저장소 경고"]}],
    )
    return dict(common, schema=1, snapshot=snapshot)


def test_selected_rows_and_limits_in_both_formats():
    current = {
        "id": "kapa_skills:laws/sample/source.md",
        "repo": "kapa_skills",
        "path": "laws/sample/source.md",
        "metadata": {"title": "예시법 제3조"},
        "reference_status": "confirmed",
        "version": "현행",
        "revision": "a" * 40,
        "warnings": ["자료 경고"],
        "content": "현행 조문 본문을 대신 싣지 않는다",
    }
    law = {
        "id": "law/000001@13",
        "kind": "historical-version-metadata",
        "review_verified": False,
        "entries": [{"lsiSeq": "13", "efYd": "20130101"}],
    }
    faq = {
        "id": "faq/molit/lawgo/1",
        "record": {"reference_status": "unreviewed", "progress": "candidate"},
        "publication_hold": True,
        "title": "가상 질의",
    }
    hold = {
        "id": "identity-hold/molit/demo",
        "record": {"identity_status": "unresolved"},
    }
    data = bundle(
        current,
        law,
        faq,
        hold,
        gaps=[
            {"id": faq["id"], "reason": "개별 공백"},
            {"id": None, "reason": "공통 공백"},
            {"id": "별도 자료", "reason": "누락된 근거"},
        ],
    )
    before = copy.deepcopy(data)
    for fmt in ("markdown", "csv"):
        table = render_citation_table(data, fmt)
        for text in (
            "legal_verified=false",
            "법적 조사 미완료",
            "의존 경고",
            "예시 경고: 저장소 경고",
            "공통 공백",
            "별도 자료: 누락된 근거",
            "자료 기재 판본: 현행",
            "당시 조문 원문 미확보",
            "confirmed",
            "저장소 리비전: " + "a" * 40,
            "자료 경고",
            "기준일 이후 시행 판본",
            "목록 판본 13 · 시행일 2013-01-01",
            "공식 유권해석 아님",
            "공개 보류",
            "unreviewed",
            "candidate",
            "개별 공백",
            "동일성 미해결",
            "unresolved",
        ):
            assert text in table
        assert current["content"] not in table
    headers, summary, original, historical, question, unresolved = list(
        csv.reader(io.StringIO(table))
    )
    assert headers == list(HEADERS)
    assert summary[1] == "묶음 전체" and "개별 공백" not in summary[-1]
    assert [row[2] for row in (original, historical, question, unresolved)] == [
        "원문",
        "판본 메타데이터",
        "FAQ",
        "식별 보류 자료",
    ]
    assert all(
        row[0] == "2011-11-01" and row[4] == "미확인"
        for row in (original, historical, question, unresolved)
    )
    assert (
        "당시 조문 원문 미확보" in original[-1]
        and "당시 조문 원문 미확보" in historical[-1]
    )
    assert data == before


def test_large_escaped_titles_keep_every_row_warning_and_gap():
    items, gaps = [], []
    for index in range(7):
        path = f"laws/sample-{index}/source.md"
        identifier = f"kapa_skills:{path}"
        items.append(
            {
                "id": identifier,
                "repo": "kapa_skills",
                "path": path,
                "metadata": {"title": "&" * 31_000},
                "warnings": ["경고" * 180 + str(index)],
            }
        )
        gaps.append({"id": identifier, "reason": "공백" * 180 + str(index)})
    data = bundle(*items, gaps=gaps)
    md = render_citation_table(data, "markdown")
    csv_text = render_citation_table(data, "csv")
    assert (
        max(len(table.encode("utf-8")) for table in (md, csv_text)) < MAX_RESPONSE_BYTES
    )
    rows = list(csv.reader(io.StringIO(csv_text)))
    md_lines = md.splitlines()
    assert (
        len(rows) == 9 and len(md_lines) == 10
    )  # Header, summary, seven documents (+ Markdown separator).
    assert [unescape(line[2:-2]).split(" | ") for line in md_lines[2:]] == rows[1:]
    assert all(
        text in rows[1][-2] + rows[1][-1]
        for text in ("legal_verified=false", "의존 경고", "저장소 경고")
    )
    for row, item, gap in zip(rows[2:], items, gaps, strict=True):
        title, suffix = row[1].rsplit(" (", 1)
        assert suffix == item["id"] + ")"
        assert len(title) == 300 and title.endswith("… (표시 생략, 원문 확인)")
        assert all(
            text in row[-1]
            for text in (*item["warnings"], gap["reason"], "당시 조문 원문 미확보")
        )


def test_empty_bundle_and_absent_date_keep_review_limits():
    data = bundle(gaps=[{"id": None, "reason": "no_sources_selected"}])
    data["as_of"] = data["snapshot"]["as_of"] = None
    for fmt in ("markdown", "csv"):
        table = render_citation_table(data, fmt)
        assert all(
            text in table
            for text in (
                "미지정",
                "선택한 자료 없음",
                "legal_verified=false",
                "저장소 경고",
            )
        )


@pytest.mark.parametrize(
    ("repo", "path", "expected"),
    [
        ("kapa_knowledge", "issues/demo/README.md", "분석"),
        ("kapa_knowledge", "catalogs/materials.json", "기계생성"),
        ("kapa_skills", "laws/demo/SKILL.md", "요약"),
    ],
)
def test_kind_and_untrusted_cell_encoding(repo, path, expected):
    title = '=1+1|[링크](demo)\n"<img>"'
    item = {"id": f"{repo}:{path}", "repo": repo, "path": path, "title": title}
    data = bundle(item)
    md = render_citation_table(data)
    assert (
        len(md.splitlines()) == 4
        and "&#124;" in md
        and "<img>" not in md
        and "[링크]" not in md
    )
    row = list(csv.reader(io.StringIO(render_citation_table(data, "csv"))))[-1]
    assert (
        len(row) == len(HEADERS)
        and row[2] == expected
        and row[1].startswith("'" + title)
    )


@pytest.mark.parametrize(
    "key,value",
    [
        ("as_of", "2021-02-29"),
        ("checks", [{"check": "검토", "passed": 1}]),
        ("checks", [{"check": "legal_review", "passed": True}]),
        ("missing_items", "누락"),
        ("document_ids", ["다른 ID"]),
    ],
)
def test_malformed_snapshot_rejected(key, value):
    data = bundle()
    data[key] = data["snapshot"][key] = value
    with pytest.raises(ValueError):
        render_citation_table(data)


@pytest.mark.parametrize(
    "value", [None, "", "   ", "​", 0, 2020, 2.5, True, [], {}, "  표시  "]
)
@pytest.mark.parametrize(
    "field,column",
    [
        ("title", 1),
        ("metadata.title", 1),
        ("metadata.name", 1),
        ("record.title", 1),
        ("entries.name", 1),
        ("revision", 3),
        ("locked_revision", 3),
        ("version", 3),
        ("warnings", 6),
        *(
            (prefix + key, 5)
            for prefix in ("", "metadata.", "record.")
            for key in ("reference_status", "progress", "identity_status")
        ),
    ],
)
def test_optional_display_metadata_in_both_formats(field, column, value):
    item = {
        "id": "kapa_skills:README.md",
        "repo": "kapa_skills",
        "path": "README.md",
        "warnings": ["자료 경고"],
    }
    if field == "entries.name":
        item.update(
            id="law/000001@13",
            kind="historical-version-metadata",
            entries=[{"lsiSeq": "13", "efYd": "20130101", "name": value}],
        )
    elif "." in field:
        parent, key = field.split(".")
        item[parent] = {key: value}
    elif field == "warnings":
        item[field].append(value)
    else:
        item[field] = value
    data = bundle(item, {"id": "faq/molit/lawgo/3"})
    if type(value) in (int, float, bool):
        expected = f"미검증 표기: {value}"
    elif value == "  표시  ":
        expected = "표시"
    else:
        expected = (
            item["id"]
            if column == 1
            else "판본 표기 불명"
            if field == "version"
            else "표기 없음"
        )
    for fmt in ("csv", "markdown"):
        table = render_citation_table(data, fmt)
        assert all(
            text in table
            for text in (
                "legal_verified=false",
                "자료 경고",
                "의존 경고",
                "공식 유권해석 아님",
            )
        )
        cell = (
            list(csv.reader(io.StringIO(table)))[2][column]
            if fmt == "csv"
            else table.splitlines()[3].split(" | ")[column].strip("| ")
        )
        assert expected in cell and "  표시  " not in cell
        if expected == item["id"]:
            assert cell == expected


def test_false_required_and_top_level_mirrors_must_match():
    data = bundle()
    with pytest.raises(ValueError):
        render_citation_table(data, "html")
    for value in (True, 0, "false", None):
        data["coverage"]["legal_verified"] = data["snapshot"]["coverage"][
            "legal_verified"
        ] = value
        with pytest.raises(ValueError):
            render_citation_table(data)
    data = bundle()
    data["missing_items"].append({"id": None, "reason": "불일치"})
    with pytest.raises(ValueError):
        render_citation_table(data)
