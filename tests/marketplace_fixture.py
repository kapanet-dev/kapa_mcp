# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic, offline contract-v2 inputs: real wheels, real Git bundles, a loopback PEP 503 index.

Nothing here touches the network or a real host. Two marketplace rows are modelled so that
per-row closures differ: `beta` is Windows-only and `gamma` ships one compiled wheel per OS.
"""

import functools
import hashlib
import http.server
import io
import json
import ntpath
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from marketplace_stage import produce, v2  # noqa: E402

TAG = "v0.3.0"
COMMIT = "a" * 40
REPO = "kapanet-dev/kapa_mcp"
VERSIONS = {
    "A": "0.2.2",
    "B": "0.3.0",
}  # A: a hypothetical earlier kapa_exam-layout release
ROWS = {"windows-x86-64": ("windows", "x86_64"), "linux-x86-64": ("linux", "x86_64")}
REQUIRES = ["alpha[x]==1.0", "beta==2.0; sys_platform == 'win32'", "gamma==3.0"]
DEPENDENCIES = [  # name, version, tag, Requires-Dist, Provides-Extra
    ("alpha", "1.0", "py3-none-any", ['delta; extra == "x"'], ["x"]),
    ("beta", "2.0", "cp312-cp312-win_amd64", [], []),
    ("gamma", "3.0", "cp312-cp312-win_amd64", [], []),
    ("gamma", "3.0", "cp312-cp312-manylinux_2_28_x86_64", [], []),
    ("delta", "4.0", "py3-none-any", [], []),
]
CLOSURES = {
    "windows-x86-64": [
        "alpha-1.0-py3-none-any.whl",
        "beta-2.0-cp312-cp312-win_amd64.whl",
        "delta-4.0-py3-none-any.whl",
        "gamma-3.0-cp312-cp312-win_amd64.whl",
    ],
    "linux-x86-64": [
        "alpha-1.0-py3-none-any.whl",
        "delta-4.0-py3-none-any.whl",
        "gamma-3.0-cp312-cp312-manylinux_2_28_x86_64.whl",
    ],
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def wheel(dest, name, version, tag, requires=(), extras=(), files=None, meta_name=None):
    path = Path(dest) / f"{name}-{version}-{tag}.whl"
    info = f"{name}-{version}.dist-info/"
    meta = (
        f"Metadata-Version: 2.1\nName: {meta_name or name}\nVersion: {version}\nRequires-Python: >=3.12\n"
        + "".join(f"Provides-Extra: {e}\n" for e in extras)
        + "".join(f"Requires-Dist: {r}\n" for r in requires)
    )
    with ZipFile(path, "w") as z:
        for member, text in (files or {f"{name}/__init__.py": ""}).items():
            z.writestr(member, text)
        z.writestr(info + "METADATA", meta)
        z.writestr(
            info + "WHEEL",
            f"Wheel-Version: 1.0\nGenerator: fixture\nRoot-Is-Purelib: {'true' if tag.endswith('any') else 'false'}\nTag: {tag}\n",
        )
        z.writestr(
            info + "RECORD",
            "".join(f"{n},,\n" for n in [*z.namelist(), info + "RECORD"]),
        )
    return path


def app_wheel(dest, version, pins, requires=REQUIRES):
    manifest = dict(
        layout=v2.LAYOUT,
        repositories={
            r: dict(url="https://github.com/kapanet-dev/" + r, commit=c)
            for r, c in pins.items()
        },
    )
    files = {
        "kapa_mcp/__init__.py": f'__version__ = "{version}"\n',
        "kapa_mcp/upstream_pins.json": json.dumps(manifest),
    }
    return wheel(
        dest,
        "kapa_mcp",
        version,
        "py3-none-any",
        requires,
        files=files,
        meta_name="kapa-mcp",
    )


def dependency_wheels(dest):
    Path(dest).mkdir(parents=True, exist_ok=True)
    return [wheel(dest, n, v, t, r, e) for n, v, t, r, e in DEPENDENCIES]


def git(*args, cwd):
    env = dict(
        os.environ,
        GIT_AUTHOR_DATE="2026-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2026-01-01T00:00:00Z",
    )
    return subprocess.check_output(
        [
            "git",
            "-c",
            "user.name=fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.autocrlf=false",
            *map(str, args),
        ],
        cwd=cwd,
        env=env,
    )


def commit(path, files):
    path.mkdir(parents=True)
    git("init", "-q", "-b", "main", path, cwd=path)
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_bytes(text.encode())
    git("add", "-A", cwd=path)
    git("commit", "-qm", "fixture", cwd=path)
    return git("rev-parse", "HEAD", cwd=path).decode().strip()


def snapshot_repos(root):
    """Three upstream repos whose pins satisfy stage_candidate's lock and vendor checks."""
    skill = "demo skill\n"
    skills = commit(
        root / "kapa_skills",
        {
            "tools/comparisons.py": 'import sys\nsys.exit(0 if sys.argv[1:] == ["--check"] else 1)\n',
            "skills/demo.md": skill,
        },
    )
    lock = {
        "kapa_skills": {
            "commit": skills,
            "vendor": {
                "commit": skills,
                "files": {"skills/demo.md": sha(skill.encode())},
            },
        }
    }
    knowledge = commit(
        root / "kapa_knowledge",
        {"deps.lock": json.dumps(lock), "vendor/kapa_skills/skills/demo.md": skill},
    )
    exam = commit(root / "kapa_exam", {"README.md": "exam\n"})
    return {"kapa_exam": exam, "kapa_knowledge": knowledge, "kapa_skills": skills}


