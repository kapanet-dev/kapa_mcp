# SPDX-License-Identifier: AGPL-3.0-only
"""Protected U4 host trial for update-u4.yml / authorize-u4.yml. Never publishes; no stable.lock.

Single use across jobs. Real-host rows need separate runners (linux/x86_64, windows/x86_64), so
the approval is consumed ONCE, in the `claim` job, with `RefLedger`: an atomic remote claim
(creating `refs/u4-claims/u4-<run>-<attempt>` fails if it exists), recorded before any trial.
Row jobs never call `rehearse`; they run only in the claimed run/attempt (a re-run gets a new
attempt and is refused), confirm the remote claim exists and re-derive the same binding from
the same protected receipts before testing. The evidence job accepts reports only from that
attempt and checks them with the hub `verify_reports` before uploading `u4-<run>-<attempt>`.

Each row: clean HOME/CLAUDE_CONFIG_DIR/CODEX_HOME, marketplace registered from immutable
kapa_skills commits, install A -> update B -> reinstall pinned A, installed copies hashed
against `packaging/packages.lock.json`. Claude Code declares a GitHub marketplace in user
settings and refuses another commit until that entry changes, so the trial re-points the
declared commit (never `marketplace remove`, which deletes plugin options and data) and checks
that the `python` option and the plugin data directory survive update and reinstall.
Claude: exactly one `plugin:kapa:kapa` server, observed
`${CLAUDE_PLUGIN_ROOT}` argv from the real bootstrap, nothing downloaded before consent.
Codex: `kapa:kapa-reader` skill discovered and loaded, zero MCP servers. Runtime capability is
probed from a slot prepared offline from the verified assets (production `serve` stays closed).
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from marketplace_stage import v2  # noqa: E402
from promote_candidate import GitHub, REPO, artifact, candidate_identity  # noqa: E402
from stage_candidate import (
    WF,
    check_head,
    check_identity,
    digest,
    export_exact,
    need,
    row_id,
    runner_row,
)  # noqa: E402
from u4_trial import AUTHORIZE_WF as AUTHORIZE_WF, rehearse  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
UPDATE_WF = ".github/workflows/update-u4.yml"
SKILLS_REPO = "kapanet-dev/kapa_skills"
LOCK = "packaging/packages.lock.json"
CLAUDE_KEY, CODEX_KEY = "claude-code/kapa", "codex/kapa"
PLUGIN = "kapa@kapanet"
MARKET = "kapanet"
DATA = "kapa-kapanet"  # Claude Code plugin data directory name for kapa@kapanet
SKILL = "kapa:kapa-reader"
CLAIM_PREFIX = "refs/u4-claims/"
PROTECTED = {
    "candidate",
    "issuer",
    "authorization_sha256",
    "skills",
    "stable_sha256",
    "claude_version",
    "codex_version",
}
HEX40, HEX64 = re.compile("[0-9a-f]{40}"), re.compile("[0-9a-f]{64}")
HOST_ENV = (
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
)


class Interrupted(Exception):
    pass


# ---- protected inputs and bindings ----
def protected_config(text):
    """U4_PROTECTED (candidate-u4 environment). Values come from the reviewer, never the candidate."""
    c = json.loads(text)
    need(type(c) is dict and set(c) == PROTECTED, "protected fields")
    s = c["skills"]
    need(
        type(s) is dict
        and set(s) == {"base_ref", "candidate_ref"}
        and all(HEX40.fullmatch(str(s[k])) for k in s)
        and s["base_ref"] != s["candidate_ref"],
        "skills refs",
    )
    need(
        HEX64.fullmatch(str(c["authorization_sha256"]))
        and (c["stable_sha256"] is None or HEX64.fullmatch(str(c["stable_sha256"]))),
        "protected digests",
    )
    need(
        all(
            re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", str(c[k]))
            for k in ("claude_version", "codex_version")
        ),
        "host versions",
    )
    return c


def tree(root, ignore=()):
    """{relative posix path: sha256} of every regular file; a symlink never matches a digest."""
    out = {}
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root).as_posix()
        if rel in ignore:
            continue
        if p.is_symlink():
            out[rel] = "symlink"
        elif p.is_file():
            out[rel] = digest(p)
    return out


def package(checkout, key):
    """Package bytes U4 binds (kapa_skills tools/plugin_catalogs.py `package_digest` input), from real files."""
    entry = json.loads((checkout / LOCK).read_bytes())["packages"][key]
    files = tree(checkout / entry["root"])
    need(files == entry["files"], "package files")
    raw = v2.encode(dict(files=files, name=entry["name"], version=entry["version"]))
    need(v2.sha(raw) == entry["sha256"], "package digest")
    return raw, entry


def check_runtime(checkout, bound):
    """The Claude package must pin exactly this candidate's release identity and pre-test payload."""
    entry = json.loads((checkout / LOCK).read_bytes())["packages"][CLAUDE_KEY]
    rt = json.loads((checkout / entry["root"] / "runtime.json").read_bytes())
    c = bound["candidate"]
    need(
        rt.get("release") == {k: c[k] for k in ("repo", "tag", "commit")}
        and rt.get("payload_sha256") == bound["payload_sha256"],
        "plugin runtime pin",
    )


