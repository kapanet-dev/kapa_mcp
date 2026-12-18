# SPDX-License-Identifier: AGPL-3.0-only
"""No-publish integration: real ZIP/hashes/venv, in-memory GitHub and PyPI boundaries."""

import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import promote_candidate as pc  # noqa: E402 - requires the tools path above
import stage_candidate as sc  # noqa: E402 - requires the tools path above
from marketplace_fixture import (  # noqa: E402 - requires the tools path above
    CLOSURES,
    VERSIONS,
    production_record,
    reports,
    staged_candidate,
    v2,
    zip_dir,
)


def sha(b):
    return hashlib.sha256(b).hexdigest()


class APIs:
    def __init__(self, tmp):
        self.tmp = tmp
        self.responses = {}
        self.archives = {}
        self.pypi = []
        self.assets = {}
        self.published = {}
        self.release = dict(
            id=9, tag_name="v0.3.0", draft=True, immutable=False, assets=[]
        )
        self.responses["releases/9"] = self.release

    def get(self, path):
        return self.responses[path]

    def download(self, aid, path):
        path.write_bytes(self.archives[aid])

    def asset(self, aid, path):
        with path.open("xb") as f:
            f.write(self.published[aid])

    def protect(self, record, rid=8, tag=None):
        """Publish `record` as promotion.v2.json of the immutable stable Release `rid` (protected state)."""
        tag = tag or v2.decode(record)["binding"]["candidate"]["tag"]
        aid = rid * 10 + 1
        self.published[aid] = record
        self.responses[f"releases/{rid}"] = dict(
            id=rid,
            tag_name=tag,
            draft=False,
            immutable=True,
            assets=[
                dict(
                    id=aid,
                    name="promotion.v2.json",
                    size=len(record),
                    digest="sha256:" + sha(record),
                    state="uploaded",
                )
            ],
        )
        return rid

    def attach(self, tag, path):
        assert (
            self.release["draft"]
            and tag == self.release["tag_name"]
            and path.name not in self.assets
        )
        b = path.read_bytes()
        self.assets[path.name] = b
        self.release["assets"].append(
            dict(
                name=path.name, size=len(b), digest="sha256:" + sha(b), state="uploaded"
            )
        )

    def submit(self, wheel, name):
        self.pypi.append((name, wheel.read_bytes()))

    def artifact(self, id, run, path, prefix, raw):
        self.archives[id] = raw
        self.responses[f"actions/runs/{run}/attempts/1"] = dict(
            id=run,
            run_attempt=1,
            repository={"full_name": pc.REPO},
            path=path,
            event="workflow_dispatch",
            status="completed",
            conclusion="success",
            head_sha="a" * 40,
            head_branch="v0.3.0",
        )
        self.responses[f"actions/artifacts/{id}"] = dict(
            id=id,
            workflow_run=dict(id=run, head_sha="a" * 40),
            expired=False,
            name=f"{prefix}-{run}-1",
            digest="sha256:" + sha(raw),
        )
        return dict(
            commit="a" * 40,
            run=run,
            attempt=1,
            artifact_id=id,
            artifact_sha256=sha(raw),
        )


def approval(
    api,
    c,
    payload,
    package=b"package",
    edit=None,
    sequence=None,
    withdrawn=(),
    stable_release=8,
):
    """Protected inputs: approval values come from the reviewer, never from the candidate."""
    stable = v2.decode(payload)[
        "baseline_sha256"
    ]  # the protected stable.lock digest the payload was produced with
    if sequence is None:
        sequence = (
            1
            if stable is None
            else v2.decode(api.published[stable_release * 10 + 1])["sequence"] + 1
        )
    bound = v2.binding(payload, c, sha(package), api.tmp / "candidate" / "B")
    found = reports(payload, bound)
    if edit:
        edit(found)
    e = v2.encode(dict(reports=found))
    with ZipFile(api.tmp / "proof.zip", "w") as z:
        z.writestr("evidence.json", e)
    u = api.artifact(
        6,
        11,
        ".github/workflows/update-u4.yml",
        "u4",
        (api.tmp / "proof.zip").read_bytes(),
    )
    return dict(
        sequence=sequence,
        withdrawn_sequences=list(withdrawn),
        stable_sha256=stable,
        stable_release_id=None if stable is None else stable_release,
        candidate=c,
        u4=u,
        required_rows=bound["rows"],
        package_sha256=sha(package),
        payload_sha256=sha(payload),
        report_digests={k: sha(v2.encode(v)) for k, v in found.items()},
        release_id=9,
        evidence_sha256=sha(e),
    )


