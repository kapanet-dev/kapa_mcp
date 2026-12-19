# SPDX-License-Identifier: AGPL-3.0-only
"""Producer: build the pre-test payload.v2.json from staging outputs.

Never includes package or report digests; those come later from protected U4 inputs.
The candidate-stage workflow runs this CLI after `stage_candidate.py prepare` and then
runs the vendored hub verifier CLI on the result (tests/test_marketplace_roundtrip.py).
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
import marketplace_v2 as v2  # noqa: E402  (byte-for-byte copy of the hub verifier)

# SHA-256 of the hub's tools/update_sync/marketplace_v2.py that tools/vendor/ copies.
# The single pin: update it (and the vendored bytes) together when the hub file changes.
VERIFIER_SHA256 = "4e83a4f0ec7bd831b95b1e4eafeb68b188a7464f878922aa1ef694de2f58d94d"


def check_verifier():
    v2.gate(v2.verifier_sha256() == VERIFIER_SHA256, "vendored verifier")


def produce(locks, release, client_version, knowledge_lock, stable=None):
    """locks: closures.json; release: repo/tag/commit; knowledge_lock: kapa_knowledge deps.lock kapa_skills entry.

    stable: PROTECTED digest of the current production record (promotion.v2.json of the stable Release), None only before
    the first production set. It is the rollback baseline; the candidate never chooses it.
    """
    check_verifier()
    v2.gate(
        type(client_version) is str and client_version.strip() != "", "client version"
    )
    b = locks["B"]
    rows = {
        row: dict(
            host=dict(
                os=r["os"],
                arch=r["arch"],
                client=v2.CLIENT,
                client_version=client_version,
                python=v2.PYTHON,
            ),
            files=r["files"],
        )
        for row, r in b["rows"].items()
    }
    raw = v2.encode(
        dict(
            schema=v2.SCHEMA,
            layout=v2.LAYOUT,
            release=release,
            pins=b["pins"],
            wheel=b["wheel"],
            files=b["files"],
            rows=rows,
            knowledge_skills=knowledge_lock["commit"],
            vendor=knowledge_lock["vendor"]["commit"],
            baseline_sha256=stable,
        )
    )
    v2.validate(raw)
    return raw


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", type=Path)
    ap.add_argument("tag")
    ap.add_argument("commit")
    ap.add_argument("client_version")
    ap.add_argument(
        "--stable",
        default="",
        help="protected SHA-256 of the current production promotion.v2.json; empty before the first production set",
    )
    a = ap.parse_args()
    if not a.client_version.strip():
        ap.error("required Claude Code version")
    locks = json.loads((a.stage / "closures.json").read_bytes())
    repo = a.stage.with_name(a.stage.name + "-build") / "B/kapa_knowledge"
    lock = json.loads(
        subprocess.check_output(
            [
                "git",
                "cat-file",
                "blob",
                locks["B"]["pins"]["kapa_knowledge"] + ":deps.lock",
            ],
            cwd=repo,
        )
    )["kapa_skills"]
    raw = produce(
        locks,
        dict(repo="kapanet-dev/kapa_mcp", tag=a.tag, commit=a.commit),
        a.client_version,
        lock,
        a.stable or None,
    )
    with (a.stage / "payload.v2.json").open("xb") as out:
        out.write(raw)
