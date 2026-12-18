# SPDX-License-Identifier: AGPL-3.0-only
"""Contract v2 round trip without publication.

candidate-stage.yml's own commands (real staging CLI + producer) -> vendored hub verifier
CLI -> MCP production gate (promote_candidate attach) -> hub `serve`. Offline: synthetic
wheels behind a loopback index, synthetic upstream repos as Git mirrors, in-memory GitHub.
"""

import ast
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import threading
from zipfile import ZipFile

import pytest

import marketplace_fixture as fx
from marketplace_fixture import CLOSURES, v2
from test_promotion import APIs, approval, candidate as _candidate, invoke, pc, sc, sha  # noqa: F401  (fixture)
import marketplace_stage
from u4_trial import rehearse

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/candidate-stage.yml"
STEP = "Build once and exercise the exact staged bytes offline"
PRODUCER = "python -I -B tools/marketplace_stage.py"
VERIFIER = "python -I -B tools/vendor/marketplace_v2.py"
ROWS = "windows/x86_64 linux/x86_64"


def test_vendored_hub_verifier_pin():
    # Exact bytes of the hub verifier under review, not a reimplementation in this repo.
    assert v2.verifier_sha256() == marketplace_stage.VERIFIER_SHA256
    raw = Path(v2.__file__).read_bytes()
    assert b"\r\n" not in raw and sha(raw) == marketplace_stage.VERIFIER_SHA256
    marketplace_stage.check_verifier()


def step_commands(text):
    """Shell lines of the staging step's `run: |` block (block-style YAML of this workflow)."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {STEP}")
    run = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run]) - len(lines[run].lstrip())
    out = []
    for line in lines[run + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        if line.strip():
            out.append(line.strip())
    return out


@pytest.fixture(scope="module")
def pip_python(tmp_path_factory):
    # setup-python's interpreter has pip; a uv-managed test venv does not.
    venv = tmp_path_factory.mktemp("pip-python") / "venv"
    subprocess.run(
        [sys.executable, "-m", "venv", venv], check=True, capture_output=True
    )
    return venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def workflow_stage(tmp, text, python):
    """Run the workflow step's commands against a synthetic project; returns (runner temp, tools run)."""
    if shutil.which("uv") is None or shutil.which("git") is None:
        pytest.fail("uv and git are required for the producer round trip")
    upstream = tmp / "upstream"
    pins = fx.snapshot_repos(upstream)
    links = tmp / "links"
    fx.dependency_wheels(links)
    project = tmp / "project"
    project.mkdir()
    shutil.copytree(
        ROOT / "tools", project / "tools", ignore=shutil.ignore_patterns("__pycache__")
    )
    # This round trip models the first production set (STABLE_SHA256 empty, slot B only): offline,
    # with no PyPI download of the published baseline wheel. Slot A is covered by test_candidate_stage
    # and test_promotion's with-baseline fixture.
    script = project / "tools/stage_candidate.py"
    text_, n = re.subn(
        r"^BASELINE = \{\n.*?^\}\n",
        "BASELINE = None\n",
        script.read_text("utf8"),
        count=1,
        flags=re.M | re.S,
    )
    assert n == 1, "stage_candidate.BASELINE layout changed"
    script.write_text(text_, "utf8", newline="\n")
    deps = ", ".join(json.dumps(r) for r in fx.REQUIRES)
    (project / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["setuptools>=77"]\nbuild-backend = "setuptools.build_meta"\n\n'
        f'[project]\nname = "kapa-mcp"\nversion = "0.3.0"\nrequires-python = ">=3.12"\ndependencies = [{deps}]\n',
        "utf8",
    )
    runner = tmp / "runner"
    runner.mkdir()
    env = dict(
        os.environ,
        RUNNER_TEMP=runner.as_posix(),
        GITHUB_REF_NAME=fx.TAG,
        GITHUB_SHA=fx.COMMIT,
        REQUIRED_CLAUDE_VERSION="2.1.0",
        MARKETPLACE_ROWS=ROWS,
        STABLE_SHA256="",
        UV_NO_CONFIG="1",
    )
    for key in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    ran = []
    with fx.Index(links, tmp / "web") as index:
        subprocess.run(
            ["uv", "lock", "--index-url", index.url],
            cwd=project,
            env=env,
            check=True,
            capture_output=True,
        )
        for line in step_commands(text):
            if line.startswith(("parent_netns=", "sudo unshare --net")):
                # Linux network-namespace rehearsal: covered by test_real_offline_installs (dry_run).
                continue
            argv = shlex.split(re.sub(r"\$\{?(\w+)\}?", lambda m: env[m[1]], line))
            if argv[:2] == ["uv", "build"]:
                # The build itself: one universal wheel (carrying the three pins) and one sdist.
                dist = Path(argv[argv.index("--out-dir") + 1])
                dist.mkdir()
                fx.app_wheel(dist, "0.3.0", pins)
                sdist = dist / "kapa_mcp-0.3.0.tar.gz"
                with tarfile.open(sdist, "w:gz") as t:
                    info = b"Metadata-Version: 2.1\nName: kapa-mcp\nVersion: 0.3.0\n"
                    member = tarfile.TarInfo("kapa_mcp-0.3.0/PKG-INFO")
                    member.size = len(info)
                    t.addfile(member, io.BytesIO(info))
            elif argv[:3] == ["python", "-I", "-B"] and argv[3].startswith("tools/"):
                if argv[3:5] == ["tools/stage_candidate.py", "prepare"]:
                    argv += ["--mirrors", upstream.as_posix(), "--index-url", index.url]
                result = subprocess.run(
                    [str(python), *argv[1:]],
                    cwd=project,
                    env=env,
                    capture_output=True,
                    text=True,
                )
                assert result.returncode == 0, (
                    f"{argv[3]} failed:\n{result.stdout}\n{result.stderr}"
                )
                ran.append((argv[3], result.stdout))
            else:
                pytest.fail(f"unmodelled workflow command: {line}")
    return runner, ran


