# SPDX-License-Identifier: AGPL-3.0-only
"""U4 host trial (tools/u4_host.py): protected inputs, remote single-use claim, package binding,
real-host step checks against a modelled CLI, offline slot recovery and hub-checked evidence.

The modelled CLIs reproduce the behaviour recorded with Claude Code 2.1.341 and Codex 0.175.0
in clean homes (kapa_skills packaging/README.md); the real hosts run in update-u4.yml.
"""

import json
import re
from pathlib import Path
import shutil
import threading

import pytest

import marketplace_fixture as fx
from marketplace_fixture import v2
from test_marketplace_roundtrip import u4_setup
from test_promotion import APIs, candidate as _candidate, pc, sc, sha  # noqa: F401  (fixture)
import u4_host as uh

PROTECTED = "u4_host protected inputs"


def make_skills(root, version, runtime=None, extra=None):
    """A kapa_skills checkout shaped like tools/plugin_catalogs.py output (both packages + lock)."""
    root = Path(root)
    rt = {"schema": 1, "release": None, "payload_sha256": None, **(runtime or {})}
    claude = {
        ".claude-plugin/plugin.json": json.dumps(dict(name="kapa", version=version)),
        ".mcp.json": json.dumps(
            {
                "mcpServers": {
                    "kapa": {
                        "command": "${user_config.python}",
                        "args": ["-I", "-B", v2.ENTRY],
                    }
                }
            }
        ),
        "entry.py": "# bootstrap\n",
        "runtime.json": json.dumps(rt),
        "skills/kapa-reader/SKILL.md": f"---\nname: kapa-reader\n---\n{version}\n",
    }
    codex = {
        ".codex-plugin/plugin.json": json.dumps(dict(name="kapa", version=version)),
        "skills/kapa-reader/SKILL.md": claude["skills/kapa-reader/SKILL.md"],
        **(extra or {}),
    }
    packages = {}
    for key, base, files in (
        (uh.CLAUDE_KEY, "plugins/kapa", claude),
        (uh.CODEX_KEY, "plugins/kapa-skills", codex),
    ):
        for rel, text in files.items():
            (root / base / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / base / rel).write_bytes(text.encode())
        digests = uh.tree(root / base)
        packages[key] = dict(
            name="kapa",
            version=version,
            root=base,
            files=digests,
            sha256=sha(v2.encode(dict(files=digests, name="kapa", version=version))),
        )
    (root / "packaging").mkdir(parents=True, exist_ok=True)
    (root / uh.LOCK).write_text(json.dumps(dict(schema=1, packages=packages)), "utf8")
    return root


def config(c, issuer=None, grant=b"", stable=None):
    return dict(
        candidate=c,
        issuer=issuer,
        authorization_sha256=sha(grant),
        skills=dict(base_ref="1" * 40, candidate_ref="2" * 40),
        stable_sha256=stable,
        claude_version="2.1.0",
        codex_version="0.175.0",
    )


def remote(api):
    """Server-side atomic ref creation (GitHub `POST git/refs` fails on an existing ref)."""
    api.refs, lock = {}, threading.Lock()

    def create_ref(ref, target):
        with lock:
            if ref in api.refs:
                return False
            api.refs[ref] = target
            return True

    api.create_ref, api.ref_target = create_ref, lambda ref: api.refs.get(ref)
    return api


def staged(api, a):
    payload = (api.tmp / "candidate" / "payload.v2.json").read_bytes()
    c = a["candidate"]
    return payload, dict(
        release={k: c[k] for k in ("repo", "tag", "commit")},
        payload_sha256=sha(payload),
    )


def pending(api, run=20, attempt=1, status="waiting"):
    api.responses[f"actions/runs/{run}/attempts/{attempt}"] = dict(
        id=run,
        run_attempt=attempt,
        repository={"full_name": pc.REPO},
        path=uh.UPDATE_WF,
        event="workflow_dispatch",
        head_sha="a" * 40,
        head_branch=fx.TAG,
        status=status,
    )