def bundles(repos, pins, dest):
    for repo, rev in pins.items():
        git("update-ref", "refs/heads/snapshot", rev, cwd=repos / repo)
        git(
            "bundle",
            "create",
            Path(dest) / (repo + ".bundle"),
            "refs/heads/snapshot",
            cwd=repos / repo,
        )


def staged_candidate(tmp, slots=("B",), client_version="2.1.0", stable=None):
    """A directory shaped like `stage_candidate.py prepare` + `marketplace_stage.py` output."""
    tmp = Path(tmp)
    pins = snapshot_repos(tmp / "upstream")
    out = tmp / "candidate"
    out.mkdir()
    locks = {}
    for slot in slots:
        assets = out / slot
        assets.mkdir()
        app = app_wheel(assets, VERSIONS[slot], pins)
        dependency_wheels(assets)
        bundles(tmp / "upstream", pins, assets)
        common = [app.name, *(r + ".bundle" for r in sorted(pins))]
        files = {
            p.name: dict(
                size=p.stat().st_size,
                sha256=sha(p.read_bytes()),
                url=f"https://github.com/{REPO}/releases/download/{TAG}/{slot}-{p.name}",
            )
            for p in assets.iterdir()
        }
        locks[slot] = dict(
            files=files,
            pins=pins,
            wheel=app.name,
            rows={
                k: dict(os=o, arch=a, files=sorted({*common, *CLOSURES[k]}))
                for k, (o, a) in ROWS.items()
            },
        )
    (out / "closures.json").write_bytes(json.dumps(locks, sort_keys=True).encode())
    knowledge = dict(
        commit=pins["kapa_skills"], vendor=dict(commit=pins["kapa_skills"])
    )
    payload = produce(
        locks,
        dict(repo=REPO, tag=TAG, commit=COMMIT),
        client_version,
        knowledge,
        stable,
    )
    (out / "payload.v2.json").write_bytes(payload)
    return out