@pytest.fixture(
    name="candidate",
    params=[
        None,
        dict(
            version=VERSIONS["A"],
            commit="b" * 40,
            wheel="https://example.invalid/w.whl",
            sha256="c" * 64,
        ),
    ],
    ids=["candidate-only", "with-baseline"],
)
def candidate(tmp_path, request, monkeypatch):
    # Slot A exists only once a previous release on the current layout is configured.
    monkeypatch.setattr(sc, "BASELINE", request.param)
    # Contract v2 publication is on in code; these in-memory runs exercise the real switch.
    api = APIs(tmp_path)
    tag = "v0.3.0"
    api.responses["commits/" + tag] = {"sha": "a" * 40}
    # With a baseline release there is also a current production set: the earlier release's
    # protected promotion.v2.json (sequence 1), whose digest is stable.lock.
    record = None if request.param is None else production_record("v" + VERSIONS["A"])
    if record:
        api.protect(record)
    staged = staged_candidate(tmp_path, sc.slots(), stable=record and sha(record))
    archive = tmp_path / "candidate.zip"
    archive.write_bytes(zip_dir(staged))
    c = dict(
        api.artifact(5, 10, sc.WF, "candidate", archive.read_bytes()),
        repo=pc.REPO,
        tag=tag,
        workflow=sc.WF,
    )
    return api, approval(api, c, (staged / "payload.v2.json").read_bytes())


def invoke(api, a, mode, fn=pc.promote):
    folder = api.tmp / mode
    folder.mkdir()
    fn(api, api, a, folder, "v0.3.0", mode)


def test_no_publish_integration(candidate):
    api, a = candidate
    invoke(api, a, "attach")
    assert not api.pypi
    api.release.update(draft=False, immutable=True)
    invoke(api, a, "publish")
    name, raw = api.pypi[0]
    assert raw == api.assets["B-" + name] and len(api.pypi) == 1


@pytest.mark.parametrize(
    "key,reason",
    [
        ("run", "attempt"),
        ("owner", "unowned"),
        ("proof", "evidence digest"),
        ("member", "staging contents"),
        ("url", "destination"),
    ],
)
def test_negative(candidate, key, reason):
    api, a = candidate
    if key == "run":
        api.responses["actions/runs/11/attempts/1"]["conclusion"] = "skipped"
    elif key == "owner":
        api.responses["actions/artifacts/5"]["workflow_run"]["id"] = 11
    elif key == "proof":
        a["evidence_sha256"] = "0" * 64
    else:
        import io

        with (
            ZipFile(io.BytesIO(api.archives[5])) as src,
            ZipFile(api.tmp / "bad.zip", "w") as dst,
        ):
            for name in src.namelist():
                b = src.read(name)
                if key == "url" and name == "closures.json":
                    b = b.replace(b"github.com", b"unsafe.net")
                dst.writestr(name, b)
            if key == "member":
                dst.writestr("extra", b"x")
        p = api.tmp / "bad.zip"
        actual = dict(a["candidate"], artifact_sha256=sc.digest(p))
        with pytest.raises(ValueError, match=reason):
            pc.handoff(actual, actual, p, api.tmp / "badexport")
        return
    with pytest.raises(ValueError, match=reason):
        invoke(api, a, "attach")
    assert not api.assets and not api.pypi


def attach_into(api, a, folder):
    folder = api.tmp / folder
    folder.mkdir()
    pc.promote(api, api, a, folder, "v0.3.0", "attach")


def test_partial_attach_resumes_without_duplicates(candidate, monkeypatch):
    """A run stopped after some uploads is rerun in a fresh work directory: only missing assets go up."""
    api, a = candidate
    calls = []
    real = api.attach

    def interrupted(tag, path):
        if len(calls) == 2:
            raise KeyboardInterrupt("simulated stop mid-attach")
        calls.append(path.name)
        real(tag, path)

    monkeypatch.setattr(api, "attach", interrupted)
    with pytest.raises(KeyboardInterrupt):
        attach_into(api, a, "first")
    first = list(calls)
    assert len(first) == 2 and set(api.assets) == set(first)
    monkeypatch.setattr(
        api, "attach", lambda tag, path: (calls.append(path.name), real(tag, path))
    )
    attach_into(api, a, "second")
    expected = sorted(p.name for p in (api.tmp / "second" / "release-files").iterdir())
    assert sorted(calls) == expected and len(calls) == len(
        set(calls)
    )  # every asset uploaded exactly once
    calls.clear()
    attach_into(api, a, "third")
    assert not calls  # complete attach: rerun is a no-op
    api.release.update(draft=False, immutable=True)
    invoke(api, a, "publish")
    assert len(api.pypi) == 1