def skills_checkout(dest, ref, url=f"https://github.com/{SKILLS_REPO}"):
    """Exact kapa_skills commit; LF bytes as committed (no autocrlf), verified clean."""
    git = [
        "git",
        "-c",
        "core.autocrlf=false",
        "-c",
        "core.longpaths=true",
        "-c",
        "credential.helper=",
    ]
    subprocess.run([*git, "init", "-q", str(dest)], check=True)
    subprocess.run(
        [*git, "fetch", "-q", "--depth", "1", url, ref], cwd=dest, check=True
    )
    subprocess.run(
        [*git, "checkout", "-q", "--detach", "FETCH_HEAD"], cwd=dest, check=True
    )
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=dest, text=True
    ).strip()
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=dest, text=True
    ).strip()
    need(head == ref and not dirty, "skills checkout")
    return dest


class RefLedger:
    """Remote claim store with the hub `claim(key, record) -> bool` contract (atomic ref creation)."""

    def __init__(self, api, sha):
        self.api, self.sha = api, sha

    def claim(self, key, record):
        need(re.fullmatch(r"u4-[0-9]+-[0-9]+", key), "claim key")
        return self.api.create_ref(CLAIM_PREFIX + key, self.sha)


class Hub(GitHub):
    def create_ref(self, ref, sha):
        r = subprocess.run(
            [
                "gh",
                "api",
                "-X",
                "POST",
                f"repos/{REPO}/git/refs",
                "-f",
                f"ref={ref}",
                "-f",
                f"sha={sha}",
            ],
            capture_output=True,
            text=True,
        )
        if r.returncode == 0:
            return True
        if "Reference already exists" in r.stdout + r.stderr:
            return False
        raise ValueError("claim ref unavailable")

    def ref_target(self, ref):
        return self.get("git/ref/" + ref.removeprefix("refs/"))["object"]["sha"]


def candidate_files(api, c, directory):
    """Verified candidate archive -> (payload bytes, B asset directory)."""
    directory.mkdir(parents=True, exist_ok=True)
    archive, run = artifact(api, c, WF, "candidate", directory)
    check_identity(c, candidate_identity(c, run), archive)
    assets = directory / "assets"
    assets.mkdir()
    with ZipFile(archive) as z:
        payload = z.read("payload.v2.json")
        for name in v2.validate(payload)["files"]:
            (assets / name).write_bytes(z.read("B/" + name))
    return payload, assets


