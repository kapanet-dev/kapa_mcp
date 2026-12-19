# SPDX-License-Identifier: AGPL-3.0-only
"""AST mutation inventory: each actual gate predicate gets a rejecting witness.

A newly introduced gate without a witness fails CI. The mutant removes only
that gate. End-to-end tests exercise placement, ordering and provenance separately.
"""

import ast
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import stage_candidate as sc  # noqa: E402 - requires the tools path above
import promote_candidate as pc  # noqa: E402 - requires the tools path above
import u4_host as uh  # noqa: E402 - requires the tools path above


def witnesses(tmp):
    f = tmp / "f"
    f.write_bytes(b"x")
    g = tmp / "g"
    g.write_bytes(b"y")
    fake = SimpleNamespace(is_symlink=lambda: True)
    invalid = "0" * 64
    ident = dict(
        repo=pc.REPO,
        workflow=sc.WF,
        tag="v0.3.0",
        commit="a" * 40,
        artifact_sha256=invalid,
        run=1,
        attempt=1,
        artifact_id=1,
    )
    return {
        "baseline wheel digest": dict(actual=invalid, BASELINE={"sha256": "1" * 64}),
        "installed revision": dict(actual="x", expected="y"),
        "knowledge skills pin": dict(
            lock={"commit": "x", "vendor": {"commit": "y"}}, skills="x"
        ),
        "vendor bytes": dict(blob=b"x", approved=invalid),
        "identity fields": dict(actual={}, expected=ident),
        "producer": dict(expected=dict(ident, repo="other")),
        "invalid release identity": dict(expected=dict(ident, tag="main")),
        "invalid Actions identity": dict(expected=dict(ident, attempt=0)),
        "f'wrong {k}'": dict(actual=dict(ident, run=2), expected=ident, k="run"),
        "wrong archive bytes": dict(archive=f, expected=ident),
        "asset name": dict(name="../escape"),
        "missing asset": dict(p=fake),
        "wrong release bytes": dict(q=f, p=f, info={"size": 1, "sha256": invalid}),
        "stable tag required": dict(tag="main"),
        "snapshot set": dict(
            layout="other", pins=dict.fromkeys(sc.LAYOUT_REPOSITORIES)
        ),
        "invalid pin": dict(pin={"url": "bad"}, url="expected", rev="a" * 40),
        "invalid parent network namespace": dict(
            sys=SimpleNamespace(platform="win32"), parent="4:11"
        ),
        "unchanged network namespace": dict(
            network_namespace_id=lambda: "4:11", parent="4:11"
        ),
        "loopback-only namespace required": dict(interfaces={"lo", "eth0"}),
        "destination exists": dict(destination=tmp),
        "slots": dict(locks={"A": 1}),
        "wrong release destination": dict(info={"url": "bad"}, url="expected"),
        "unexpected staging contents": dict(entries=["a", "a"], members={"a"}),
        "invalid API IDs": dict(run_id=1, attempt=0, aid=2),
        "unsuccessful or unexpected attempt": dict(
            run=dict(
                id=1,
                run_attempt=1,
                repository={"full_name": pc.REPO},
                path=sc.WF,
                event="workflow_dispatch",
                status="completed",
                conclusion="failure",
                head_sha="a" * 40,
            ),
            run_id=1,
            attempt=1,
            workflow=sc.WF,
            receipt=ident,
        ),
        "unowned artifact": dict(
            a=dict(
                id=1,
                workflow_run={"id": 999, "head_sha": "a" * 40},
                expired=False,
                name="candidate-1-1",
                digest="sha256:" + invalid,
            ),
            aid=1,
            run_id=1,
            prefix="candidate",
            attempt=1,
            receipt=ident,
        ),
        "downloaded artifact digest": dict(p=f, receipt=ident),
        "protected candidate tag": dict(c=ident, tag="main"),
        "tag target": dict(
            api=SimpleNamespace(get=lambda _: dict(sha="b" * 40)), tag="v0.3.0", c=ident
        ),
        "staging ref": dict(run={"head_branch": "main"}, tag="v0.3.0"),
        "authorization artifact contents": dict(
            z=SimpleNamespace(namelist=lambda: ["x"])
        ),
        "unexpected proof contents": dict(z=SimpleNamespace(namelist=lambda: ["x"])),
        "U4 evidence digest": dict(raw=b"x", approval={"evidence_sha256": invalid}),
        "row set": dict(keys=[]),
        "unsupported platform": dict(keys=["linux/riscv64"]),
        "unhashed lock": dict(m=None),
        "row resolution": dict(m=None, names=[], pins={"alpha": "1.0"}),
        "conflicting row wheel": dict(q=f, p=g),
        "no rehearsal row": dict(row=None),
        "missing v2 payload": dict(
            z=SimpleNamespace(namelist=lambda: ["closures.json"])
        ),
        "v2 publication disabled": dict(mode="publish", V2_PUBLICATION=False),
        "ledger inside trial directory": dict(
            outside=lambda ledger, directory: False, ledger=None, directory=tmp
        ),
        "release wheel": dict(name="wrong.whl", tag="v0.3.0"),
        "release identity": dict(
            release={"id": 1}, approval={"release_id": 2}, tag="v0.3.0"
        ),
        "attach requires draft": dict(release={"draft": False}),
        "existing release asset differs": dict(
            old={"state": "uploaded", "size": 1, "digest": "sha256:" + invalid}, p=f
        ),
        "immutable release required": dict(
            mode="publish", release={"draft": False, "immutable": False}
        ),
        "release asset digest": dict(remote={}, p=f),
        "stable release id": dict(rid=1, approval={"release_id": 1}),
        "protected stable release": dict(
            r={"id": 1, "draft": True, "immutable": True}, rid=1
        ),
        "stable record asset": dict(found=[], stable=invalid),
        "stable record digest": dict(raw=b"x", stable=invalid),
        # u4_host: protected U4 inputs, remote claim, real-host steps, evidence
        "protected fields": dict(c=None),
        "skills refs": dict(s=None),
        "protected digests": dict(
            c={"authorization_sha256": "x", "stable_sha256": None}
        ),
        "host versions": dict(c={"claude_version": "x", "codex_version": "1.0.0"}),
        "package files": dict(files={}, entry={"files": {"a": "b"}}),
        "package digest": dict(raw=b"x", entry={"sha256": invalid}),
        "plugin runtime pin": dict(
            rt={}, c={"repo": 1, "tag": 1, "commit": 1}, bound={"payload_sha256": "x"}
        ),
        "skills checkout": dict(head="a", ref="b", dirty=""),
        "claim key": dict(key="u4-x"),
        "rehearsal coordinates": dict(run=0, attempt=1, ttl=1),
        "pending rehearsal run": dict(
            u4=dict(
                id=1,
                run_attempt=1,
                repository={"full_name": pc.REPO},
                path="other",
                event="workflow_dispatch",
                head_sha="a",
                head_branch="v",
            ),
            run=1,
            attempt=1,
            c={"commit": "a", "tag": "v"},
        ),
        "rehearsal commit": dict(
            head="b" * 40, cfg={"candidate": {"commit": "a" * 40}}
        ),
        "claimed attempt": dict(claimed={"run": 1, "attempt": 1}, run=1, attempt=2),
        "remote claim": dict(
            api=SimpleNamespace(ref_target=lambda r: "b"),
            run=1,
            attempt=1,
            claimed={"binding": {"candidate": {"commit": "a"}}},
        ),
        "host command failed": dict(r=SimpleNamespace(returncode=1)),
        "claude marketplace": dict(
            host=SimpleNamespace(run=lambda *a, **k: '{"outcome":"failed"}'), source="x"
        ),
        "claude marketplace declaration": dict(entry=None),
        "claude plugin data kept": dict(data=tmp),
        "claude plugin options kept": dict(
            claude_options=lambda h: None, host=None, python="x"
        ),
        "claude installed version": dict(found=[], lock_entry={"version": "1"}),
        "claude installed copy": dict(
            found=[{"installPath": str(tmp)}], lock_entry={"files": {"x": "y"}}
        ),
        "exactly one plugin:kapa:kapa": dict(kapa={}),
        "no download before consent": dict(data=SimpleNamespace(iterdir=lambda: [])),
        "bootstrap status": dict(record={"status": "x"}, lock_entry={}),
        "codex installed version": dict(found=[], lock_entry={"version": "1"}),
        "codex installed copy": dict(
            added={"installedPath": str(tmp)}, lock_entry={"files": {}}
        ),
        "codex skill discovery": dict(
            host=SimpleNamespace(run=lambda *a, **k: "", project=None)
        ),
        "codex registers no MCP server": dict(
            host=SimpleNamespace(run=lambda *a, **k: '[{"name":"kapa"}]')
        ),
        "update changes version": dict(base={"version": "1"}, cand={"version": "1"}),
        "interrupted slot usable": dict(slot=f),
        "slot recovery": dict(slot=tmp),
        "runner row": dict(row="x", bound={"rows": {}}),
        "claim binding": dict(
            v2=SimpleNamespace(binding=lambda *a: 1, sha=lambda r: "x"),
            payload=None,
            cfg={"candidate": None},
            raw=b"",
            assets=None,
            bound=2,
        ),
        "claude version": dict(
            host={"client_version": "1"}, cfg={"claude_version": "2"}
        ),
        "claude host version": dict(
            claude_version=lambda h: "1", h=None, cfg={"claude_version": "2"}
        ),
        "codex version": dict(
            h=SimpleNamespace(run=lambda *a: "codex-cli 0.1.0"),
            cfg={"codex_version": "0.2.0"},
        ),
        "missing row report": dict(reports={}, bound={"rows": {"a": 1}}),
        "issuer input": dict(issued={}),
        "missing codex row": dict(codex={}, reports={"a": 1}),
    }


def gates():
    for module in (
        "stage_candidate",
        "staged_handoff",
        "promote_candidate",
        "u4_trial",
        "u4_host",
    ):
        for n in ast.walk(ast.parse((TOOLS / (module + ".py")).read_text("utf8"))):
            if (
                isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id == "need"
            ):
                label = n.args[1]
                name = (
                    label.value
                    if isinstance(label, ast.Constant)
                    else ast.unparse(label)
                )
                yield module, name, n


@pytest.mark.parametrize(
    "module,label,node", list(gates()), ids=[f"{m}:{s}" for m, s, _ in gates()]
)
def test_no_surviving_gate_mutant(module, label, node, tmp_path):
    env = {
        **vars(sc),
        **vars(pc),
        **(vars(uh) if module == "u4_host" else {}),
        **witnesses(tmp_path)[label],
    }
    original = compile(ast.Expression(node), module, "eval")
    with pytest.raises(ValueError):
        eval(original, env)
    # The same rejecting test must fail when its registered gate is removed.
    mutant = compile(
        ast.fix_missing_locations(ast.Expression(ast.Constant(None))), module, "eval"
    )
    with pytest.raises(pytest.fail.Exception):
        with pytest.raises(ValueError):
            eval(mutant, env)