def producer_roundtrip(tmp, text, python):
    runner, ran = workflow_stage(tmp, text, python)
    tools = [t for t, _ in ran]
    # The staging CLI, the producer and the hub verifier all ran, in that order.
    assert tools == [
        "tools/check_release_dist.py",
        "tools/stage_candidate.py",
        "tools/marketplace_stage.py",
        "tools/vendor/marketplace_v2.py",
    ], f"workflow tools ran: {tools}"
    verdict = json.loads(ran[-1][1])
    staged = runner / "candidate"
    payload = (staged / "payload.v2.json").read_bytes()
    assert verdict == dict(
        ok=True,
        payload_sha256=sha(payload),
        verifier_sha256=marketplace_stage.VERIFIER_SHA256,
        rows={
            k: sha(v2.encode(v)) for k, v in sorted(v2.decode(payload)["rows"].items())
        },
    )
    # Per-row closures were resolved for each row's own platform, not the runner's.
    p = v2.decode(payload)
    for row, spec in p["rows"].items():
        assert {n for n in spec["files"] if not n.startswith("kapa_")} == set(
            CLOSURES[row]
        )
        assert spec["host"] == dict(
            os=row.split("-")[0],
            arch="x86_64",
            client="claude-code",
            client_version="2.1.0",
            python="3.12",
        )
    assert p["baseline_sha256"] is None and set(p["pins"]) == set(v2.REPOS)
    # upload-artifact -> protected approval -> MCP production gate (attach only, never publish).
    api = APIs(tmp)
    api.responses["commits/" + fx.TAG] = {"sha": fx.COMMIT}
    archive = fx.zip_dir(staged)
    c = dict(
        api.artifact(5, 10, sc.WF, "candidate", archive),
        repo=pc.REPO,
        tag=fx.TAG,
        workflow=sc.WF,
    )
    shutil.copytree(
        staged, tmp / "candidate"
    )  # approval() binds against the same staged bytes
    a = approval(api, c, payload)
    invoke(api, a, "attach")
    assert not api.pypi and api.release["draft"] is True
    record = api.assets["promotion.v2.json"]
    bound = v2.binding(payload, c, a["package_sha256"], staged / "B")
    for row in p["rows"]:
        v2.serve(record, sha(record), bound, row)
    return api