def production_record(tag, sequence=1, withdrawn=(), stable_record=None):
    """promotion.v2.json bytes of an earlier production set, made by the hub `publication` itself
    (so every chain step passes its own high-water/withdrawal gates) and encoded as promote writes it.

    stable_record: the record this earlier set replaced (None only for sequence 1).
    """
    n = sum(map(int, tag[1:].split("."))) + sequence
    candidate = dict(
        repo=REPO,
        workflow=".github/workflows/candidate-stage.yml",
        tag=tag,
        commit=f"{n:x}".rjust(40, "1"),
        run=n,
        attempt=1,
        artifact_id=n,
        artifact_sha256=sha(tag.encode()),
    )
    rows = {row: sha(f"{tag}/{row}".encode()) for row in ROWS}
    bound = dict(
        candidate=candidate,
        payload_sha256=sha(b"payload " + tag.encode()),
        package_sha256=sha(b"package " + tag.encode()),
        rows=rows,
    )
    result = dict(
        schema=v2.SCHEMA,
        audience="kapa-production",
        binding=bound,
        reports={row: sha(row.encode()) for row in ROWS},
        baseline_sha256=None if stable_record is None else sha(stable_record),
    )
    return v2.encode(v2.publication(result, sequence, list(withdrawn), stable_record))


def zip_dir(directory):
    """Bytes of an upload-artifact style zip of a directory's contents."""
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for p in sorted(Path(directory).rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(directory).as_posix())
    return buf.getvalue()


def launch(host, entry_sha256="e" * 64):
    """Observed launch evidence of a host-substituted ${CLAUDE_PLUGIN_ROOT} bootstrap."""
    if host["os"] == "windows":
        root, python, project = (
            r"C:\Users\u\.claude\plugins\cache\kapa\0.3.0",
            r"C:\Users\u\AppData\Local\kapa\python.exe",
            r"C:\work\project",
        )
        entry = ntpath.join(root, "entry.py")
    else:
        root, python, project = (
            "/home/u/.claude/plugins/cache/kapa/0.3.0",
            "/home/u/.local/share/kapa/bin/python",
            "/work/project",
        )
        entry = root + "/entry.py"
    return dict(
        server_id=v2.SERVER_ID,
        declared_args=["-I", "-B", v2.ENTRY],
        observed_argv=[python, "-I", "-B", root + "/entry.py"],
        python=python,
        plugin_root=root,
        entry_realpath=entry,
        entry_sha256=entry_sha256,
        cwd=root,
        project_cwd=project,
        env_keys=["KAPA_TRANSPORT"],
    )


def reports(payload, bound):
    p = v2.decode(payload)
    checks = [*v2.BASE_CHECKS, *(["rollback"] if p["baseline_sha256"] else [])]
    return {
        row: dict(
            binding=bound,
            row=row,
            host=spec["host"],
            installed=p["pins"],
            assets={n: p["files"][n]["sha256"] for n in spec["files"]},
            baseline_sha256=p["baseline_sha256"],
            checks=dict.fromkeys(checks, True),
            capabilities=list(v2.CAPABILITIES),
            launch=launch(spec["host"]),
        )
        for row, spec in p["rows"].items()
    }


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Index:
    """Loopback PEP 503 index (hash fragments included) over a directory of wheels."""

    def __init__(self, wheels, web):
        web = Path(web)
        (web / "files").mkdir(parents=True)
        projects = {}
        for p in sorted(Path(wheels).glob("*.whl")):
            shutil.copyfile(p, web / "files" / p.name)
            projects.setdefault(v2.canon(p.name.split("-")[0]), []).append(p)
        for name, found in projects.items():
            (web / "simple" / name).mkdir(parents=True)
            links = "".join(
                f'<a href="../../files/{p.name}#sha256={sha(p.read_bytes())}" data-requires-python="&gt;=3.12">{p.name}</a>\n'
                for p in found
            )
            (web / "simple" / name / "index.html").write_text(
                f"<!DOCTYPE html><html><body>\n{links}</body></html>\n", "utf8"
            )
        self.server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(Handler, directory=str(web))
        )
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/simple"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