# ---- protected inputs ----
def test_protected_config_is_strict():
    good = config({}, grant=b"g")
    assert uh.protected_config(json.dumps(good)) == good
    for edit, reason in [
        (dict(skills=dict(base_ref="1" * 40, candidate_ref="1" * 40)), "skills refs"),
        (dict(stable_sha256="nope"), "protected digests"),
        (dict(codex_version="latest"), "host versions"),
        (dict(extra=1), "protected fields"),
    ]:
        with pytest.raises(ValueError, match=reason):
            uh.protected_config(json.dumps(dict(good, **edit)))


def test_package_and_runtime_pin_bind_the_checkout(tmp_path):
    skills = make_skills(
        tmp_path / "s",
        "0.1.1",
        dict(release=dict(repo="r", tag="t", commit="c"), payload_sha256="p"),
    )
    raw, entry = uh.package(skills, uh.CLAUDE_KEY)
    assert sha(raw) == entry["sha256"] and json.loads(raw)["files"] == entry["files"]
    uh.check_runtime(
        skills, dict(candidate=dict(repo="r", tag="t", commit="c"), payload_sha256="p")
    )
    with pytest.raises(ValueError, match="plugin runtime pin"):
        uh.check_runtime(
            skills,
            dict(candidate=dict(repo="r", tag="t", commit="c"), payload_sha256="other"),
        )
    (skills / "plugins/kapa/entry.py").write_text("# edited\n", "utf8")
    with pytest.raises(ValueError, match="package files"):
        uh.package(skills, uh.CLAUDE_KEY)
    (skills / "plugins/kapa/entry.py").write_text("# bootstrap\n", "utf8")
    (skills / "plugins/kapa/stray.json").write_text("{}", "utf8")
    with pytest.raises(ValueError, match="package files"):
        uh.package(skills, uh.CLAUDE_KEY)


# ---- issuer and single-use remote claim ----
def test_authorize_binds_candidate_package_and_pending_run(candidate):
    api, a = candidate
    payload, runtime = staged(api, a)
    skills = make_skills(api.tmp / "skills", "0.1.1", runtime)
    raw, _ = uh.package(skills, uh.CLAUDE_KEY)
    pending(api)
    issued = dict(candidate=a["candidate"], skills_ref="2" * 40)
    d = api.tmp / "issue"
    d.mkdir()
    grant = v2.decode(uh.authorize(api, issued, 20, 1, 60, d, skills, now=1000))
    assert grant == dict(
        schema=2,
        audience="kapa-u4",
        run=20,
        attempt=1,
        expires=1000 + 3600,
        binding=v2.binding(
            payload, a["candidate"], sha(raw), api.tmp / "candidate" / "B"
        ),
    )
    pending(api, status="completed")
    with pytest.raises(ValueError, match="pending rehearsal run"):
        d2 = api.tmp / "issue2"
        d2.mkdir()
        uh.authorize(api, issued, 20, 1, 60, d2, skills)
    pending(api)
    other = make_skills(
        api.tmp / "other", "0.1.1", dict(runtime, payload_sha256="0" * 64)
    )
    with pytest.raises(ValueError, match="plugin runtime pin"):
        d3 = api.tmp / "issue3"
        d3.mkdir()
        uh.authorize(api, issued, 20, 1, 60, d3, other)
    with pytest.raises(ValueError, match="rehearsal coordinates"):
        uh.authorize(api, issued, 20, 1, 721, api.tmp, skills)


def claim_setup(api, a):
    payload, runtime = staged(api, a)
    skills = make_skills(api.tmp / "skills", "0.1.1", runtime)
    raw, _ = uh.package(skills, uh.CLAUDE_KEY)
    grant, bound, protected = u4_setup(remote(api), a, package=raw)
    cfg = config(
        a["candidate"],
        protected["issuer"],
        grant,
        stable=v2.decode(payload)["baseline_sha256"],
    )
    return cfg, skills, bound