@pytest.fixture
def first_set(monkeypatch):
    # Candidate-only first production set, in-process too (the copied CLI is rewritten the same way).
    monkeypatch.setattr(sc, "BASELINE", None)


@pytest.mark.usefixtures("first_set")
def test_workflow_producer_roundtrip(tmp_path, pip_python):
    producer_roundtrip(tmp_path, WORKFLOW.read_text("utf8"), pip_python)


@pytest.mark.parametrize(
    "removed,failure",
    [
        (
            PRODUCER,
            r"tools/vendor/marketplace_v2\.py failed",
        ),  # no payload.v2.json for the verifier
        (
            VERIFIER,
            r"workflow tools ran: \[.*'tools/marketplace_stage\.py'\]\n",
        ),  # verifier never ran on the staged bytes
    ],
)
@pytest.mark.usefixtures("first_set")
def test_workflow_producer_roundtrip_mutation(tmp_path, pip_python, removed, failure):
    text = WORKFLOW.read_text("utf8")
    mutated = "\n".join(
        line for line in text.splitlines() if not line.strip().startswith(removed)
    )
    assert mutated != text
    # Dropping the producer (or the verifier) invocation from the workflow must break the round trip.
    with pytest.raises(AssertionError, match=failure):
        producer_roundtrip(tmp_path, mutated, pip_python)


# ---- MCP gate rejections on the live (in-memory) handoff ----


def edited(api, a, edit):
    """Re-issue the protected approval over U4 evidence changed by `edit`."""
    payload = (api.tmp / "candidate" / "payload.v2.json").read_bytes()
    return approval(api, a["candidate"], payload, edit=edit)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("missing row", "required reports"),
        ("swapped row", "report provenance"),
        ("other candidate", "report provenance"),
        ("other assets", "observed closure"),
        ("boolean bootstrap only", "launch fields"),
        ("unsubstituted argv", "host substitution"),
    ],
)
def test_no_publication_after_substitution(candidate, case, reason):
    api, a = candidate

    def edit(reports):
        win, lin = reports["windows-x86-64"], reports["linux-x86-64"]
        if case == "missing row":
            reports.pop("windows-x86-64")
        if case == "swapped row":
            reports["windows-x86-64"] = lin
        if case == "other candidate":
            lin["binding"] = dict(
                lin["binding"],
                candidate=dict(lin["binding"]["candidate"], artifact_id=777),
            )
        if case == "other assets":
            lin["assets"] = win["assets"]
        if case == "boolean bootstrap only":
            lin["launch"] = {"contained_bootstrap": True}
        if case == "unsubstituted argv":
            lin["launch"]["observed_argv"][3] = v2.ENTRY

    b = edited(api, a, edit)
    if case == "missing row":
        b["report_digests"] = {
            k: v for k, v in b["report_digests"].items() if k != "windows-x86-64"
        }
    with pytest.raises(ValueError, match=reason):
        invoke(api, b, "attach")
    assert not api.assets and not api.pypi


def test_bootstrap_requires_plugin_root_argv(candidate):
    api, a = candidate

    def edit(reports):
        launch = reports["linux-x86-64"]["launch"]
        launch["declared_args"] = [
            "-I",
            "-B",
            launch["entry_realpath"],
        ]  # no ${CLAUDE_PLUGIN_ROOT}

    with pytest.raises(ValueError, match="plugin root argv"):
        invoke(api, edited(api, a, edit), "attach")
    assert not api.assets


def test_baseline_comes_from_protected_state(candidate):
    api, a = candidate
    # The candidate's baseline claim must equal the protected stable.lock digest in the approval.
    other = sha(b"another stable.lock") if a["stable_sha256"] is None else None
    with pytest.raises(ValueError, match="protected baseline"):
        invoke(
            api,
            dict(a, stable_sha256=other, sequence=1 if other is None else 2),
            "attach",
        )
    assert not api.assets


