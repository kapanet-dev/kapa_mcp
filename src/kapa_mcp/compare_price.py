# SPDX-License-Identifier: AGPL-3.0-only
"""Compare one public aggregate with a normalized Hub or Skills JSON response."""

import argparse
import json
import sys
from pathlib import Path

from kapa_mcp.prices import PINS, lookup


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def compare(workspace, kind, year, sido, payload):
    if kind not in PINS:
        return "unsupported"
    reference = lookup(workspace, kind, year, sido)
    if reference["status"] != "ok":
        return reference["status"]
    rows = reference["rows"]
    if len(rows) != 1:
        return "ambiguous"
    # Compare JSON types too: Python equality alone accepts True as 1.
    try:
        peer = json.loads(payload, object_pairs_hook=unique_fields)
        expected = {
            key: reference[key] for key in ("repo_id", "revision", "train_sha256")
        }
        expected.update(status="ok", **rows[0])
        if json.dumps(peer, sort_keys=True, allow_nan=False) != json.dumps(
            expected, sort_keys=True, allow_nan=False
        ):
            return "mismatch"
    except (ValueError, RecursionError):
        return "invalid_input"
    return "match_zero" if expected["records"] == 0 else "match"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("kind")
    parser.add_argument("year", type=int)
    parser.add_argument("sido")
    args = parser.parse_args()
    payload = sys.stdin.buffer.read(65537)
    if len(payload) > 65536:
        print("invalid_input")
        return 2
    result = compare(args.workspace, args.kind, args.year, args.sido, payload)
    print(result)
    return 0 if result in ("match", "match_zero") else 1


if __name__ == "__main__":
    sys.exit(main())