def test_claim_consumes_the_grant_once_across_jobs(candidate):
    api, a = candidate
    cfg, skills, bound = claim_setup(api, a)
    ledger = uh.RefLedger(api, "a" * 40)
    with pytest.raises(ValueError, match="rehearsal commit"):
        uh.claim(api, cfg, 20, 1, "b" * 40, api.tmp / "c0", skills, ledger, now=90)
    claimed = uh.claim(
        api, cfg, 20, 1, "a" * 40, api.tmp / "c1", skills, ledger, now=90
    )
    assert claimed == dict(binding=bound, run=20, attempt=1) and api.refs == {
        "refs/u4-claims/u4-20-1": "a" * 40
    }
    # Another job, directory or runner of the same attempt finds the remote claim taken.
    with pytest.raises(ValueError, match="approval already used"):
        uh.claim(
            api,
            cfg,
            20,
            1,
            "a" * 40,
            api.tmp / "c2",
            skills,
            uh.RefLedger(api, "a" * 40),
            now=91,
        )
    # Row jobs only run in the claimed attempt and only once the remote claim exists.
    uh.check_claim(api, claimed, 20, 1)
    with pytest.raises(ValueError, match="claimed attempt"):
        uh.check_claim(api, claimed, 20, 2)
    api.refs.clear()
    with pytest.raises(ValueError, match="remote claim"):
        uh.check_claim(api, claimed, 20, 1)
    with pytest.raises(ValueError, match="claim key"):
        ledger.claim("../heads/main", b"")


