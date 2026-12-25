# SPDX-License-Identifier: AGPL-3.0-only
"""Read verified local aggregates. Only the explicit preparation command uses HF."""

import hashlib
import json
from pathlib import Path
from typing import Literal

PriceType = Literal["standard-land", "standard-house", "apartment"]
FIELDS = ("year", "category", "sido", "unit", "records", "mean_price")
# HF commit, manifest train.parquet SHA-256, sorted JSON SHA-256
PINS = {
    "standard-land": (
        "fa8b506aae4842802b7d722307d9a68828c1c097",
        "ae772f5312255b8ec47ed17bfd3c4d24ae91d8917892bf322c0510edc39c5ffd",
        "e6da1d4a8625431642881ef6599249ef381e4e6b06fb790c83eefb9436054ea3",
    ),
    "standard-house": (
        "c1241b04bc5c2ff75d43e7def95175464027da52",
        "d819600e23bda711a4a8b8d7354679de9eb99ff81ab6461526052ffeaec33b03",
        "9234568b2bf13edd8d54cdecacef6ef41ca2f4a4b7b19f6c2c7fb33fc146f465",
    ),
    "apartment": (
        "eff29eacf6175298854c238d8f589638d7b85443",
        "ff0e380d9b26b49b4417b6049f8c637b08b1f7f374bcc8678155749b6f122f0e",
        "64c26697cb60460635c5b49949e89d01c26ef4c7f9586d921fae03266f314e7f",
    ),
}


def lookup(workspace: Path, kind: PriceType, year: int, sido: str | None = None):
    if kind not in PINS:
        raise ValueError("Unsupported price type")
    revision, digest, local_hash = PINS[kind]
    result = {
        "repo_id": f"kapanet-dev/kapa-official-prices-{kind}",
        "revision": revision,
        "train_sha256": digest,
        "scope": "시도별 1월 공시가격 집계 (개별 물건 조회 불가)",
        "years": [2025, 2026],
    }
    if year not in result["years"]:
        return dict(result, status="outside_coverage")
    folder = workspace / ".kapa-prices"
    path = folder / f"{kind}.json"
    try:
        if any(p.is_symlink() or p.is_junction() for p in (folder, path)):
            return dict(result, status="invalid_snapshot")
        if not path.is_file():
            return dict(result, status="unavailable")
        with path.open("rb") as stream:
            data = stream.read(65536)
    except OSError:
        return dict(result, status="unavailable")
    if hashlib.sha256(data).hexdigest() != local_hash:
        return dict(result, status="invalid_snapshot")
    rows = [
        dict(zip(FIELDS, row, strict=True))
        for row in json.loads(data)
        if row[0] == year and (sido is None or row[2] == sido.strip())
    ]
    if not rows:
        return dict(result, status="outside_coverage")
    return dict(result, status="ok", rows=rows)


def prepare(workspace: Path):
    import tempfile
    import urllib.request

    import duckdb

    folder = workspace / ".kapa-prices"
    if not workspace.is_dir() or folder.is_symlink() or folder.is_junction():
        raise ValueError("Invalid workspace or price directory")
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as staging:
        parquet = Path(staging) / "train.parquet"
        for kind, (revision, digest, local_hash) in PINS.items():
            url = (
                f"https://huggingface.co/datasets/kapanet-dev/kapa-official-prices-{kind}"
                f"/resolve/{revision}/data/train.parquet"
            )
            with urllib.request.urlopen(url, timeout=30) as response:
                raw = response.read(65536)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("Unexpected HF file")
            parquet.write_bytes(raw)
            table = duckdb.read_parquet(str(parquet))
            if tuple(table.columns) != FIELDS:
                raise ValueError("Unexpected schema")
            data = json.dumps(sorted(table.fetchall()), separators=(",", ":")).encode()
            if hashlib.sha256(data).hexdigest() != local_hash:
                raise ValueError("Unexpected aggregate data")
            (Path(staging) / f"{kind}.json").write_bytes(data)
        for kind in PINS:
            source = Path(staging) / f"{kind}.json"
            source.replace(folder / source.name)


if __name__ == "__main__":
    import os

    root = os.environ.get("KAPA_WORKSPACE", "")
    if not Path(root).is_absolute():
        raise SystemExit("Set an absolute KAPA_WORKSPACE")
    try:
        prepare(Path(root))
    except Exception:
        raise SystemExit(
            "Price preparation failed. Check network, dependencies and workspace."
        ) from None
