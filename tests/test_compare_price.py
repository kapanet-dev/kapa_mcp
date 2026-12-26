# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import json

import pytest

from kapa_mcp.compare_price import compare
from kapa_mcp.prices import PINS


@pytest.fixture
def sample(tmp_path, monkeypatch):
    kind = "apartment"
    revision, digest, _ = PINS[kind]
    rows = [[2026, kind, "가도", "원", 2, 150], [2026, kind, "나도", "원", 0, None]]
    data = json.dumps(rows).encode()
    monkeypatch.setitem(
        PINS, kind, (revision, digest, hashlib.sha256(data).hexdigest())
    )
    folder = tmp_path / ".kapa-prices"
    folder.mkdir()
    (folder / "apartment.json").write_bytes(data)
    prices = [100, 200]
    return dict(
        status="ok",
        repo_id="kapanet-dev/kapa-official-prices-apartment",
        revision=revision,
        train_sha256=digest,
        year=2026,
        category=kind,
        sido="가도",
        unit="원",
        records=len(prices),
        mean_price=sum(prices) // len(prices),
    )


def test_count_semantics(tmp_path, sample):
    assert compare(tmp_path, "apartment", 2026, "가도", json.dumps(sample)) == "match"
    sample.update(sido="나도", records=0, mean_price=None)
    payload = json.dumps(sample)
    assert compare(tmp_path, "apartment", 2026, "나도", payload) == "match_zero"
    assert compare(tmp_path, "apartment", 2026, "다도", payload) == "outside_coverage"
    assert compare(tmp_path, "other", 2026, "나도", payload) == "unsupported"
    assert compare(tmp_path, "standard-land", 2026, "나도", payload) == "unavailable"


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "repo_id",
        "revision",
        "train_sha256",
        "year",
        "category",
        "sido",
        "unit",
        "records",
        "mean_price",
        "extra",
    ],
)
def test_difference(tmp_path, sample, field):
    sample[field] = "different"
    assert (
        compare(tmp_path, "apartment", 2026, "가도", json.dumps(sample)) == "mismatch"
    )


def test_duplicate(tmp_path, sample):
    payload = '{"records":0,' + json.dumps(sample)[1:]
    assert compare(tmp_path, "apartment", 2026, "가도", payload) == "invalid_input"
