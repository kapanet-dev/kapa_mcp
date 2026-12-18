# SPDX-License-Identifier: AGPL-3.0-only
"""U4 harness only, never imported by the production serve predicate. No stable.lock.

Single use (hub `consume_trial`): the approval is bound to one workflow run/attempt and
is claimed in a ledger before any trial callback runs; the claim is never released.

Durability: a single-job rehearsal may use a `DirectoryLedger` created at job start outside
every trial/candidate directory (e.g. `$RUNNER_TEMP/u4-ledger`). update-u4.yml needs one
runner per real-host row, so its `claim` job passes `u4_host.RefLedger` (remote claim) instead
and row jobs never call `rehearse` (tools/u4_host.py). Within that job a second consume (fresh trial
directory, concurrent call, retry loop) hits the same O_EXCL claim and fails. A re-run
gets a new attempt number, which the run/attempt-bound approval rejects. No second job
of the same attempt may call `rehearse`; and the attempt can upload only one
`u4-<run>-<attempt>` evidence artifact (Actions rejects duplicate artifact names in a
run), which is the only evidence promotion accepts. A cross-job design must instead pass
a remote claim object with the same `claim(key, record) -> bool` contract.
"""

import time
from pathlib import Path
from zipfile import ZipFile

from marketplace_stage import v2
from promote_candidate import artifact, candidate_identity
from stage_candidate import WF, check_identity, need

AUTHORIZE_WF = ".github/workflows/authorize-u4.yml"


def outside(ledger, directory):
    root = getattr(ledger, "root", None)
    if root is None:
        return True
    root, directory = Path(root).resolve(), Path(directory).resolve()
    return root != directory and directory not in root.parents


def rehearse(api, protected, run, attempt, directory, package, trial, ledger, now=None):
    """Protected environment supplies receipts/digest and the ledger. Callback uses an isolated slot.

    trial(row, assets, package, bound) runs once per payload row after the single-use claim.
    """
    need(outside(ledger, directory), "ledger inside trial directory")
    c = protected["candidate"]
    archive, r = artifact(api, c, WF, "candidate", directory)
    check_identity(c, candidate_identity(c, r), archive)
    auth, _ = artifact(
        api, protected["issuer"], AUTHORIZE_WF, "authorization", directory
    )
    with ZipFile(auth) as z:
        need(z.namelist() == ["authorization.json"], "authorization artifact contents")
        grant = z.read("authorization.json")
    assets = directory / "assets"
    assets.mkdir()
    with ZipFile(archive) as z:
        payload = z.read("payload.v2.json")
        # Only names the validated payload declares (safe file names) leave the archive.
        for name in v2.validate(payload)["files"]:
            (assets / name).write_bytes(z.read("B/" + name))
    bound = v2.binding(payload, c, v2.sha(package), assets)
    v2.consume_trial(
        grant,
        protected["authorization_sha256"],
        bound,
        run,
        attempt,
        int(time.time()) if now is None else now,
        ledger,
    )
    return {row: trial(row, assets, package, bound) for row in sorted(bound["rows"])}
