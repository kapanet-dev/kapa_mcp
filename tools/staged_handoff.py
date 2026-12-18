# SPDX-License-Identifier: AGPL-3.0-only
"""Offline handoff from a protected staging zip. No release, upload or U4 approval capability."""

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage_candidate import check_identity, digest, need, slots


def handoff(expected, actual, archive, destination):
    """Caller supplies protected expected identity and independent Actions API coordinates.

    The later publisher must upload these flat files verbatim to the same immutable tag.
    Failure cannot leave a partially populated destination available for upload.
    """
    check_identity(expected, actual, archive)
    need(not destination.exists(), "destination exists")
    with (
        tempfile.TemporaryDirectory(dir=destination.parent) as tmp,
        ZipFile(archive) as z,
    ):
        stage = Path(tmp) / "export"
        stage.mkdir()
        manifest = z.read("closures.json")
        locks = json.loads(manifest)
        need(set(locks) == set(slots()), "slots")
        members = {"closures.json"}
        for slot, closure in locks.items():
            for name, info in closure["files"].items():
                need(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.+-]*", name), "asset name")
                member = slot + "/" + name
                members.add(member)
                flat = slot + "-" + name
                url = f"https://github.com/kapanet-dev/kapa_mcp/releases/download/{expected['tag']}/{flat}"
                need(info["url"] == url, "wrong release destination")
                p = stage / flat
                with z.open(member) as src, p.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                need(
                    p.stat().st_size == info["size"] and digest(p) == info["sha256"],
                    "wrong release bytes",
                )
        # Contract v2 is mandatory: a candidate without the producer's payload cannot be handed off.
        need("payload.v2.json" in z.namelist(), "missing v2 payload")
        members.add("payload.v2.json")
        (stage / "payload.v2.json").write_bytes(z.read("payload.v2.json"))
        entries = [i.filename for i in z.infolist() if not i.is_dir()]
        need(sorted(entries) == sorted(members), "unexpected staging contents")
        (stage / "closures.json").write_bytes(manifest)
        stage.rename(destination)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("expected", "observed", "archive", "destination"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    handoff(
        json.loads(a.expected.read_bytes()),
        json.loads(a.observed.read_bytes()),
        a.archive,
        a.destination,
    )