@pytest.mark.parametrize(
    "field,value", [("digest", "sha256:" + "0" * 64), ("size", 1), ("state", "starter")]
)
def test_attach_refuses_differing_existing_asset(candidate, field, value):
    api, a = candidate
    attach_into(api, a, "first")
    victim = api.release["assets"][1]
    victim[field] = value
    # Simulate a partial earlier attach that left only this (now differing) asset.
    keep = victim["name"]
    api.release["assets"][:] = [victim]
    api.assets = {keep: api.assets[keep]}
    with pytest.raises(ValueError, match="existing release asset differs"):
        attach_into(api, a, "second")
    assert list(api.assets) == [keep] and not api.pypi  # stopped before any upload


def test_attach_still_requires_draft(candidate):
    api, a = candidate
    api.release.update(draft=False, immutable=True)
    with pytest.raises(ValueError, match="attach requires draft"):
        invoke(api, a, "attach")
    assert not api.assets


def test_real_offline_installs(candidate, monkeypatch):
    api, _ = candidate
    staged = api.tmp / "staged"
    staged.mkdir()
    with ZipFile(api.tmp / "candidate.zip") as z:
        z.extractall(staged)
    tools = api.tmp / "fixture-tools"
    tools.mkdir()
    log = api.tmp / "results"
    # Only the host probe is synthetic: dry_run creates a real venv per slot, installs only
    # this runner's row closure via pip --no-index, clones the three real bundles at their
    # pins and, with a baseline, reopens A's module.
    (tools / "stage_probe.py").write_text(
        f'import kapa_mcp, alpha, gamma\nwith open({str(log)!r},"a") as f: print(kapa_mcp.__version__,file=f)\n'
    )
    monkeypatch.setattr(sc, "ROOT", api.tmp)
    tools.rename(api.tmp / "tools")
    sc.dry_run(staged, api.tmp / "trial")
    assert log.read_text().splitlines() == [
        VERSIONS[slot] for slot in sc.rehearsal_order()
    ]
    installed = {p.name for p in (api.tmp / "trial" / "B" / "verified").iterdir()}
    assert {n for n in installed if not n.startswith(("kapa_mcp", "kapa_"))} == set(
        CLOSURES[sc.row_id(sc.runner_row())]
    )


@pytest.mark.parametrize(
    "func,args,reason",
    [
        (sc.check_head, ("a" * 40, "b" * 40), "installed revision"),
        (
            sc.check_lock,
            ({"commit": "other", "vendor": {"commit": "ok"}}, "ok"),
            "knowledge skills pin",
        ),
        (
            sc.check_lock,
            ({"commit": "ok", "vendor": {"commit": "other"}}, "ok"),
            "knowledge skills pin",
        ),
        (sc.check_vendor, (b"X", sha(b"Y")), "vendor bytes"),
    ],
)
def test_stage_snapshot_gates(func, args, reason):
    with pytest.raises(ValueError, match=reason):
        func(*args)


def staging_policy(text):
    # Restricted to this workflow's pinned, block-style job/step contract.
    sc.need("id-token:" not in text and "write" not in text, "staging privileges")
    sc.need(
        all(
            __import__("re").fullmatch(
                r"[\w./-]+@[a-f0-9]{40}", line.split("uses: ")[1].split()[0]
            )
            for line in text.splitlines()
            if "uses: " in line
        ),
        "unpinned action",
    )
    sc.need(
        "github.ref_type == 'tag' && startsWith(github.ref_name, 'v')" in text,
        "tag guard",
    )


@pytest.mark.parametrize(
    "old,new,reason",
    [
        ("contents: read", "id-token: write", "privileges"),
        (
            "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            "actions/checkout@main",
            "unpinned action",
        ),
        ("github.ref_type == 'tag'", "true", "tag guard"),
    ],
)
def test_staging_policy(old, new, reason):
    text = (ROOT / ".github/workflows/candidate-stage.yml").read_text("utf8")
    staging_policy(text)
    with pytest.raises(ValueError, match=reason):
        staging_policy(text.replace(old, new))
