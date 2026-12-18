# SPDX-License-Identifier: AGPL-3.0-only
"""Inspect the built wheel and initialize the installed console entry point."""

import asyncio
import os
from pathlib import Path, PurePosixPath
import runpy
import subprocess
import sys
from zipfile import ZipFile

from mcp import Client, StdioServerParameters
import pytest


ROOT = Path(__file__).resolve().parents[1]
CHECKS = runpy.run_path(str(ROOT / "tools" / "check_release_dist.py"))


@pytest.mark.parametrize(
    ("tag", "version"), [("v1.2.3", "1.2.3"), ("v1.2.3-rc.12", "1.2.3rc12")]
)
def test_release_tag_mapping(tag, version):
    assert CHECKS["package_version"](tag) == version


@pytest.mark.parametrize(
    "tag", ["1.2.3", "v01.2.3", "v1.2.3rc1", "v1.2.3-rc.01", "v1.2.3+local"]
)
def test_reject_non_release_tags(tag):
    with pytest.raises(ValueError, match="release tag"):
        CHECKS["package_version"](tag)


def test_built_wheel_contents_and_stdio(tmp_path):
    dist = tmp_path / "dist"
    subprocess.run(
        [
            "uv",
            "build",
            "--python",
            sys.executable,
            "--no-create-gitignore",
            "--out-dir",
            str(dist),
        ],
        cwd=ROOT,
        check=True,
        timeout=120,
    )
    (wheel,) = dist.glob("*.whl")
    members = (
        subprocess.check_output(
            [
                "git",
                "-c",
                f"safe.directory={ROOT.as_posix()}",
                "-C",
                str(ROOT),
                "ls-files",
                "-z",
                "--",
                "src/kapa_mcp/",
            ],
        )
        .decode("utf-8")
        .split("\0")
    )
    tracked = {
        PurePosixPath(name).relative_to("src").as_posix(): name
        for name in members
        if name
    }
    assert {"kapa_mcp/citations.py", "kapa_mcp/upstream_pins.json"} <= tracked.keys()
    with ZipFile(wheel) as archive:
        contents = set(archive.namelist())
        assert {
            name for name in contents if name.startswith("kapa_mcp/")
        } == tracked.keys()
        for member, source in tracked.items():
            assert archive.read(member) == (ROOT / source).read_bytes(), member
        (metadata,) = [
            name for name in contents if name.endswith(".dist-info/METADATA")
        ]
        assert b"License-Expression: AGPL-3.0-only" in archive.read(metadata)
        assert b"mcp-name: io.github.kapanet-dev/kapa-mcp" in archive.read(metadata)

    venv = tmp_path / "venv"
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(venv)],
        cwd=tmp_path,
        check=True,
        timeout=60,
    )
    scripts = venv / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")
    entry = scripts / ("kapa-mcp.exe" if os.name == "nt" else "kapa-mcp")
    subprocess.run(
        ["uv", "pip", "install", "--python", str(python), str(wheel)],
        cwd=tmp_path,
        check=True,
        timeout=120,
    )
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    async def smoke():
        for command, args in ((python, ["-I", "-B", "-m", "kapa_mcp"]), (entry, [])):
            params = StdioServerParameters(
                command=str(command),
                args=args,
                cwd=str(workspace),
                env={
                    "KAPA_WORKSPACE": str(workspace),
                    "KAPA_JOBS_DIR": str(workspace / "jobs"),
                    "KAPA_TRANSPORT": "stdio",
                    "PYTHONPATH": "",
                },
            )
            async with asyncio.timeout(20):
                async with Client(
                    params, mode="legacy", read_timeout_seconds=10
                ) as client:
                    assert client.server_info.name == "kapa-mcp"
                    tools = await client.list_tools()
                    assert "kapa_render_citation_table" in {
                        tool.name for tool in tools.tools
                    }

    asyncio.run(smoke())