def test_package_change_rejected(candidate):
    api, a = candidate
    # Reports were bound to the tested package; a different package digest cannot be promoted.
    with pytest.raises(ValueError, match="report provenance"):
        invoke(api, dict(a, package_sha256=sha(b"changed package")), "attach")
    assert not api.assets


def restage(api, a, change):
    """Rebuild the candidate artifact after `change(staged_dir)`; returns the new approval."""
    staged = api.tmp / "candidate"
    change(staged)
    archive = fx.zip_dir(staged)
    c = dict(
        api.artifact(5, 10, sc.WF, "candidate", archive),
        repo=pc.REPO,
        tag=fx.TAG,
        workflow=sc.WF,
    )
    return c, staged


def payload_edit(staged, edit):
    p = v2.decode((staged / "payload.v2.json").read_bytes())
    edit(p)
    (staged / "payload.v2.json").write_bytes(v2.encode(p))


@pytest.mark.parametrize(
    "case,reason",
    [
        ("orphan asset", "orphan file"),
        ("unrequired wheel", "unrequired wheel"),
        ("missing dependency", "missing dependency"),
        ("unsupported platform", "unsupported host"),
        ("substituted bytes", "asset bytes"),
    ],
)
def test_mcp_gate_rejects_bad_staging(candidate, case, reason):
    api, a = candidate

    def change(staged):
        win = "windows-x86-64"
        if case == "orphan asset":
            extra = staged / "B" / "orphan.whl"
            extra.write_bytes(b"x")
            payload_edit(
                staged,
                lambda p: p["files"].update(
                    {
                        "orphan.whl": dict(
                            size=1,
                            sha256=sha(b"x"),
                            url=p["files"][p["wheel"]]["url"].replace(
                                p["wheel"], "orphan.whl"
                            ),
                        )
                    }
                ),
            )
        if case == "unrequired wheel":
            extra = fx.wheel(staged / "B", "epsilon", "1.0", "py3-none-any")

            def add(p):
                p["files"][extra.name] = dict(
                    size=extra.stat().st_size,
                    sha256=sha(extra.read_bytes()),
                    url=p["files"][p["wheel"]]["url"].replace(p["wheel"], extra.name),
                )
                p["rows"]["linux-x86-64"]["files"] = sorted(
                    {*p["rows"]["linux-x86-64"]["files"], extra.name}
                )

            payload_edit(staged, add)
        if case == "missing dependency":  # alpha[x] needs delta
            payload_edit(
                staged,
                lambda p: p["rows"]["linux-x86-64"]["files"].remove(
                    "delta-4.0-py3-none-any.whl"
                ),
            )
        if case == "unsupported platform":
            payload_edit(staged, lambda p: p["rows"][win]["host"].update(arch="arm64"))
        if case == "substituted bytes":
            (staged / "B" / "delta-4.0-py3-none-any.whl").write_bytes(b"substituted")

    c, staged = restage(api, a, change)
    with pytest.raises(ValueError, match=reason):
        v2.binding(
            (staged / "payload.v2.json").read_bytes(),
            c,
            a["package_sha256"],
            staged / "B",
        )
    # The same staging bytes never reach a release through the MCP gate either.
    with pytest.raises(ValueError):
        invoke(api, dict(a, candidate=c), "attach")
    assert not api.assets and not api.pypi


def test_wheel_platform_rejects_foreign_tag(tmp_path):
    staged = fx.staged_candidate(tmp_path)
    # A Windows-only CPython wheel listed in the Linux row.
    payload_edit(
        staged,
        lambda p: p["rows"]["linux-x86-64"]["files"].__setitem__(
            slice(None),
            sorted(
                {
                    *p["rows"]["linux-x86-64"]["files"],
                    "gamma-3.0-cp312-cp312-win_amd64.whl",
                }
                - {"gamma-3.0-cp312-cp312-manylinux_2_28_x86_64.whl"}
            ),
        ),
    )
    with pytest.raises(ValueError, match="wheel platform"):
        v2.verify_assets((staged / "payload.v2.json").read_bytes(), staged / "B")


