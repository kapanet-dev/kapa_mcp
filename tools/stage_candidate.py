# SPDX-License-Identifier: AGPL-3.0-only
"""Prepare isolated, content-addressed inputs. Never publish or set a stable pointer."""

import argparse
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
import marketplace_v2 as v2  # noqa: E402  (vendored hub verifier)

# Slot A is the rollback baseline: the previously published release built on the
# current layout ({'version', 'commit': <40-hex tag commit>, 'wheel': <PyPI wheel URL>,
# 'sha256': <64-hex wheel digest>}). With it, staging prepares A and B and the rehearsal
# runs A -> B -> A. Update it after every published release (None only before the first).
# 0.3.2: tag v0.3.2 (published 2026-12-11 via contract v2); the digest equals the PyPI file
# and the immutable Release asset B-kapa_mcp-0.3.2-py3-none-any.whl.
BASELINE = {
    "version": "0.3.2",
    "commit": "19f2724cb9f788826067f2dc16a97d79c613b449",
    "wheel": "https://files.pythonhosted.org/packages/a1/01/0ffcf7c6e893715127161e8ccdc46add6eed3a25d5353337c39f61a0bd0f/kapa_mcp-0.3.2-py3-none-any.whl",
    "sha256": "e45c880e8bd451b6e257d5f92dcb0fc51aa0048e3abae5e802f8a3a1bb9dff47",
}
LAYOUT = "kapa_exam-first-second-shared"
LAYOUT_REPOSITORIES = {"kapa_exam", "kapa_skills", "kapa_knowledge"}
WF = ".github/workflows/candidate-stage.yml"
PYPI = "https://pypi.org/simple"
# Supported marketplace rows (hub contract v2 HOSTS): os/arch -> uv resolver target.
# Each row's dependency closure is resolved and downloaded for that row's own platform,
# never for the staging runner's; pip download tags come from the hub verifier's
# `platforms(host)` (packaging.tags order), so producer and verifier accept the same set.
PLATFORMS = {
    "windows/x86_64": "x86_64-pc-windows-msvc",
    "linux/x86_64": "x86_64-manylinux_2_28",
    "linux/aarch64": "aarch64-manylinux_2_28",
    "macos/arm64": "aarch64-apple-darwin",
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def slots():
    return ("A", "B") if BASELINE else ("B",)


def rehearsal_order():
    """With a baseline: install A, upgrade to B, roll back to A. Otherwise B only."""
    return ("A", "B", "A") if BASELINE else ("B",)


def check_baseline(actual):
    need(actual == BASELINE["sha256"], "baseline wheel digest")


def check_head(actual, expected):
    need(actual == expected, "installed revision")


def check_snapshot(layout, pins):
    need(layout == LAYOUT and set(pins) == LAYOUT_REPOSITORIES, "snapshot set")


def check_lock(lock, skills):
    need(lock["commit"] == lock["vendor"]["commit"] == skills, "knowledge skills pin")


def check_vendor(blob, approved):
    need(hashlib.sha256(blob).hexdigest() == approved, "vendor bytes")


def parse_rows(text):
    """Space-separated os/arch keys from the protected staging environment."""
    keys = text.split()
    need(keys and len(set(keys)) == len(keys), "row set")
    need(all(k in PLATFORMS for k in keys), "unsupported platform")
    return sorted(keys)


def row_id(key):
    return key.replace("/", "-").replace("_", "-")


def locked_requirements(text):
    """`uv export` lines -> {name: (version, hashes)}; every locked line must be hash-pinned."""
    out = {}
    for line in text.replace("\r\n", "\n").replace("\\\n", " ").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(
            r"([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+?)(?:\s*;\s*.*?)?((?:\s+--hash=sha256:[0-9a-f]{64})+)",
            line,
        )
        need(m is not None, "unhashed lock")
        out[canonical(m[1])] = (m[2], re.findall("[0-9a-f]{64}", m[3]))
    return out


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def row_closure(work, key, locked, index, dest):
    """Resolve the locked set for one row's own platform, then download exactly that set."""
    target = PLATFORMS[key]
    os_name, arch = key.split("/")
    tags = v2.platforms(dict(os=os_name, arch=arch, python="3.12"))
    rid = row_id(key)
    req = work / "requirements.txt"
    resolved = run(
        "uv",
        "pip",
        "compile",
        "--no-config",
        "--quiet",
        "--no-header",
        "--no-annotate",
        "--only-binary",
        ":all:",
        "--python-platform",
        target,
        "--python-version",
        "3.12",
        "--index-url",
        index,
        req,
        cwd=work,
    ).decode()
    pins = {}
    for line in resolved.splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            m = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+)", line)
            need(
                m is not None
                and canonical(m[1]) in locked
                and locked[canonical(m[1])][0] == m[2],
                "row resolution",
            )
            pins[canonical(m[1])] = m[2]
    exact = work / f"{rid}.txt"
    exact.write_text(
        "".join(
            f"{n}=={v} " + " ".join("--hash=sha256:" + h for h in locked[n][1]) + "\n"
            for n, v in sorted(pins.items())
        )
    )
    rowdir = work / "rows" / rid
    rowdir.mkdir(parents=True)
    if pins:
        run(
            sys.executable,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "download",
            "--no-deps",
            "--only-binary=:all:",
            "--require-hashes",
            *(x for t in tags for x in ("--platform", t)),
            "--python-version",
            "3.12",
            "--implementation",
            "cp",
            "--abi",
            "cp312",
            "--index-url",
            index,
            "--dest",
            rowdir,
            "-r",
            exact,
            cwd=work,
        )
    names = []
    for p in sorted(rowdir.iterdir()):
        q = dest / p.name
        if q.exists():
            need(digest(q) == digest(p), "conflicting row wheel")
        else:
            shutil.copyfile(p, q)
        names.append(p.name)
    need(len(names) == len(pins), "row resolution")
    return names