def test_concurrent_claims_have_one_winner(candidate):
    api, a = candidate
    cfg, skills, _ = claim_setup(api, a)
    barrier, outcomes = threading.Barrier(3), []

    def go(i):
        try:
            barrier.wait()
            uh.claim(
                api,
                cfg,
                20,
                1,
                "a" * 40,
                api.tmp / f"cc{i}",
                skills,
                uh.RefLedger(api, "a" * 40),
                now=90,
            )
            outcomes.append("ok")
        except ValueError as error:
            outcomes.append(str(error))

    threads = [threading.Thread(target=go, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["approval already used"] * 2 + ["ok"]


# ---- evidence ----
def test_evidence_requires_every_row_from_the_claimed_attempt(candidate):
    api, a = candidate
    cfg, skills, bound = claim_setup(api, a)
    payload = (api.tmp / "candidate" / "payload.v2.json").read_bytes()
    claimed = dict(binding=bound, run=20, attempt=1)
    found = fx.reports(payload, bound)
    raw, digests = uh.evidence(api, cfg, claimed, 20, 1, found, api.tmp / "e1")
    assert v2.decode(raw) == dict(reports=found) and digests == {
        k: sha(v2.encode(v)) for k, v in found.items()
    }
    with pytest.raises(ValueError, match="claimed attempt"):
        uh.evidence(api, cfg, claimed, 20, 2, found, api.tmp / "e2")
    with pytest.raises(ValueError, match="missing row report"):
        uh.evidence(
            api,
            cfg,
            claimed,
            20,
            1,
            {k: v for k, v in found.items() if k != "windows-x86-64"},
            api.tmp / "e3",
        )
    bad = json.loads(json.dumps(found))
    bad["linux-x86-64"]["checks"]["update"] = False
    (api.tmp / "e4").mkdir()
    with pytest.raises(ValueError, match="host evidence"):
        uh.evidence(api, cfg, claimed, 20, 1, bad, api.tmp / "e4")


def test_report_carries_host_substituted_launch():
    payload_rows = {
        "windows-x86-64": dict(
            host=dict(
                os="windows",
                arch="x86_64",
                client=v2.CLIENT,
                client_version="2.1.0",
                python="3.12",
            )
        )
    }
    launch = fx.launch(payload_rows["windows-x86-64"]["host"])
    record = dict(status="setup_required", launch=dict(launch, extra="ignored"))
    v2.check_launch(
        {k: record["launch"][k] for k in v2.LAUNCH_FIELDS},
        payload_rows["windows-x86-64"]["host"],
    )
    unsubstituted = dict(launch, observed_argv=[launch["python"], "-I", "-B", v2.ENTRY])
    with pytest.raises(ValueError, match="host substitution"):
        v2.check_launch(unsubstituted, payload_rows["windows-x86-64"]["host"])


def test_mcp_list_parser_on_recorded_output():
    text = (
        "Checking MCP server health…\n\nplugin:kapa:kapa: C:\\py\\python.exe -I -B C:/p/kapa/entry.py - ✔ Connected\n"
        "plugin:demo:x: https://example.com/mcp (HTTP) - ✘ Failed to connect\n"
    )
    assert uh.mcp_servers(text) == {"plugin:kapa:kapa": True, "plugin:demo:x": False}


# ---- modelled hosts (sequencing and every host check) ----
class FakeHosts:
    """Claude Code / Codex CLI behaviour recorded on real clean homes (2.1.341 / 0.175.0).

    Claude `marketplace add` declares the source in user settings `extraKnownMarketplaces`; a
    directory source re-points on the next add, a GitHub source with another ref fails
    (`declared`) until the entry is changed. `install --config` stores options in `pluginConfigs`;
    update and `uninstall --keep-data` keep them and the data directory. `checkouts` maps a
    GitHub ref to the checkout the clone would produce."""

    def __init__(self, base, servers=None, extra_data=None, checkouts=None):
        self.home, self.project = Path(base) / "home", Path(base) / "project"
        self.project.mkdir(parents=True)
        (self.home / ".claude").mkdir(parents=True)
        self.servers, self.extra_data, self.checkouts = (
            servers,
            extra_data,
            checkouts or {},
        )
        self.src = self.claude = self.codex = None
        self.calls = []

    @property
    def settings_path(self):
        return self.home / ".claude/settings.json"

    def settings(self, update=None):
        s = (
            json.loads(self.settings_path.read_text("utf8"))
            if self.settings_path.exists()
            else {}
        )
        if update:
            update(s)
            self.settings_path.write_text(json.dumps(s), "utf8")
        return s

    def claude_add(self, source):
        if "#" in source:
            repo, ref = source.split("#")
            declared, self.src = (
                dict(source="github", repo=repo, ref=ref),
                self.checkouts[ref],
            )
        else:
            declared, self.src = dict(source="directory", path=source), Path(source)
        entry = self.settings().get("extraKnownMarketplaces", {}).get(uh.MARKET)
        if (
            entry
            and entry["source"]["source"] == "github"
            and entry["source"] != declared
        ):
            raise ValueError("host command failed")  # failureCode "declared", exit 1
        self.settings(
            lambda s: s.setdefault("extraKnownMarketplaces", {}).__setitem__(
                uh.MARKET, dict(source=declared)
            )
        )
        return '{"command":"marketplace-add","outcome":"ok","marketplace":"kapanet"}'

    def lock(self, key):
        return json.loads((self.src / uh.LOCK).read_bytes())["packages"][key]

    def install(self, key, cache):
        entry = self.lock(key)
        dest = cache / entry["version"]
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(self.src / entry["root"], dest)
        return dict(version=entry["version"], path=dest)

    def run(self, *args, cwd=None):
        self.calls.append(args[:3])
        cmd = " ".join(args[:3])
        if cmd in ("claude plugin marketplace", "codex plugin marketplace"):
            if args[3] == "remove":
                self.src = self.codex = None
                return ""
            if args[0] == "claude":
                return self.claude_add(args[4])
            self.src = Path(args[4])
            return "{}"
        if args[:3] == ("claude", "plugin", "install") or args[:3] == (
            "claude",
            "plugin",
            "update",
        ):
            self.claude = self.install(
                uh.CLAUDE_KEY, self.home / ".claude/plugins/cache/kapanet/kapa"
            )
            if "--config" in args:
                key, value = args[args.index("--config") + 1].split("=", 1)
                self.settings(
                    lambda s: s.setdefault("pluginConfigs", {}).__setitem__(
                        uh.PLUGIN, dict(options={key: value})
                    )
                )
            return "{}"
        if args[:3] == ("claude", "plugin", "uninstall"):
            self.claude = None
            return "{}"
        if args[:3] == ("claude", "plugin", "list"):
            return json.dumps(
                []
                if not self.claude
                else [
                    dict(
                        id=uh.PLUGIN,
                        version=self.claude["version"],
                        installPath=str(self.claude["path"]),
                    )
                ]
            )
        if args[:3] == ("claude", "mcp", "list"):
            data = self.home / ".claude/plugins/data" / uh.DATA
            data.mkdir(parents=True, exist_ok=True)
            entry = self.claude["path"] / "entry.py"
            (data / "launch.json").write_text(
                json.dumps(
                    dict(
                        status="setup_required",
                        plugin_version=self.claude["version"],
                        launch=dict(entry_sha256=sha(entry.read_bytes())),
                    )
                ),
                "utf8",
            )
            if self.extra_data:
                (data / self.extra_data).write_text("x", "utf8")
            servers = self.servers or ["plugin:kapa:kapa"]
            return "Checking MCP server health…\n\n" + "".join(
                f"{s}: py -I -B {entry} - ✔ Connected\n" for s in servers
            )
        if args[:3] == ("codex", "plugin", "add"):
            self.codex = self.install(
                uh.CODEX_KEY, self.home / ".codex/plugins/cache/kapanet/kapa"
            )
            return json.dumps(
                dict(
                    pluginId=uh.PLUGIN,
                    version=self.codex["version"],
                    installedPath=str(self.codex["path"]),
                )
            )
        if args[:3] == ("codex", "plugin", "list"):
            return json.dumps(
                dict(
                    installed=[dict(pluginId=uh.PLUGIN, version=self.codex["version"])]
                    if self.codex
                    else []
                )
            )
        if args[:3] == ("codex", "debug", "prompt-input"):
            return '"### Available skills\\n- kapa:kapa-reader: KAPA (file: r1/kapa/skills/kapa-reader/SKILL.md)\\n"'
        if args[:3] == ("codex", "mcp", "list"):
            return "[]"
        raise AssertionError(args)


def two_checkouts(tmp):
    return {
        "base": make_skills(tmp / "base", "0.1.0"),
        "candidate": make_skills(tmp / "cand", "0.1.1"),
    }


def test_host_sequence_install_update_reinstall(tmp_path):
    skills = two_checkouts(tmp_path)
    refs = dict(base_ref="1" * 40, candidate_ref="2" * 40)
    host = FakeHosts(tmp_path / "h")
    record = uh.claude_trial(host, skills, refs, "/abs/python3.12", "path")
    assert record["plugin_version"] == "0.1.1"
    assert [
        c for c in host.calls if c[:2] == ("claude", "plugin") and c[2] != "list"
    ] == [
        ("claude", "plugin", "marketplace"),
        ("claude", "plugin", "install"),
        ("claude", "plugin", "marketplace"),
        ("claude", "plugin", "update"),
        ("claude", "plugin", "marketplace"),
        ("claude", "plugin", "uninstall"),
        ("claude", "plugin", "install"),
    ]
    assert host.claude["version"] == "0.1.0"  # pinned A reinstalled last
    codex = uh.codex_trial(FakeHosts(tmp_path / "c"), skills, refs, "path")
    assert codex == dict(
        host="codex",
        plugin=uh.PLUGIN,
        versions=["0.1.0", "0.1.1", "0.1.0"],
        skill=uh.SKILL,
        mcp_servers=0,
    )
    assert uh.sources(skills, refs, "github", "claude") == [
        "kapanet-dev/kapa_skills#" + "1" * 40,
        "kapanet-dev/kapa_skills#" + "2" * 40,
    ]
    assert uh.sources(skills, refs, "github", "codex")[1] == [
        "kapanet-dev/kapa_skills",
        "--ref",
        "2" * 40,
    ]


def github_host(tmp_path, skills, refs, name="h"):
    return FakeHosts(
        tmp_path / name,
        checkouts={
            refs["base_ref"]: skills["base"],
            refs["candidate_ref"]: skills["candidate"],
        },
    )


def test_github_sources_repoint_the_declared_marketplace(tmp_path, monkeypatch):
    """v0.3.1 U4 run 48716130080: re-adding `kapanet-dev/kapa_skills#<B>` failed with `declared`."""
    skills, refs = (
        two_checkouts(tmp_path),
        dict(base_ref="1" * 40, candidate_ref="2" * 40),
    )
    host = github_host(tmp_path, skills, refs)
    record = uh.claude_trial(host, skills, refs, "/abs/python3.12", "github")
    assert record["plugin_version"] == "0.1.1" and host.claude["version"] == "0.1.0"
    settings = host.settings()
    assert settings["extraKnownMarketplaces"] == {
        uh.MARKET: dict(source=dict(source="github", repo=uh.SKILLS_REPO, ref="1" * 40))
    }
    assert settings["pluginConfigs"] == {
        uh.PLUGIN: dict(options=dict(python="/abs/python3.12"))
    }
    monkeypatch.setattr(uh, "declare", lambda host, ref: None)  # the v0.3.1 sequence
    with pytest.raises(ValueError, match="host command failed"):
        uh.claude_trial(
            github_host(tmp_path, skills, refs, "h2"), skills, refs, "/py", "github"
        )


@pytest.mark.parametrize(
    "entry",
    [
        None,
        dict(source=dict(source="github", repo="other/repo", ref="1" * 40)),
        dict(
            source=dict(
                source="github", repo=uh.SKILLS_REPO, ref="1" * 40, sparsePaths=["x"]
            )
        ),
        dict(
            source=dict(
                source="git",
                url="https://github.com/kapanet-dev/kapa_skills.git",
                ref="1" * 40,
            )
        ),
    ],
)
def test_declare_changes_only_the_expected_entry(tmp_path, entry):
    host = FakeHosts(tmp_path / "h")
    host.settings(
        lambda s: s.update(
            extraKnownMarketplaces={} if entry is None else {uh.MARKET: entry}
        )
    )
    with pytest.raises(ValueError, match="claude marketplace declaration"):
        uh.declare(host, "2" * 40)
    good = dict(source=dict(source="github", repo=uh.SKILLS_REPO, ref="1" * 40))
    host.settings(lambda s: s.update(extraKnownMarketplaces={uh.MARKET: good}, other=1))
    uh.declare(host, "2" * 40)
    assert host.settings() == dict(
        extraKnownMarketplaces={
            uh.MARKET: dict(source=dict(good["source"], ref="2" * 40))
        },
        other=1,
    )


@pytest.mark.parametrize(
    "lose,reason",
    [("options", "claude plugin options kept"), ("data", "claude plugin data kept")],
)
def test_update_must_keep_plugin_options_and_data(tmp_path, lose, reason):
    skills, refs = (
        two_checkouts(tmp_path),
        dict(base_ref="1" * 40, candidate_ref="2" * 40),
    )
    host = github_host(tmp_path, skills, refs)
    run = host.run

    def lossy(*args, **kw):
        if args[:3] == ("claude", "plugin", "update") and lose == "options":
            host.settings(lambda s: s.pop("pluginConfigs"))
        if args[:3] == ("claude", "plugin", "uninstall") and lose == "data":
            shutil.rmtree(host.home / ".claude/plugins/data" / uh.DATA)
        return run(*args, **kw)

    host.run = lossy
    with pytest.raises(ValueError, match=reason):
        uh.claude_trial(host, skills, refs, "/py", "github")


def test_clean_home_enables_git_long_paths(tmp_path):
    host = uh.Host(tmp_path / "host")
    assert (host.home / ".gitconfig").read_text(
        "utf8"
    ) == "[core]\n\tlongpaths = true\n"
    assert host.env["HOME"] == host.env["USERPROFILE"] == str(host.home)


@pytest.mark.parametrize(
    "kw,reason",
    [
        (
            dict(servers=["plugin:kapa:kapa", "plugin:kapa:other"]),
            "exactly one plugin:kapa:kapa",
        ),
        (dict(servers=["plugin:kapa:kapa", "kapa"]), "exactly one plugin:kapa:kapa"),
        (dict(extra_data="snapshot.bundle"), "no download before consent"),
    ],
)
def test_host_rejects_extra_servers_and_early_downloads(tmp_path, kw, reason):
    with pytest.raises(ValueError, match=reason):
        uh.claude_trial(
            FakeHosts(tmp_path / "h", **kw),
            two_checkouts(tmp_path),
            dict(base_ref="1" * 40, candidate_ref="2" * 40),
            "/py",
            "path",
        )


def test_host_rejects_installed_copy_drift(tmp_path):
    skills = two_checkouts(tmp_path)
    host = FakeHosts(tmp_path / "h")
    original = host.install

    def tampered(key, cache):
        out = original(key, cache)
        (out["path"] / "entry.py").write_text("# not the approved bootstrap\n", "utf8")
        return out

    host.install = tampered
    with pytest.raises(ValueError, match="claude installed copy"):
        uh.claude_trial(
            host, skills, dict(base_ref="1" * 40, candidate_ref="2" * 40), "/py", "path"
        )
    same = {
        "base": make_skills(tmp_path / "b2", "0.1.0"),
        "candidate": make_skills(tmp_path / "c2", "0.1.0"),
    }
    with pytest.raises(ValueError, match="update changes version"):
        uh.claude_trial(
            FakeHosts(tmp_path / "h2"),
            same,
            dict(base_ref="1" * 40, candidate_ref="2" * 40),
            "/py",
            "path",
        )


def test_codex_package_with_mcp_is_rejected(tmp_path):
    skills = {
        "base": make_skills(tmp_path / "base", "0.1.0"),
        "candidate": make_skills(tmp_path / "cand", "0.1.1"),
    }
    host = FakeHosts(tmp_path / "h")
    host_run = host.run
    host.run = (
        lambda *a, **k: '[{"name":"kapa"}]'
        if a[:3] == ("codex", "mcp", "list")
        else host_run(*a, **k)
    )
    with pytest.raises(ValueError, match="codex registers no MCP server"):
        uh.codex_trial(
            host, skills, dict(base_ref="1" * 40, candidate_ref="2" * 40), "path"
        )


# ---- runtime slot: offline install from verified assets, interrupted recovery ----
def test_slot_interrupted_recovery(tmp_path):
    staged_dir = fx.staged_candidate(tmp_path)
    payload = (staged_dir / "payload.v2.json").read_bytes()
    row = sc.row_id(sc.runner_row())
    if row not in v2.decode(payload)["rows"]:
        pytest.skip(f"no synthetic closure for {row}")
    slot = tmp_path / "slot" / row
    heads = uh.slot_with_recovery(staged_dir / "B", payload, row, slot)
    assert heads == v2.decode(payload)["pins"] and (slot / "ready.json").is_file()
    assert v2.decode((slot / "ready.json").read_bytes()) == dict(
        payload_sha256=sha(payload), row=row, heads=heads
    )
    # A cut-off preparation never replaces or becomes a usable slot.
    with pytest.raises(uh.Interrupted):
        uh.prepare_slot(
            staged_dir / "B", payload, row, tmp_path / "slot2" / row, interrupt=True
        )
    assert not (tmp_path / "slot2" / row).exists()


# ---- workflow shape ----
def test_workflows_consume_once_and_isolate_authority():
    root = Path(uh.ROOT) / ".github/workflows"
    u4 = (root / "update-u4.yml").read_text("utf8")
    auth = (root / "authorize-u4.yml").read_text("utf8")
    for text in (u4, auth):
        assert "\npermissions: {}\n" in text and "pull_request" not in text
        assert all(
            "@" in line and len(line.split("@")[1].split()[0]) == 40
            for line in text.splitlines()
            if "uses: " in line
        )
    jobs = {j.split(":")[0].strip(): j for j in re.split(r"\n(?=  [a-z]+:\n)", u4)[1:]}
    claim_job = jobs["claim"]
    assert (
        set(jobs) == {"claim", "trial", "evidence"}
        and "environment" not in jobs["trial"] + jobs["evidence"]
    )
    # Row and evidence jobs read the repository (checkout, claim ref) but never write it.
    for name in ("trial", "evidence"):
        assert (
            "contents: read" in jobs[name]
            and "contents: write" not in jobs[name]
            and "id-token" not in jobs[name]
        )
    assert (
        u4.count("u4_host.py claim") == 1 and "environment: candidate-u4" in claim_job
    )
    assert (
        u4.count("environment:") == 1
        and u4.count("contents: write") == 1
        and "contents: write" in claim_job
    )
    assert (
        "u4_host.py trial" in u4
        and "u4_host.py evidence" in u4
        and "name: u4-${{ github.run_id }}-${{ github.run_attempt }}" in u4
    )
    assert (
        "u4_host.py authorize" in auth
        and "environment: u4-authorization" in auth
        and "contents: read" in auth
    )
    assert "contents: write" not in auth and "id-token" not in auth
    assert "name: authorization-${{ github.run_id }}-${{ github.run_attempt }}" in auth
    assert (
        uh.UPDATE_WF == ".github/workflows/update-u4.yml"
        and uh.AUTHORIZE_WF == ".github/workflows/authorize-u4.yml"
    )