# ---- U4: single use and separate authority ----


def u4_setup(api, a, run=20, attempt=1, expires=100, package=b"package"):
    payload = (api.tmp / "candidate" / "payload.v2.json").read_bytes()
    bound = v2.binding(
        payload, a["candidate"], sha(package), api.tmp / "candidate" / "B"
    )
    grant = v2.encode(
        dict(
            schema=2,
            audience="kapa-u4",
            binding=bound,
            run=run,
            attempt=attempt,
            expires=expires,
        )
    )
    with ZipFile(api.tmp / "auth.zip", "w") as z:
        z.writestr("authorization.json", grant)
    issuer = api.artifact(
        7,
        12,
        ".github/workflows/authorize-u4.yml",
        "authorization",
        (api.tmp / "auth.zip").read_bytes(),
    )
    return (
        grant,
        bound,
        dict(candidate=a["candidate"], issuer=issuer, authorization_sha256=sha(grant)),
    )


def test_u4_approval_single_use_across_dirs(candidate):
    api, a = candidate
    grant, bound, protected = u4_setup(api, a)
    ledger_dir = api.tmp / "u4-ledger"
    ledger_dir.mkdir()
    ledger = v2.DirectoryLedger(ledger_dir)
    calls = []

    def trial(row, assets, installed, b):
        assert (
            installed == b"package"
            and b == bound
            and (assets / "payload.v2.json").exists() is False
        )
        calls.append(row)
        return row

    first = api.tmp / "trial-1"
    first.mkdir()
    assert rehearse(
        api, protected, 20, 1, first, b"package", trial, ledger, now=90
    ) == {r: r for r in bound["rows"]}
    assert (
        sorted(calls) == sorted(bound["rows"]) and not (first / "stable.lock").exists()
    )
    # A fresh trial directory, the same run/attempt: the durable claim refuses it before any trial.
    second = api.tmp / "trial-2"
    second.mkdir()
    with pytest.raises(ValueError, match="approval already used"):
        rehearse(api, protected, 20, 1, second, b"package", trial, ledger, now=91)
    # Another attempt cannot reuse it either; nor can a changed package.
    third = api.tmp / "trial-3"
    third.mkdir()
    with pytest.raises(ValueError, match="expired or wrong rehearsal"):
        rehearse(
            api,
            protected,
            20,
            2,
            third,
            b"package",
            trial,
            v2.DirectoryLedger(ledger_dir),
            now=91,
        )
    fourth = api.tmp / "trial-4"
    fourth.mkdir()
    with pytest.raises(ValueError, match="staging scope"):
        rehearse(api, protected, 20, 1, fourth, b"substituted", trial, ledger, now=91)
    assert len(calls) == len(bound["rows"])
    # The U4 grant is never a production authority.
    with pytest.raises(ValueError, match="setup_required"):
        v2.serve(grant, sha(grant), bound, "linux-x86-64")


def test_u4_approval_single_use_concurrent(candidate):
    api, a = candidate
    _, bound, protected = u4_setup(api, a)
    ledger_dir = api.tmp / "u4-ledger"
    ledger_dir.mkdir()
    barrier = threading.Barrier(4)
    outcomes = []

    def attempt(i):
        d = api.tmp / f"concurrent-{i}"
        d.mkdir()
        try:
            barrier.wait()
            rehearse(
                api,
                protected,
                20,
                1,
                d,
                b"package",
                lambda *args: None,
                v2.DirectoryLedger(ledger_dir),
                now=90,
            )
            outcomes.append("ok")
        except ValueError as error:
            outcomes.append(str(error))

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["approval already used"] * 3 + ["ok"]


def test_u4_ledger_must_outlive_trial_directory(candidate):
    api, a = candidate
    _, _, protected = u4_setup(api, a)
    d = api.tmp / "trial"
    (d / "ledger").mkdir(parents=True)
    with pytest.raises(ValueError, match="ledger inside trial directory"):
        rehearse(
            api,
            protected,
            20,
            1,
            d,
            b"package",
            lambda *args: None,
            v2.DirectoryLedger(d / "ledger"),
            now=90,
        )


