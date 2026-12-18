# SPDX-License-Identifier: AGPL-3.0-only
"""Protected-run handoff. Never create, move or publish a tag or release."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from marketplace_stage import v2
from stage_candidate import WF, digest, need
from staged_handoff import handoff

REPO = "kapanet-dev/kapa_mcp"
# Contract v2 publication switch. Re-verified 2026-12-11 against the merged combination
# hub f622ec5 (tools/update_sync/marketplace_v2.py sha256 4e83a4f0...d94d = vendored copy =
# VERIFIER_SHA256) / MCP e68952a / U4 workflows #46 (92eb4b9). On only so the tagged commit can
# publish: every protected gate below (APPROVED_HANDOFF, U4 evidence, immutable Release, stable
# record) still applies. Change only in a reviewed PR; there is no environment or flag override.
V2_PUBLICATION = True


class GitHub:
    """Only GitHub paths derived from pinned IDs. gh handles artifact redirects."""

    def get(self, path):
        return json.loads(
            subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"])
        )

    def download(self, identifier, path):
        with path.open("xb") as stream:
            subprocess.run(
                ["gh", "api", f"repos/{REPO}/actions/artifacts/{identifier}/zip"],
                stdout=stream,
                check=True,
            )

    def asset(self, identifier, path):
        with path.open("xb") as stream:
            subprocess.run(
                [
                    "gh",
                    "api",
                    "-H",
                    "Accept: application/octet-stream",
                    f"repos/{REPO}/releases/assets/{identifier}",
                ],
                stdout=stream,
                check=True,
            )

    def attach(self, tag, path):
        subprocess.run(
            ["gh", "release", "upload", tag, str(path), "--repo", REPO], check=True
        )


class Distribution:
    def __init__(self, directory):
        self.directory = directory

    def submit(self, wheel, name):
        # The isolated OIDC job receives only this wheel. Never rebuild a distribution.
        self.directory.mkdir()
        shutil.copyfile(wheel, self.directory / name)


def artifact(api, receipt, workflow, prefix, directory):
    run_id, attempt, aid = (receipt[k] for k in ("run", "attempt", "artifact_id"))
    need(
        all(type(i) is int and i > 0 for i in (run_id, attempt, aid)), "invalid API IDs"
    )
    run = api.get(f"actions/runs/{run_id}/attempts/{attempt}")
    need(
        (
            run["id"],
            run["run_attempt"],
            run["repository"]["full_name"],
            run["path"],
            run["event"],
            run["status"],
            run["conclusion"],
            run["head_sha"],
        )
        == (
            run_id,
            attempt,
            REPO,
            workflow,
            "workflow_dispatch",
            "completed",
            "success",
            receipt["commit"],
        ),
        "unsuccessful or unexpected attempt",
    )
    a = api.get(f"actions/artifacts/{aid}")
    need(
        (
            a["id"],
            a["workflow_run"]["id"],
            a["workflow_run"]["head_sha"],
            a["expired"],
            a["name"],
            a["digest"],
        )
        == (
            aid,
            run_id,
            receipt["commit"],
            False,
            f"{prefix}-{run_id}-{attempt}",
            "sha256:" + receipt["artifact_sha256"],
        ),
        "unowned artifact",
    )
    p = directory / (prefix + ".zip")
    api.download(aid, p)
    need(digest(p) == receipt["artifact_sha256"], "downloaded artifact digest")
    return p, run


def promote(api, sink, approval, directory, tag, mode):
    """Approval comes solely from protected environment, not the Release or either zip."""
    need(mode != "publish" or V2_PUBLICATION, "v2 publication disabled")
    c = approval["candidate"]
    u = approval["u4"]
    need(
        c["repo"] == REPO
        and c["workflow"] == WF
        and c["tag"] == tag
        and re.fullmatch(r"v\d+\.\d+\.\d+", tag)
        and tag != "v0.2.1",
        "protected candidate tag",
    )
    need(api.get("commits/" + tag)["sha"] == c["commit"], "tag target")
    candidate, run = artifact(api, c, WF, "candidate", directory)
    need(run["head_branch"] == tag, "staging ref")
    proof, _ = artifact(api, u, ".github/workflows/update-u4.yml", "u4", directory)
    with ZipFile(proof) as z:
        need(z.namelist() == ["evidence.json"], "unexpected proof contents")
        raw = z.read("evidence.json")
    need(
        hashlib.sha256(raw).hexdigest() == approval["evidence_sha256"],
        "U4 evidence digest",
    )
    files = directory / "release-files"
    handoff(c, candidate_identity(c, run), candidate, files)
    manifest = files / "closures.json"
    # v2 is mandatory in the live gate: a v1 approval cannot select a fallback.
    payload = (files / "payload.v2.json").read_bytes()
    locks = json.loads(manifest.read_bytes())
    b = locks["B"]
    # The hub verifier re-reads the real staged bytes (sizes, digests, bundle heads, per-row closure).
    bound = v2.binding(
        payload,
        c,
        approval["package_sha256"],
        verification_view(files, directory / "verify-B", b["files"]),
    )
    p = v2.decode(payload)
    v2.gate(
        p["files"] == b["files"]
        and p["pins"] == b["pins"]
        and p["wheel"] == b["wheel"]
        and {k: r["files"] for k, r in p["rows"].items()}
        == {k: r["files"] for k, r in b["rows"].items()},
        "untested closures",
    )
    v2.gate(
        bound["rows"] == approval["required_rows"]
        and v2.sha(payload) == approval["payload_sha256"],
        "unverified U4 closure",
    )
    evidence = v2.decode(raw)
    v2.gate(
        type(evidence) is dict
        and set(evidence) == {"reports"}
        and type(evidence["reports"]) is dict,
        "U4 evidence shape",
    )
    reports = {k: v2.encode(v) for k, v in evidence["reports"].items()}
    # Rollback baseline = protected SHA-256 of the current production record (promotion.v2.json
    # of the stable Release), from the protected approval, never from the candidate; None only before the first set.
    stable = approval["stable_sha256"]
    promotion = v2.verify_reports(
        payload, bound, reports, approval["report_digests"], stable
    )
    # The hub checks the new set against the record bytes themselves (sequence high-water,
    # monotone withdrawals, rollback withdrawal), read from the stable Release, not the candidate.
    record = stable_record(api, approval, directory)
    promotion = v2.publication(
        promotion, approval["sequence"], approval["withdrawn_sequences"], record
    )
    (files / "promotion.v2.json").write_bytes(v2.encode(promotion))
    locks = json.loads(manifest.read_bytes())
    name = locks["B"]["wheel"]
    wheel = files / ("B-" + name)
    need(
        name == f"kapa_mcp-{tag[1:]}-py3-none-any.whl"
        and digest(wheel) == locks["B"]["files"][name]["sha256"],
        "release wheel",
    )
    release = api.get("releases/" + str(approval["release_id"]))
    need(
        release["id"] == approval["release_id"] and release["tag_name"] == tag,
        "release identity",
    )
    if mode == "attach":
        need(release["draft"] is True, "attach requires draft")
        # Resumable on the draft only: a rerun after a partial attach skips assets already
        # uploaded with the same size and GitHub sha256 digest and never overwrites (no --clobber).
        # Every existing asset is checked before the first upload, so a mismatch stops with no write.
        present = {a["name"]: a for a in release["assets"]}
        missing = []
        for p in sorted(files.iterdir()):
            old = present.get(p.name)
            if old is None:
                missing.append(p)
                continue
            need(
                (old.get("state"), old.get("size"), old.get("digest"))
                == ("uploaded", p.stat().st_size, "sha256:" + digest(p)),
                "existing release asset differs",
            )
        for p in missing:
            api.attach(tag, p)
    else:
        need(
            mode == "publish"
            and release["draft"] is False
            and release["immutable"] is True,
            "immutable release required",
        )
    snapshots = api.get("releases/" + str(release["id"]))["assets"]
    remote = {
        a["name"]: (a["size"], a["digest"])
        for a in snapshots
        if a["state"] == "uploaded"
    }
    for p in files.iterdir():
        need(
            remote.get(p.name) == (p.stat().st_size, "sha256:" + digest(p)),
            "release asset digest",
        )
    if mode == "publish":
        sink.submit(wheel, name)


def stable_record(api, approval, directory):
    """Bytes of the current production record: `promotion.v2.json` of the published immutable
    Release `stable_release_id` named by the protected approval, accepted only if their SHA-256
    is the approved `stable_sha256`. None (with no Release) only before the first set."""
    stable, rid = approval["stable_sha256"], approval["stable_release_id"]
    if stable is None:
        need(rid is None, "stable release id")
        return None
    need(
        type(rid) is int and rid > 0 and rid != approval["release_id"],
        "stable release id",
    )
    r = api.get("releases/" + str(rid))
    need(
        r["id"] == rid and r["draft"] is False and r["immutable"] is True,
        "protected stable release",
    )
    found = [
        a
        for a in r["assets"]
        if a["name"] == "promotion.v2.json" and a["state"] == "uploaded"
    ]
    need(
        len(found) == 1 and found[0]["digest"] == "sha256:" + stable,
        "stable record asset",
    )
    path = directory / "stable-promotion.v2.json"
    api.asset(found[0]["id"], path)
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == stable, "stable record digest")
    return raw


def verification_view(files, view, manifest):
    """Plain-named B files for the hub verifier, linked (or copied) from the flat release files."""
    view.mkdir()
    for name in manifest:
        try:
            os.link(files / ("B-" + name), view / name)
        except OSError:
            shutil.copyfile(files / ("B-" + name), view / name)
    return view


def candidate_identity(c, run):
    return dict(
        c,
        repo=run["repository"]["full_name"],
        workflow=run["path"],
        run=run["id"],
        attempt=run["run_attempt"],
        commit=run["head_sha"],
        tag=run["head_branch"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["attach", "publish"])
    p.add_argument("work", type=Path)
    p.add_argument("dist", type=Path)
    a = p.parse_args()
    approval = json.loads(os.environ["APPROVED_HANDOFF"])
    a.work.mkdir(exist_ok=False)
    promote(
        GitHub(),
        Distribution(a.dist),
        approval,
        a.work,
        os.environ["GITHUB_REF_NAME"],
        a.mode,
    )