def run(*args, cwd=None):
    return subprocess.check_output([str(a) for a in args], cwd=cwd)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write(p, obj):
    p.write_bytes(
        (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )


def check_identity(expected, actual, archive):
    """Expected: protected approval record. Actual: trusted Actions API metadata, not zip contents."""
    need(
        set(expected)
        == set(actual)
        == set(
            "repo workflow run attempt tag commit artifact_id artifact_sha256".split()
        ),
        "identity fields",
    )
    need(
        expected["repo"] == "kapanet-dev/kapa_mcp" and expected["workflow"] == WF,
        "producer",
    )
    need(
        re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", expected["tag"])
        and re.fullmatch("[a-f0-9]{40}", expected["commit"])
        and re.fullmatch("[a-f0-9]{64}", expected["artifact_sha256"]),
        "invalid release identity",
    )
    need(
        all(
            type(expected[k]) is int and expected[k] > 0
            for k in ("run", "attempt", "artifact_id")
        ),
        "invalid Actions identity",
    )
    for k in expected:
        need(
            type(actual[k]) is type(expected[k]) and actual[k] == expected[k],
            f"wrong {k}",
        )
    need(digest(archive) == expected["artifact_sha256"], "wrong archive bytes")


def export_exact(source, destination, manifest):
    """Copy only tested release files to a new directory; no archive rebuild or glob upload."""
    destination.mkdir(exist_ok=False)
    for name, info in manifest.items():
        need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*", name), "asset name")
        p = source / name
        need(not p.is_symlink() and p.is_file(), "missing asset")
        q = destination / name
        shutil.copyfile(p, q)
        need(
            q.stat().st_size == info["size"] and digest(q) == info["sha256"],
            "wrong release bytes",
        )


def stage(out, dist, tag, rows, mirrors=None, index=PYPI):
    need(re.fullmatch(r"v\d+\.\d+\.\d+", tag), "stable tag required")
    rows = parse_rows(" ".join(rows))
    out.mkdir(exist_ok=False)
    scratch = out.parent / (out.name + "-build")
    scratch.mkdir()
    locks = {}
    for slot in slots():
        assets = out / slot
        assets.mkdir()
        work = scratch / slot
        work.mkdir()
        if slot == "A":
            wheel = assets / BASELINE["wheel"].rsplit("/", 1)[1]
            with (
                urllib.request.urlopen(BASELINE["wheel"], timeout=90) as r,
                wheel.open("xb") as f,
            ):
                shutil.copyfileobj(r, f)
            check_baseline(digest(wheel))
            for name in ("uv.lock", "pyproject.toml"):
                (work / name).write_bytes(
                    run("git", "show", f"{BASELINE['commit']}:{name}", cwd=ROOT)
                )
        else:
            (wheel,) = dist.glob("*.whl")
            shutil.copyfile(wheel, assets / wheel.name)
            wheel = assets / wheel.name
            for name in ("uv.lock", "pyproject.toml"):
                shutil.copyfile(ROOT / name, work / name)
        req = work / "requirements.txt"
        run(
            "uv",
            "export",
            "--frozen",
            "--no-dev",
            "--no-emit-project",
            "--no-header",
            "--no-annotate",
            "--format",
            "requirements-txt",
            "--output-file",
            req,
            cwd=work,
        )
        locked = locked_requirements(req.read_text("utf8"))
        closure = {key: row_closure(work, key, locked, index, assets) for key in rows}
        with ZipFile(wheel) as z:
            manifest = json.loads(z.read("kapa_mcp/upstream_pins.json"))
        pins = manifest["repositories"]
        check_snapshot(manifest.get("layout"), pins)
        for repo, pin in pins.items():
            url = "https://github.com/kapanet-dev/" + repo
            rev = pin["commit"]
            need(pin["url"] == url and re.fullmatch("[0-9a-f]{40}", rev), "invalid pin")
            target = work / repo
            run("git", "init", "-q", target)
            run(
                "git",
                "-c",
                "credential.helper=",
                "fetch",
                "--no-tags",
                str(mirrors / repo) if mirrors else url,
                rev,
                cwd=target,
            )
            run("git", "update-ref", "refs/heads/snapshot", rev, cwd=target)
            run(
                "git",
                "bundle",
                "create",
                assets / (repo + ".bundle"),
                "refs/heads/snapshot",
                cwd=target,
            )
        skills = pins["kapa_skills"]["commit"]
        knowledge = pins["kapa_knowledge"]["commit"]
        lock = json.loads(
            run("git", "show", knowledge + ":deps.lock", cwd=work / "kapa_knowledge")
        )["kapa_skills"]
        check_lock(lock, skills)
        if slot == "B":
            run(
                "git",
                "-c",
                "core.longpaths=true",
                "checkout",
                "--detach",
                skills,
                cwd=work / "kapa_skills",
            )
            run(
                sys.executable,
                "-I",
                "-B",
                work / "kapa_skills/tools/comparisons.py",
                "--check",
                cwd=work / "kapa_skills",
            )
            for path, h in lock["vendor"]["files"].items():
                for repo, spec in [
                    ("kapa_skills", skills + ":" + path),
                    ("kapa_knowledge", knowledge + ":vendor/kapa_skills/" + path),
                ]:
                    check_vendor(
                        run("git", "cat-file", "blob", spec, cwd=work / repo), h
                    )
        common = [wheel.name, *(repo + ".bundle" for repo in sorted(pins))]
        files = {
            p.name: {
                "size": p.stat().st_size,
                "sha256": digest(p),
                "url": f"https://github.com/kapanet-dev/kapa_mcp/releases/download/{tag}/{slot}-{p.name}",
            }
            for p in assets.iterdir()
        }
        locks[slot] = {
            "files": files,
            "pins": {r: v["commit"] for r, v in pins.items()},
            "wheel": wheel.name,
            "rows": {
                row_id(k): {
                    "os": k.split("/")[0],
                    "arch": k.split("/")[1],
                    "files": sorted({*common, *closure[k]}),
                }
                for k in rows
            },
        }
    write(out / "closures.json", locks)


def dry_run(staged, sandbox):
    """No stable pointer, indexes, or updater. Exercise the real installed distributions over stdio."""
    closures = json.loads((staged / "closures.json").read_bytes())
    sandbox.mkdir()
    jobs = sandbox / "jobs"
    jobs.mkdir()
    for slot in rehearsal_order():
        root = sandbox / slot
        closure = closures[slot]
        venv = root / "venv"
        python = venv / (
            "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
        )
        if not root.exists():
            # Install only the closure staged for this runner's own row.
            row = closure["rows"].get(row_id(runner_row()))
            need(row is not None, "no rehearsal row")
            root.mkdir()
            assets = root / "verified"
            export_exact(
                staged / slot, assets, {n: closure["files"][n] for n in row["files"]}
            )
            run(sys.executable, "-I", "-m", "venv", venv)
            run(
                python,
                "-I",
                "-m",
                "pip",
                "--isolated",
                "install",
                "--no-index",
                "--only-binary=:all:",
                "--find-links",
                assets,
                assets / closure["wheel"],
            )
            for repo, rev in closure["pins"].items():
                run(
                    "git",
                    "-c",
                    "core.longpaths=true",
                    "clone",
                    "-qb",
                    "snapshot",
                    assets / (repo + ".bundle"),
                    root / repo,
                )
                check_head(
                    run("git", "rev-parse", "HEAD", cwd=root / repo).decode().strip(),
                    rev,
                )
        extra = (BASELINE["version"],) if slot == "A" else ()
        run(python, "-I", "-B", ROOT / "tools/stage_probe.py", root, jobs, slot, *extra)


def runner_row():
    """os/arch key of the interpreter running the rehearsal."""
    system = {"win32": "windows", "linux": "linux", "darwin": "macos"}.get(
        sys.platform, sys.platform
    )
    machine = platform.machine().lower()
    arch = {
        "amd64": "x86_64",
        "arm64": "aarch64" if system == "linux" else "arm64",
    }.get(machine, machine)
    return f"{system}/{arch}"


def network_namespace_id():
    stat = Path("/proc/self/ns/net").stat()
    return f"{stat.st_dev}:{stat.st_ino}"


def check_network_isolation(parent):
    need(
        sys.platform == "linux" and re.fullmatch(r"[0-9]+:[0-9]+", parent),
        "invalid parent network namespace",
    )
    need(network_namespace_id() != parent, "unchanged network namespace")
    interfaces = {
        line.split(":", 1)[0].strip()
        for line in Path("/proc/net/dev").read_text().splitlines()[2:]
    }
    need(interfaces == {"lo"}, "loopback-only namespace required")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="operation", required=True)
    make = sub.add_parser("prepare")
    make.add_argument("stage", type=Path)
    make.add_argument("dist", type=Path)
    make.add_argument("tag")
    make.add_argument(
        "--rows",
        required=True,
        help='space-separated os/arch rows, e.g. "windows/x86_64 linux/x86_64"',
    )
    make.add_argument("--mirrors", type=Path)
    make.add_argument("--index-url", default=PYPI)
    sub.add_parser("namespace-id")
    trial = sub.add_parser("rehearse")
    trial.add_argument("--parent-netns", required=True)
    trial.add_argument("stage", type=Path)
    trial.add_argument("sandbox", type=Path)
    a = p.parse_args()
    if a.operation == "prepare":
        stage(
            a.stage.resolve(),
            a.dist.resolve(),
            a.tag,
            a.rows.split(),
            a.mirrors,
            a.index_url,
        )
    elif a.operation == "namespace-id":
        print(network_namespace_id())
    else:
        check_network_isolation(a.parent_netns)
        dry_run(a.stage.resolve(), a.sandbox.resolve())
