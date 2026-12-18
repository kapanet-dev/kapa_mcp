# SPDX-License-Identifier: AGPL-3.0-only
"""Offline tests for the bundle file boundary and emitted release metadata."""

import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tomllib
from zipfile import ZIP_STORED, ZipFile

import pytest


ROOT = Path(__file__).resolve().parents[1]
BUILDER = runpy.run_path(str(ROOT / "scripts" / "build_mcpb.py"))


@pytest.mark.parametrize("is_rc", [False, True], ids=["stable", "release-candidate"])
def test_deterministic_bundle_and_registry_metadata(tmp_path, is_rc):
    tracked = (
        subprocess.check_output(
            [
                "git",
                "-c",
                f"safe.directory={ROOT.as_posix()}",
                "-C",
                str(ROOT),
                "ls-files",
                "--cached",
                "-z",
                "--",
                "src/kapa_mcp/",
            ],
        )
        .decode("utf-8")
        .split("\0")
    )
    package_files = {name for name in tracked if name}
    assert package_files
    expected = package_files | {
        "LICENSE",
        "NOTICE",
        "manifest.json",
        "mcpb_stdio.py",
        "pyproject.toml",
        "uv.lock",
    }
    root = tmp_path / "checkout"
    for name in (*BUILDER["FILES"], "server.json"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    if is_rc:
        project_file = root / "pyproject.toml"
        python_version = tomllib.loads(project_file.read_text(encoding="utf-8"))[
            "project"
        ]["version"]
        release = "99.88.77-rc.3"
        pep440 = "99.88.77rc3"
        for name, prefix in (
            ("pyproject.toml", ""),
            ("uv.lock", 'name = "kapa-mcp"\n'),
        ):
            path = root / name
            text = path.read_text(encoding="utf-8")
            old = f'{prefix}version = "{python_version}"'
            assert old in text
            path.write_text(
                text.replace(old, f'{prefix}version = "{pep440}"', 1),
                encoding="utf-8",
                newline="\n",
            )
        for name in ("manifest.json", "server.json"):
            path = root / name
            data = json.loads(path.read_bytes())
            data["version"] = release
            for package in data.get("packages", []):
                if package["registryType"] == "pypi":
                    package["version"] = pep440
            path.write_text(json.dumps(data), encoding="utf-8")
    (root / ".env").write_text("SYNTHETIC_NOT_FOR_BUNDLE=1", encoding="utf-8")
    (root / "src/kapa_mcp/local-notes.txt").touch()
    (root / "src/kapa_mcp/local_only.py").touch()

    build = BUILDER["build"]
    first, digest = build(root, tmp_path / "first")
    second, _ = build(
        root, tmp_path / "second", tag=f"v{first.stem.removeprefix('kapa-mcp-')}"
    )
    assert first.read_bytes() == second.read_bytes()
    assert digest == hashlib.sha256(first.read_bytes()).hexdigest()
    with ZipFile(first) as archive:
        assert archive.namelist() == sorted(expected)
        assert all(
            x.date_time == (1980, 1, 1, 0, 0, 0) and x.compress_type == ZIP_STORED
            for x in archive.infolist()
        )
        virtual = tomllib.loads(archive.read("pyproject.toml").decode("utf-8"))
        assert "build-system" not in virtual
        assert virtual["tool"]["uv"] == {"package": False}
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))[
            "project"
        ]
        assert virtual["project"]["dependencies"] == project["dependencies"]
        expected_lock = (
            (root / "uv.lock")
            .read_bytes()
            .replace(
                b'\nsource = { editable = "." }\n',
                b'\nsource = { virtual = "." }\n',
                1,
            )
        )
        assert archive.read("uv.lock") == expected_lock
        manifest = json.loads(archive.read("manifest.json"))
        assert {"--locked", "--no-build", "--no-dev"} <= set(
            manifest["server"]["mcp_config"]["args"]
        )
        assert manifest["server"]["mcp_config"]["env"] == {
            "KAPA_WORKSPACE": "${user_config.workspace}",
            "KAPA_JOBS_DIR": "${user_config.jobs_dir}",
            "KAPA_TRANSPORT": "stdio",
        }
    generated = json.loads((first.parent / "server.json").read_bytes())
    draft = json.loads((root / "server.json").read_bytes())
    assert generated["packages"][1]["version"] == project["version"]
    assert generated["packages"][0]["fileSha256"] == digest
    assert "<version>" not in generated["packages"][0]["identifier"]
    assert "<version>" in draft["packages"][0]["identifier"]
    with pytest.raises(FileExistsError):
        build(root, first.parent)
    with pytest.raises(ValueError, match="tag must match"):
        build(root, tmp_path / "wrong-tag", tag="not-a-release")


def test_refuse_hardlinked_input(tmp_path):
    outside = tmp_path / "outside"
    outside.touch()
    try:
        (tmp_path / "manifest.json").hardlink_to(outside)
    except OSError:
        pytest.skip("hardlinks unavailable")
    with pytest.raises(ValueError, match="unsafe bundle input"):
        BUILDER["read_source"](tmp_path, "manifest.json")
