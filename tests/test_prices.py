# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import json

import pytest

from kapa_mcp.prices import PINS, lookup


@pytest.mark.parametrize("kind", list(PINS))
def test_local_lookup(tmp_path, monkeypatch, kind):
    data = json.dumps(
        [
            [2025, kind, "가도", "원", 1, 10],
            [2026, kind, "가도", "원", 2, 20],
            [2026, kind, "나도", "원", 3, 30],
        ]
    ).encode()
    revision, digest, _ = PINS[kind]
    monkeypatch.setitem(
        PINS, kind, (revision, digest, hashlib.sha256(data).hexdigest())
    )
    assert lookup(tmp_path, kind, 2026)["status"] == "unavailable"
    path = tmp_path / ".kapa-prices" / f"{kind}.json"
    path.parent.mkdir()
    path.write_bytes(data)
    result = lookup(tmp_path, kind, 2026, "가도")
    assert result["revision"] == revision
    assert result["repo_id"].endswith("-" + kind)
    assert result["rows"] == [
        dict(year=2026, category=kind, sido="가도", unit="원", records=2, mean_price=20)
    ]
    assert len(lookup(tmp_path, kind, 2026)["rows"]) == 2
    assert lookup(tmp_path, kind, 2024)["status"] == "outside_coverage"
    assert lookup(tmp_path, kind, 2026, "가")["status"] == "outside_coverage"
    path.write_bytes(data + b" ")
    assert lookup(tmp_path, kind, 2026)["status"] == "invalid_snapshot"


def test_unknown_type(tmp_path):
    with pytest.raises(ValueError):
        lookup(tmp_path, "../other", 2026)
