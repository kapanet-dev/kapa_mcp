# SPDX-License-Identifier: AGPL-3.0-only
"""Offline reviewer table for schema-1 evidence. Never reads or quotes source bodies."""

import csv
from datetime import date
from html import escape
import io
import re
from typing import Literal

from .readers import LAW_VERSION_ID, MAX_RESPONSE_BYTES, REPOS, content_kind

TableFormat = Literal["markdown", "csv"]
HEADERS = (
    "사건 기준일",
    "원문명·조항 (자료 ID)",
    "자료 구분",
    "판본·시행일",
    "부칙·경과조치 확인",
    "검토 상태",
    "확인하지 못한 점",
)
NO_ARTICLE = "당시 조문 원문 미확보"
MAX_LABEL_CHARS = 300
OMISSION_MARKER = "… (표시 생략, 원문 확인)"
KINDS = {"source": "원문", "summary": "요약", "analysis": "분석", "machine": "기계생성"}
GAPS = {
    "historical_article_text_and_applicability_unavailable": NO_ARTICLE
    + " · 적용 여부 미확인",
    "unpublished_source_identity_or_full_source_unavailable": "자료 식별 또는 전체 원문 미확인",
    "applicable_date_and_version_not_verified": "적용일·판본 미확인",
    "legal_review_not_verified": "법적 검토 미확인",
    "official_answer_unavailable": "공식 정답 미확보",
    "dependency_lock_unavailable": "의존 자료의 고정 판본 미확보",
    "no_sources_selected": "선택한 자료 없음",
    "immutable_source_or_dependency_provenance_unresolved": "자료 또는 의존 자료의 고정 출처 미확인",
}


def _object(value):
    if not isinstance(value, dict):
        raise ValueError("묶음의 항목 형식이 올바르지 않습니다.")
    return value


def _list(value):
    if not isinstance(value, list):
        raise ValueError("묶음의 목록 형식이 올바르지 않습니다.")
    return value


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("묶음의 문자 항목이 비었거나 형식이 다릅니다.")
    return value


def _display_text(value, kind="text"):
    """Normalize optional JSON metadata without presenting containers as text."""
    if type(value) is str:
        text = value.strip()
        if any(c.isprintable() and not c.isspace() for c in text):
            return text
    elif type(value) in (int, float, bool):
        try:
            return f"미검증 표기: {value}"
        except ValueError:  # An integer can exceed Python's decimal conversion limit.
            pass
    if kind == "title":
        return ""
    return "판본 표기 불명" if kind == "version" else "표기 없음"


def _label(value, kind="text"):
    """Bound optional labels before format-specific escaping, never whole cells or rows."""
    text = _display_text(value, kind)
    if len(text) > MAX_LABEL_CHARS:
        return text[: MAX_LABEL_CHARS - len(OMISSION_MARKER)] + OMISSION_MARKER
    return text