def test_publication_switch_is_on_in_code_and_still_gated(candidate, monkeypatch):
    # Switched on in a reviewed PR after the merged hub/MCP/U4 SHA combination was re-verified,
    # so the tagged commit itself can publish. A literal constant: no environment or flag override.
    tree = ast.parse((ROOT / "tools/promote_candidate.py").read_text("utf8"))
    assigned = [
        n.value.value
        for n in tree.body
        if isinstance(n, ast.Assign) and [t.id for t in n.targets] == ["V2_PUBLICATION"]
    ]
    assert assigned == [True] and pc.V2_PUBLICATION is True
    api, a = candidate
    # Publish now passes the switch, but without valid protected inputs it is still refused
    # before any distribution reaches the PyPI job.
    with pytest.raises((KeyError, TypeError)):
        pc.promote(api, api, {}, api.tmp / "empty", fx.TAG, "publish")
    refusals = [
        ("protected candidate tag", lambda x: x["candidate"].update(tag="main")),
        ("U4 evidence digest", lambda x: x.update(evidence_sha256="0" * 64)),
        ("unverified U4 closure", lambda x: x.update(payload_sha256="0" * 64)),
        ("immutable release required", lambda x: None),  # the Release is still a draft
    ]
    for i, (reason, edit) in enumerate(refusals):
        bad = json.loads(json.dumps(a))
        edit(bad)
        folder = api.tmp / f"refused-{i}"
        folder.mkdir()
        with pytest.raises(ValueError, match=reason):
            pc.promote(api, api, bad, folder, fx.TAG, "publish")
    api.release.update(draft=False, immutable=False)
    folder = api.tmp / "refused-mutable"
    folder.mkdir()
    with pytest.raises(ValueError, match="immutable release required"):
        pc.promote(api, api, a, folder, fx.TAG, "publish")
    assert not api.pypi and not api.assets
    # The switch remains the single code-level stop: turned off, publish stops before any API call.
    monkeypatch.setattr(pc, "V2_PUBLICATION", False)
    with pytest.raises(ValueError, match="v2 publication disabled"):
        pc.promote(None, None, {}, None, fx.TAG, "publish")


# ---- Protected stable record: sequence high-water, monotone withdrawals, rollback ----


def rebaseline(api, a, record, rid=8, **protected):
    """Make `record` the current production set (published on stable Release `rid`), restage the
    candidate with its digest as baseline, and re-issue the protected approval."""
    api.protect(record, rid)
    c, staged = restage(
        api,
        a,
        lambda s: payload_edit(s, lambda p: p.update(baseline_sha256=sha(record))),
    )
    return approval(
        api,
        c,
        (staged / "payload.v2.json").read_bytes(),
        stable_release=rid,
        **protected,
    )


def chain():
    """X v0.1.0 (1) -> Y v0.2.0 (2) -> rollback Z = v0.1.0 again (3) withdrawing 2."""
    x = fx.production_record("v0.1.0", 1)
    y = fx.production_record("v0.2.0", 2, (), x)
    z = fx.production_record("v0.1.0", 3, [2], y)
    return dict(X=x, Y=y, Z=z, newer=fx.production_record("v0.4.0", 1))


def attached_record(api):
    return v2.decode(api.assets["promotion.v2.json"])


@pytest.mark.parametrize("candidate", [None], indirect=True)
@pytest.mark.parametrize(
    "stable,sequence,withdrawn,reason",
    [
        ("Y", 2, [], "sequence high-water"),  # reused sequence
        ("Z", 2, [], "sequence high-water"),  # lower than the protected record
        ("Z", 4, [], "withdrawal monotone"),  # drops Z's withdrawal of 2
        ("Z", 4, [1], "withdrawal monotone"),  # replaces it with another
        (
            "newer",
            2,
            [],
            "rollback withdrawal",
        ),  # v0.3.0 below stable v0.4.0 without withdrawing 1
    ],
)
def test_mcp_gate_rejects_unsafe_publication(
    candidate, stable, sequence, withdrawn, reason
):
    api, a = candidate
    b = rebaseline(api, a, chain()[stable], sequence=sequence, withdrawn=withdrawn)
    with pytest.raises(ValueError, match=reason):
        invoke(api, b, "attach")
    assert not api.assets and not api.pypi


