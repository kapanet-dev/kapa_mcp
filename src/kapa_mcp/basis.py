# SPDX-License-Identifier: AGPL-3.0-only
"""Original-versus-revised basis labels for every surface that shows questions.

Owner rule (2026-12-10): original questions keep the exam-time wording and
official answer and may differ from current law; revised questions follow the
latest law, precedents and standards as of their revision date (ledger
``as_of``). The canonical wording is kapa_exam
``first/revised/README.md#원본과-개정-문항의-기준-시점``; the Korean notices below
are byte-identical to ``ORIGINAL_NOTICE`` in kapa_exam
``shared/tools/exam_layout.py`` (092341f).

This adapter reads and renders only the original question fragments; it does
not read revised ledgers, so every label it emits has ``kind: "original"``.
"""

CANONICAL = "kapa_exam:first/revised/README.md#원본과-개정-문항의-기준-시점"

ORIGINAL_NOTICE = {
    1: "원본 문항: 출제 당시의 문구와 공식 정답을 그대로 보존하며, 현행 법령·판례·기준과 다를 수 있습니다.",
    2: "원본 문제: 출제 당시의 문구를 그대로 보존하며, 현행 법령·판례·기준과 다를 수 있습니다.",
}
ORIGINAL_NOTICE_EN = {
    1: (
        "Original question: the wording and official answer are preserved as set at the exam "
        "and may differ from current law, precedents and standards."
    ),
    2: (
        "Original question: the wording is preserved as set at the exam and may differ from "
        "current law, precedents and standards. No official answer is published."
    ),
}


def _exam(exam):
    number = int(exam)
    if number not in ORIGINAL_NOTICE:
        raise ValueError("exam must be 1 or 2")
    return number


def original_basis(exam):
    """JSON label for an original question fragment returned unchanged."""
    number = _exam(exam)
    return {
        "kind": "original",
        "standard": "exam_time",
        "as_of": None,
        "note": ORIGINAL_NOTICE[number],
        "note_en": ORIGINAL_NOTICE_EN[number],
        "reference": CANONICAL,
    }


def notice_tex(exam):
    """The one-line TeX paragraph printed under a round heading (same as kapa_exam)."""
    return r"\noindent{\small " + ORIGINAL_NOTICE[_exam(exam)] + r"}\par\medskip"
