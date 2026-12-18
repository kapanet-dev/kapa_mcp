# SPDX-License-Identifier: AGPL-3.0-only
"""Catch YAML plain scalars that GitHub cannot parse in workflow files.

A one-line `key: value` whose unquoted value contains ': ' or ' #' is invalid (or silently
truncated) YAML; GitHub then rejects the whole workflow (e.g. "does not have a
'workflow_dispatch' trigger"). v0.3.0's U4 workflows shipped like that, so every workflow is
checked here with the standard library only.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(r'^\s*(?:-\s+)?[A-Za-z0-9_.-]+:\s+(?P<value>[^\s|>\'"&*!{\[#].*)$')


def bad_lines(text):
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line)
        if m and ": " in m.group("value"):
            out.append((number, line.strip()))
    return out


def test_no_plain_scalar_with_colon_space():
    problems = {}
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        lines = bad_lines(path.read_text(encoding="utf-8"))
        if lines:
            problems[path.name] = lines
    assert problems == {}


def test_detector_catches_the_v030_bug():
    assert bad_lines("        run: printf 'u4: commit=%s\\n' x >> y\n")
    assert not bad_lines("        run: |\n          printf 'u4: commit=%s\\n' x >> y\n")
    assert not bad_lines("        uses: actions/checkout@abc # v7\n")