@pytest.mark.parametrize("candidate", [None], indirect=True)
@pytest.mark.parametrize(
    "stable,sequence,withdrawn",
    [("Y", 3, []), ("Z", 4, [2]), ("Z", 9, [2, 3]), ("newer", 2, [1])],
)
def test_mcp_gate_accepts_high_water_publication(
    candidate, stable, sequence, withdrawn
):
    api, a = candidate
    record = chain()[stable]
    b = rebaseline(api, a, record, sequence=sequence, withdrawn=withdrawn)
    invoke(api, b, "attach")
    p = attached_record(api)
    assert (p["sequence"], p["withdrawn_sequences"], p["baseline_sha256"]) == (
        sequence,
        withdrawn,
        sha(record),
    )


@pytest.mark.parametrize("candidate", [None], indirect=True)
@pytest.mark.parametrize(
    "case,reason",
    [
        (
            "other record",
            "stable record asset",
        ),  # Release holds a record whose digest is not the approval's
        (
            "substituted bytes",
            "stable record digest",
        ),  # asset metadata claims the digest, downloaded bytes differ
        ("no stable release", "stable release id"),
        ("candidate release", "stable release id"),
        ("draft stable release", "protected stable release"),
        ("mutable stable release", "protected stable release"),
    ],
)
def test_stable_record_must_match_approval(candidate, case, reason):
    api, a = candidate
    records = chain()
    b = rebaseline(api, a, records["Y"])
    stable = api.responses["releases/8"]
    if case == "other record":
        api.protect(records["Z"], 8)
    if case == "substituted bytes":
        api.published[81] = records["Z"]
    if case == "no stable release":
        b["stable_release_id"] = None
    if case == "candidate release":
        b["stable_release_id"] = b["release_id"]
    if case == "draft stable release":
        stable["draft"] = True
    if case == "mutable stable release":
        stable["immutable"] = False
    with pytest.raises(ValueError, match=reason):
        invoke(api, b, "attach")
    assert not api.assets and not api.pypi


@pytest.mark.parametrize("candidate", [None], indirect=True)
def test_real_record_chain(candidate):
    """First set -> published promotion.v2.json becomes the protected record of the next promotion."""
    api, a = candidate
    invoke(api, a, "attach")
    api.release.update(draft=False, immutable=True)
    invoke(api, a, "publish")
    first = api.assets["promotion.v2.json"]
    assert v2.decode(first)["sequence"] == 1 and len(api.pypi) == 1
    # The published Release is now the stable one; the next set goes to a fresh draft.
    api.release = dict(id=9, tag_name=fx.TAG, draft=True, immutable=False, assets=[])
    api.responses["releases/9"] = api.release
    api.assets = {}
    for sequence, withdrawn, reason in (
        (1, [], "promotion baseline"),
        (2, [2], "promotion sequence"),
    ):
        b = rebaseline(api, a, first, rid=7, sequence=sequence, withdrawn=withdrawn)
        (api.tmp / f"bad-{sequence}").mkdir()
        with pytest.raises(ValueError, match=reason):
            pc.promote(api, api, b, api.tmp / f"bad-{sequence}", fx.TAG, "attach")
    assert not api.assets
    b = rebaseline(api, a, first, rid=7)
    (api.tmp / "second").mkdir()
    pc.promote(api, api, b, api.tmp / "second", fx.TAG, "attach")
    second = api.assets["promotion.v2.json"]
    p = v2.decode(second)
    assert (p["sequence"], p["withdrawn_sequences"], p["baseline_sha256"]) == (
        2,
        [],
        sha(first),
    )
    for row in p["binding"]["rows"]:
        v2.serve(second, sha(second), p["binding"], row)