def _date(value, compact=False):
    value = _text(value)
    pattern = r"[0-9]{8}" if compact else r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    if not re.fullmatch(pattern, value):
        raise ValueError("날짜 형식이 올바르지 않습니다.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError("존재하지 않는 날짜입니다.") from None


def _warnings(obj):
    # Warnings are review evidence, not optional labels. Keep their full text.
    return [
        "경고: " + _display_text(w) for w in _list(_object(obj).get("warnings", []))
    ]


def _join(values):
    return "; ".join(dict.fromkeys(values))


def _item_row(item, as_of, gaps):
    identifier = _text(item.get("id"))
    meta = _object(item.get("metadata", {}))
    record = _object(item.get("record", {}))
    for key in (
        "article_text_available",
        "applicability_verified",
        "review_verified",
        "legal_verified",
    ):
        if item.get(key, False) is not False:
            raise ValueError("근거 묶음에 허용되지 않는 검증 상태입니다.")
    title = (
        _label(item.get("title"), "title")
        or _label(meta.get("title"), "title")
        or _label(meta.get("name"), "title")
        or _label(record.get("title"), "title")
    )
    label = f"{title} ({identifier})" if title and title != identifier else identifier
    versions, states = [], []
    notes = list(gaps) + _warnings(item)
    if "warnings" not in item:
        # Schema 1 projects out item-level warnings. Do not equate absence with no warnings.
        notes.append("원자료 경고는 묶음에 저장되지 않음 — 원문 확인")
    for field, caption in (
        ("reference_status", "참조"),
        ("progress", "진행"),
        ("identity_status", "식별"),
    ):
        for obj in (item, meta, record):
            if field in obj:
                states.append(caption + ": " + _label(obj[field]))
    if item.get("publication_hold") is True or record.get("publication_hold") is True:
        states.append("공개 보류")
    if item.get("review_verified") is False:
        states.append("검토 미확인")

    if identifier.startswith("law/"):
        kind = "판본 메타데이터"
        sequence = LAW_VERSION_ID.fullmatch(identifier)
        if not sequence or item.get("kind") != "historical-version-metadata":
            raise ValueError("법령 판본 식별자가 올바르지 않습니다.")
        for entry in _list(item.get("entries")):
            if _object(entry).get("lsiSeq") != sequence[2]:
                raise ValueError("판본 목록과 자료 ID가 다릅니다.")
            effective = _date(entry.get("efYd"), compact=True)
            versions.append(f"목록 판본 {sequence[2]} · 시행일 {effective}")
            if as_of != "미지정" and effective > as_of:
                notes.append("기준일 이후 시행 판본")
            name = _label(entry.get("name"), "title")
            if label == identifier and name and name != identifier:
                label = f"{name} ({identifier})"
        if not any(NO_ARTICLE in note for note in notes):
            notes.append(NO_ARTICLE)
    elif identifier.startswith("faq/"):
        if not re.fullmatch(r"faq/molit/lawgo/[0-9]+", identifier):
            raise ValueError("FAQ 식별자가 올바르지 않습니다.")
        kind = "FAQ"
        notes.append("공식 유권해석 아님")
    elif identifier.startswith("identity-hold/"):
        if not re.fullmatch(r"identity-hold/molit/[^/\s]+", identifier):
            raise ValueError("식별 보류 자료 ID가 올바르지 않습니다.")
        kind = "식별 보류 자료"
        states.append("동일성 미해결")
        notes.append("동일 자료로 인용할 수 없음")
    else:
        repo, path = item.get("repo"), _text(item.get("path"))
        if repo not in REPOS:
            raise ValueError("알 수 없는 자료 저장소입니다.")
        if identifier.startswith("edu/"):
            exam = re.fullmatch(
                r"edu/([12])/([a-z][a-z0-9_]*/[0-9]{1,3}/[0-9]{2})", identifier
            )
            if not exam or repo != "kapa_edu_" + exam[1] or path != exam[2] + ".tex":
                raise ValueError("문항 ID와 파일 정보가 다릅니다.")
        elif identifier != f"{repo}:{path}":
            raise ValueError("문서 ID와 파일 정보가 다릅니다.")
        kind = KINDS[content_kind(repo, path)]
        if not identifier.startswith("edu/"):
            notes.append(NO_ARTICLE)
    if "version" in item:
        versions.append("자료 기재 판본: " + _label(item["version"], "version"))
    if not versions:
        versions.append("판본·시행일 미확인")
    for key in ("locked_revision", "revision"):
        if key in item:
            versions.append("저장소 리비전: " + _label(item[key]))
    return (
        as_of,
        label,
        kind,
        _join(versions),
        "미확인",
        _join(states) or "검토 기록 없음",
        _join(notes) or "법적 적용 여부 미확인",
    )


def _rows(bundle):
    snap = _object(_object(bundle).get("snapshot"))
    if type(bundle.get("schema")) is not int or bundle["schema"] != 1:
        raise ValueError("지원하지 않는 근거 묶음 형식입니다.")
    for key in (
        "as_of",
        "coverage",
        "checks",
        "missing_items",
        "document_ids",
        "question_ids",
    ):
        if key not in snap or key not in bundle or snap[key] != bundle[key]:
            raise ValueError("묶음과 스냅샷의 항목이 일치하지 않습니다.")
    as_of = "미지정" if snap["as_of"] is None else _date(snap["as_of"])
    coverage = _object(snap["coverage"])
    for obj in (
        bundle,
        snap,
        bundle["coverage"],
        coverage,
        _object(snap.get("pinned_catalog", {})),
    ):
        if obj.get("legal_verified", False) is not False:
            raise ValueError("법적 검증 완료로 표시할 수 없습니다.")
    for obj in (bundle["coverage"], coverage):
        if (
            obj.get("legal_verified") is not False
            or obj.get("complete_legal_research") is not False
        ):
            raise ValueError("법적 검증 또는 조사 완료로 표시할 수 없습니다.")
    ids = []
    for key in ("document_ids", "question_ids"):
        selection = _list(snap[key])
        if len(selection) > 100:
            raise ValueError("선택 자료 수가 한도를 넘었습니다.")
        ids.extend(_text(identifier) for identifier in selection)
    selected = _list(snap.get("selected"))
    if len(set(ids)) != len(ids) or ids != [
        _object(item).get("id") for item in selected
    ]:
        raise ValueError("선택한 자료 ID 또는 순서가 일치하지 않습니다.")

    scope = _label(coverage.get("scope"))
    summary = [
        "선택한 저장 자료만 포함"
        if scope == "selected stored sources only"
        else "조사 범위: " + scope,
        NO_ARTICLE,
        "법적 조사 미완료",
    ]
    if not selected:
        summary.append("선택한 자료 없음")
    by_id = {identifier: [] for identifier in ids}
    for gap in _list(snap["missing_items"]):
        reason = _display_text(_object(gap).get("reason"))
        reason = GAPS.get(reason, reason)
        identifier = gap.get("id")
        if identifier is None:
            summary.append(reason)
        elif _text(identifier) in by_id:
            by_id[identifier].append(reason)
        else:
            summary.append(f"{identifier}: {reason}")
    for obj in (
        bundle,
        snap,
        snap.get("dependency", {}),
        snap.get("pinned_catalog", {}),
    ):
        summary.extend(_warnings(obj))
    for repo in _list(snap.get("repositories", [])):
        summary.extend(
            f"{_label(repo.get('repo'))} {warning}" for warning in _warnings(repo)
        )
    pinned = snap.get("pinned_catalog", {})
    if pinned.get("resolved") is False:
        summary.append("고정 판본 목록 미확인")
    elif "coverage" in pinned:
        summary.append("판본 목록 범위: " + _label(pinned["coverage"]))
    states = ["법적 검증 안 됨 (legal_verified=false)"]
    checks = {
        "immutable_source_provenance": "고정 출처",
        "applicable_date_and_version": "적용일·판본",
        "legal_review": "법적 검토",
    }
    for check in _list(snap["checks"]):
        name = _label(_object(check).get("check"))
        if type(check.get("passed")) is not bool:
            raise ValueError("검사 상태는 참 또는 거짓이어야 합니다.")
        if name in ("applicable_date_and_version", "legal_review") and check["passed"]:
            raise ValueError("묶음의 법적 검토 상태가 일치하지 않습니다.")
        states.append(
            checks.get(name, name) + (" 확인" if check["passed"] else " 미확인")
        )
    yield (
        as_of,
        "묶음 전체",
        "검토 범위",
        "—",
        "미확인",
        _join(states),
        _join(summary),
    )
    for item in selected:
        yield _item_row(item, as_of, by_id[item["id"]])


def _markdown_cell(cell):
    # Encode Markdown punctuation in data, not in the table structure.
    return re.sub(
        r"[\\|`*\[\]~!]|(?<!\w)_|_(?!\w)",
        lambda m: f"&#{ord(m[0])};",
        escape(" ".join(cell.splitlines())),
    )


def _csv_cell(cell):
    # Quoting alone does not neutralize spreadsheet formulas.
    return "'" + cell if cell.lstrip().startswith(("=", "+", "-", "@")) else cell


def render_citation_table(bundle: dict, format: TableFormat = "markdown") -> str:
    """Render stored metadata in selection order; not a digest or current-source check."""
    if format not in ("markdown", "csv"):
        raise ValueError("형식은 markdown 또는 csv여야 합니다.")
    rows = _rows(bundle)
    if format == "csv":
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(HEADERS)
        writer.writerows([_csv_cell(cell) for cell in row] for row in rows)
        result = out.getvalue()
    else:
        lines = [
            "| " + " | ".join(HEADERS) + " |",
            "| " + " | ".join(["---"] * len(HEADERS)) + " |",
        ]
        lines.extend(
            "| " + " | ".join(_markdown_cell(cell) for cell in row) + " |"
            for row in rows
        )
        result = "\n".join(lines)
    if len(result.encode("utf-8")) > MAX_RESPONSE_BYTES:
        raise ValueError("인용표가 너무 큽니다. 자료 수를 줄여 주세요.")
    return result