# ---- issuer and claim ----
def authorize(api, issued, run, attempt, ttl, directory, skills, now=None):
    """Issue the U4 grant for one pending update-u4 run/attempt. Not an authority by itself: the
    reviewer records its receipt and digest in the protected U4 environment."""
    c = issued["candidate"]
    need(
        type(run) is int
        and type(attempt) is int
        and run > 0
        and attempt > 0
        and type(ttl) is int
        and 0 < ttl <= 720,
        "rehearsal coordinates",
    )
    u4 = api.get(f"actions/runs/{run}/attempts/{attempt}")
    need(
        (
            u4["id"],
            u4["run_attempt"],
            u4["repository"]["full_name"],
            u4["path"],
            u4["event"],
            u4["head_sha"],
            u4["head_branch"],
        )
        == (run, attempt, REPO, UPDATE_WF, "workflow_dispatch", c["commit"], c["tag"])
        and u4["status"] in ("waiting", "queued", "pending", "requested"),
        "pending rehearsal run",
    )
    payload, assets = candidate_files(api, c, directory)
    raw, _ = package(skills, CLAUDE_KEY)
    bound = v2.binding(payload, c, v2.sha(raw), assets)
    check_runtime(skills, bound)
    now = int(time.time()) if now is None else now
    return v2.encode(
        dict(
            schema=v2.SCHEMA,
            audience="kapa-u4",
            binding=bound,
            run=run,
            attempt=attempt,
            expires=now + ttl * 60,
        )
    )


def claim(api, cfg, run, attempt, head, directory, skills, ledger, now=None):
    """Consume the approval once (remote ledger) before any host trial; return the bound record."""
    need(head == cfg["candidate"]["commit"], "rehearsal commit")
    raw, _ = package(skills, CLAUDE_KEY)
    directory.mkdir()
    protected = {k: cfg[k] for k in ("candidate", "issuer", "authorization_sha256")}
    seen = rehearse(
        api,
        protected,
        run,
        attempt,
        directory,
        raw,
        lambda row, assets, pkg, bound: bound,
        ledger,
        now,
    )
    bound = next(iter(seen.values()))
    check_runtime(skills, bound)
    return dict(binding=bound, run=run, attempt=attempt)


def check_claim(api, claimed, run, attempt):
    need((claimed["run"], claimed["attempt"]) == (run, attempt), "claimed attempt")
    need(
        api.ref_target(f"{CLAIM_PREFIX}u4-{run}-{attempt}")
        == claimed["binding"]["candidate"]["commit"],
        "remote claim",
    )


# ---- real hosts ----
class Host:
    """Clean HOME for both CLIs; only a few platform variables survive (no tokens, no user config)."""

    def __init__(self, base):
        self.base = Path(base).resolve()
        self.home, self.project = self.base / "home", self.base / "project"
        for d in (self.home / ".claude", self.home / ".codex", self.project):
            d.mkdir(parents=True)
        self.env = {k: os.environ[k] for k in HOST_ENV if k in os.environ}
        self.env.update(
            HOME=str(self.home),
            USERPROFILE=str(self.home),
            CLAUDE_CONFIG_DIR=str(self.home / ".claude"),
            CODEX_HOME=str(self.home / ".codex"),
            XDG_CONFIG_HOME=str(self.home / ".config"),
            XDG_DATA_HOME=str(self.home / ".local/share"),
            XDG_CACHE_HOME=str(self.home / ".cache"),
            DISABLE_TELEMETRY="1",
            DISABLE_AUTOUPDATER="1",
        )
        # Both CLIs clone GitHub marketplaces with the system git under this HOME. Windows git
        # fails deep pack/checkout paths without long paths, and Codex drops GIT_CONFIG_* from
        # its environment, so the clean HOME carries its own global git config.
        (self.home / ".gitconfig").write_text("[core]\n\tlongpaths = true\n", "utf8")

    def run(self, *args, cwd=None):
        r = subprocess.run(
            [shutil.which(args[0]) or args[0], *args[1:]],
            cwd=cwd or self.base,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=600,
        )
        if r.returncode:
            sys.stderr.write(
                f"{' '.join(args[:4])}\n{r.stdout[-4000:]}\n{r.stderr[-4000:]}\n"
            )
        need(r.returncode == 0, "host command failed")
        return r.stdout

    def trust_project(self):
        path = self.home / ".claude/.claude.json"
        state = json.loads(path.read_text("utf8")) if path.exists() else {}
        state.setdefault("projects", {})[self.project.as_posix()] = {
            "hasTrustDialogAccepted": True
        }
        path.write_text(json.dumps(state), "utf8")


def last_json(text):
    """The CLIs print one JSON document (Codex may add warnings on stderr only)."""
    return json.loads(text)


def mcp_servers(text):
    """`claude mcp list` lines -> {name: connected?}."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^(\S+?): .* - (.*)$", line.strip())
        if m:
            out[m[1]] = "Connected" in m[2]
    return out


def claude_version(host):
    return host.run("claude", "--version").split()[0]


def declare(host, ref):
    """Re-point the user-scope `extraKnownMarketplaces` entry `marketplace add` wrote for the GitHub source.

    Claude Code refuses to re-add a GitHub marketplace whose source differs from that declaration
    (failureCode `declared`: "add it from the source that entry lists, or change the entry").
    `marketplace remove` would also uninstall the plugin and delete its options and data, so the
    trial changes only the declared commit; the following `marketplace add` must then succeed
    from exactly that source. Directory sources re-point on `add` and need no change.
    """
    path = host.home / ".claude/settings.json"
    settings = json.loads(path.read_text("utf8"))
    entry = settings.get("extraKnownMarketplaces", {}).get(MARKET)
    need(
        type(entry) is dict
        and set(entry) == {"source"}
        and entry["source"].get("source") == "github"
        and entry["source"].get("repo") == SKILLS_REPO
        and set(entry["source"]) == {"source", "repo", "ref"}
        and HEX40.fullmatch(str(entry["source"]["ref"])),
        "claude marketplace declaration",
    )
    entry["source"]["ref"] = ref
    path.write_text(json.dumps(settings, indent=2), "utf8")


def claude_options(host):
    return (
        json.loads((host.home / ".claude/settings.json").read_text("utf8"))
        .get("pluginConfigs", {})
        .get(PLUGIN, {})
        .get("options")
    )


def claude_step(host, source, python, mode, lock_entry, ref=None):
    """One marketplace (re)registration + install/update/reinstall; returns the bootstrap launch record.

    `ref` (GitHub mode, after the first step) re-points the declared marketplace commit first.
    Update and reinstall must keep the plugin data directory and the `python` option."""
    data = host.home / ".claude/plugins/data" / DATA
    if mode != "install":
        need((data / "launch.json").is_file(), "claude plugin data kept")
        need(claude_options(host) == {"python": python}, "claude plugin options kept")
    if ref is not None:
        declare(host, ref)
    need(
        last_json(
            host.run(
                "claude", "plugin", "marketplace", "add", source, "--json"
            ).splitlines()[-1]
        )["outcome"]
        == "ok",
        "claude marketplace",
    )
    if mode == "install":
        host.run(
            "claude",
            "plugin",
            "install",
            PLUGIN,
            "--config",
            f"python={python}",
            "--json",
        )
    elif mode == "update":
        host.run("claude", "plugin", "update", PLUGIN, "--json")
    else:  # reinstall the pinned earlier package; keep its data and jobs
        host.run("claude", "plugin", "uninstall", PLUGIN, "--keep-data", "--json")
        need((data / "launch.json").is_file(), "claude plugin data kept")
        host.run(
            "claude",
            "plugin",
            "install",
            PLUGIN,
            "--config",
            f"python={python}",
            "--json",
        )
    need(claude_options(host) == {"python": python}, "claude plugin options kept")
    found = [
        p
        for p in last_json(host.run("claude", "plugin", "list", "--json"))
        if p.get("id") == PLUGIN
    ]
    need(
        len(found) == 1 and found[0]["version"] == lock_entry["version"],
        "claude installed version",
    )
    need(
        tree(found[0]["installPath"], ignore={".orphaned_at"}) == lock_entry["files"],
        "claude installed copy",
    )
    if data.exists():
        (data / "launch.json").unlink(missing_ok=True)
    servers = mcp_servers(host.run("claude", "mcp", "list", cwd=host.project))
    kapa = {
        k: v for k, v in servers.items() if k.startswith("plugin:kapa:") or k == "kapa"
    }
    need(kapa == {v2.SERVER_ID: True}, "exactly one plugin:kapa:kapa")
    need(
        sorted(p.name for p in data.iterdir()) == ["launch.json"],
        "no download before consent",
    )
    record = json.loads((data / "launch.json").read_text("utf8"))
    need(
        record["status"] == "setup_required"
        and record["launch"]["entry_sha256"] == lock_entry["files"]["entry.py"]
        and record["plugin_version"] == lock_entry["version"],
        "bootstrap status",
    )
    return record


def codex_step(host, source, first, lock_entry):
    if not first:
        host.run("codex", "plugin", "marketplace", "remove", MARKET)
    host.run("codex", "plugin", "marketplace", "add", *source, "--json")
    added = last_json(host.run("codex", "plugin", "add", PLUGIN, "--json"))
    found = [
        p
        for p in last_json(host.run("codex", "plugin", "list", "--json"))["installed"]
        if p.get("pluginId") == PLUGIN
    ]
    need(
        len(found) == 1 and found[0]["version"] == lock_entry["version"],
        "codex installed version",
    )
    need(tree(added["installedPath"]) == lock_entry["files"], "codex installed copy")
    need(
        f"- {SKILL}: "
        in host.run("codex", "debug", "prompt-input", "kapa", cwd=host.project),
        "codex skill discovery",
    )
    need(
        last_json(host.run("codex", "mcp", "list", "--json")) == [],
        "codex registers no MCP server",
    )
    return found[0]["version"]


def sources(skills, refs, mode, host_name):
    """Marketplace sources for the immutable commits: GitHub `owner/repo#sha` / `--ref sha`, or a verified checkout."""
    out = []
    for label in ("base", "candidate"):
        ref = refs[label + "_ref"]
        if mode == "github":
            out.append(
                f"{SKILLS_REPO}#{ref}"
                if host_name == "claude"
                else [SKILLS_REPO, "--ref", ref]
            )
        else:
            out.append(
                str(skills[label]) if host_name == "claude" else [str(skills[label])]
            )
    return out


def claude_trial(host, skills, refs, python, mode):
    base, cand = (
        json.loads((skills[k] / LOCK).read_bytes())["packages"][CLAUDE_KEY]
        for k in ("base", "candidate")
    )
    a, b = sources(skills, refs, mode, "claude")
    ref = (lambda k: refs[k]) if mode == "github" else (lambda k: None)
    claude_step(host, a, python, "install", base)
    record = claude_step(host, b, python, "update", cand, ref("candidate_ref"))
    claude_step(host, a, python, "reinstall", base, ref("base_ref"))
    need(base["version"] != cand["version"], "update changes version")
    return record


def codex_trial(host, skills, refs, mode):
    base, cand = (
        json.loads((skills[k] / LOCK).read_bytes())["packages"][CODEX_KEY]
        for k in ("base", "candidate")
    )
    a, b = sources(skills, refs, mode, "codex")
    seen = [
        codex_step(host, a, True, base),
        codex_step(host, b, False, cand),
        codex_step(host, a, False, base),
    ]
    return dict(host="codex", plugin=PLUGIN, versions=seen, skill=SKILL, mcp_servers=0)


# ---- runtime slot (offline, from verified assets) ----
def prepare_slot(assets, payload, row, slot, interrupt=False):
    """Install the row closure offline into `<slot>.partial`; only a complete slot is renamed into place."""
    p = v2.decode(payload)
    spec = p["rows"][row]
    partial = slot.with_name(slot.name + ".partial")
    if partial.exists():
        shutil.rmtree(partial)  # an interrupted attempt is never resumed or used
    partial.mkdir(parents=True)
    verified = partial / "verified"
    export_exact(assets, verified, {n: p["files"][n] for n in spec["files"]})
    if interrupt:
        raise Interrupted
    python = (
        partial
        / "venv"
        / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    )
    subprocess.run([sys.executable, "-I", "-m", "venv", partial / "venv"], check=True)
    env = dict(os.environ, PIP_CONFIG_FILE=os.devnull)
    subprocess.run(
        [
            python,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "install",
            "--no-index",
            "--only-binary=:all:",
            "--find-links",
            verified,
            verified / p["wheel"],
        ],
        check=True,
        env=env,
    )
    heads = {}
    for repo, rev in sorted(p["pins"].items()):
        subprocess.run(
            [
                "git",
                "-c",
                "core.longpaths=true",
                "clone",
                "-qb",
                "snapshot",
                verified / (repo + ".bundle"),
                partial / "sources" / repo,
            ],
            check=True,
        )
        heads[repo] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=partial / "sources" / repo, text=True
        ).strip()
        check_head(heads[repo], rev)
    (partial / "ready.json").write_bytes(
        v2.encode(dict(payload_sha256=v2.sha(payload), row=row, heads=heads))
    )
    partial.rename(slot)
    return heads


def slot_with_recovery(assets, payload, row, slot):
    """interrupted_recovery: a cut-off preparation leaves no usable slot; a fresh run recovers."""
    try:
        prepare_slot(assets, payload, row, slot, interrupt=True)
    except Interrupted:
        pass
    need(
        not slot.exists() and slot.with_name(slot.name + ".partial").exists(),
        "interrupted slot usable",
    )
    heads = prepare_slot(assets, payload, row, slot)
    need(
        (slot / "ready.json").is_file()
        and not slot.with_name(slot.name + ".partial").exists(),
        "slot recovery",
    )
    return heads


def probe(slot, jobs):
    jobs.mkdir(exist_ok=True)
    python = (
        slot
        / "venv"
        / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    )
    out = subprocess.check_output(
        [
            python,
            "-I",
            "-B",
            ROOT / "tools/stage_probe.py",
            slot / "sources",
            jobs,
            "B",
        ],
        text=True,
    )
    return json.loads(out.strip().splitlines()[-1])


def report(bound, payload, row, heads, assets_dir, checks, capabilities, record):
    p = v2.decode(payload)
    spec = p["rows"][row]
    launch = {k: record["launch"][k] for k in v2.LAUNCH_FIELDS}
    v2.check_launch(launch, spec["host"])
    return dict(
        binding=bound,
        row=row,
        host=spec["host"],
        installed=heads,
        assets={n: digest(assets_dir / n) for n in spec["files"]},
        baseline_sha256=p["baseline_sha256"],
        checks=checks,
        capabilities=sorted(capabilities),
        launch=launch,
    )


def trial(
    api, cfg, claimed, run, attempt, row, work, python, mode="github", checkouts=None
):
    """One real-host row. Returns (Claude report for the hub, Codex evidence)."""
    check_claim(api, claimed, run, attempt)
    bound = claimed["binding"]
    need(row in bound["rows"] and row == row_id(runner_row()), "runner row")
    skills = checkouts or {
        k: skills_checkout(work / ("skills-" + k), cfg["skills"][k + "_ref"])
        for k in ("base", "candidate")
    }
    raw, _ = package(skills["candidate"], CLAUDE_KEY)
    payload, assets = candidate_files(api, cfg["candidate"], work)
    need(
        v2.binding(payload, cfg["candidate"], v2.sha(raw), assets) == bound,
        "claim binding",
    )
    check_runtime(skills["candidate"], bound)
    host = v2.decode(payload)["rows"][row]["host"]
    need(host["client_version"] == cfg["claude_version"], "claude version")
    h = Host(work / "host")
    need(claude_version(h) == cfg["claude_version"], "claude host version")
    need(
        re.search(
            r"\b" + re.escape(cfg["codex_version"]) + r"\b", h.run("codex", "--version")
        )
        is not None,
        "codex version",
    )
    slot = work / "slot" / row
    heads = slot_with_recovery(assets, payload, row, slot)
    capabilities = probe(slot, work / "jobs")
    h.trust_project()
    record = claude_trial(h, skills, cfg["skills"], python, mode)
    codex = codex_trial(Host(work / "codex-host"), skills, cfg["skills"], mode)
    checks = dict.fromkeys(v2.BASE_CHECKS, True)
    if cfg["stable_sha256"] is not None:
        checks["rollback"] = (
            True  # pinned A reinstalled and served by its own package (claude_trial)
        )
    return report(
        bound, payload, row, heads, slot / "verified", checks, capabilities, record
    ), codex


def evidence(api, cfg, claimed, run, attempt, reports, work):
    """All rows from the claimed attempt, checked by the hub before the evidence artifact exists."""
    need((claimed["run"], claimed["attempt"]) == (run, attempt), "claimed attempt")
    bound = claimed["binding"]
    need(set(reports) == set(bound["rows"]), "missing row report")
    payload, _ = candidate_files(api, cfg["candidate"], work)
    encoded = {row: v2.encode(r) for row, r in reports.items()}
    digests = {row: v2.sha(raw) for row, raw in encoded.items()}
    v2.verify_reports(payload, bound, encoded, digests, cfg["stable_sha256"])
    return v2.encode(dict(reports=reports)), digests


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="op", required=True)
    for name in ("authorize", "claim", "trial", "evidence"):
        s = sub.add_parser(name)
        s.add_argument("work", type=Path)
    sub.choices["trial"].add_argument("--row", required=True)
    sub.choices["trial"].add_argument(
        "--python", required=True, help="absolute Python 3.12 given to the plugin"
    )
    sub.choices["evidence"].add_argument("reports", type=Path)
    a = ap.parse_args()
    a.work.mkdir(parents=True, exist_ok=False)
    api, env = Hub(), os.environ
    run, attempt = int(env["GITHUB_RUN_ID"]), int(env["GITHUB_RUN_ATTEMPT"])
    if a.op == "authorize":
        issued = json.loads(env["U4_CANDIDATE"])
        need(
            set(issued) == {"candidate", "skills_ref"}
            and HEX40.fullmatch(issued["skills_ref"]),
            "issuer input",
        )
        skills = skills_checkout(a.work / "skills", issued["skills_ref"])
        grant = authorize(
            api,
            issued,
            int(env["U4_RUN"]),
            int(env["U4_ATTEMPT"]),
            int(env["U4_TTL_MINUTES"]),
            a.work,
            skills,
        )
        out = a.work / "out"
        out.mkdir()
        (out / "authorization.json").write_bytes(grant)
        print(f"authorization_sha256={v2.sha(grant)}")
        return
    cfg = protected_config(env["U4_PROTECTED"])
    if a.op == "claim":
        skills = skills_checkout(a.work / "skills", cfg["skills"]["candidate_ref"])
        claimed = claim(
            api,
            cfg,
            run,
            attempt,
            env["GITHUB_SHA"],
            a.work / "rehearse",
            skills,
            RefLedger(api, env["GITHUB_SHA"]),
        )
        (a.work / "claim.json").write_bytes(v2.encode(claimed))
    elif a.op == "trial":
        claimed = json.loads(env["U4_CLAIM"])
        rep, codex = trial(api, cfg, claimed, run, attempt, a.row, a.work, a.python)
        out = a.work / "out"
        out.mkdir()
        (out / f"report-{a.row}.json").write_bytes(v2.encode(rep))
        (out / f"codex-{a.row}.json").write_bytes(v2.encode(codex))
    else:
        claimed = json.loads(env["U4_CLAIM"])
        reports = {
            p.name[len("report-") : -len(".json")]: json.loads(p.read_bytes())
            for p in sorted(a.reports.rglob("report-*.json"))
        }
        raw, digests = evidence(api, cfg, claimed, run, attempt, reports, a.work)
        out = a.work / "out"
        out.mkdir()
        (out / "evidence.json").write_bytes(raw)
        codex = {
            p.name[len("codex-") : -len(".json")]: json.loads(p.read_bytes())
            for p in sorted(a.reports.rglob("codex-*.json"))
        }
        need(set(codex) == set(reports), "missing codex row")
        (a.work / "codex.json").write_bytes(v2.encode(codex))
        print(
            json.dumps(
                dict(evidence_sha256=v2.sha(raw), report_digests=digests),
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
