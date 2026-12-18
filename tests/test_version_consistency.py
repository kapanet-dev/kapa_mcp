# SPDX-License-Identifier: AGPL-3.0-only
"""The runtime version advertised at MCP initialization must match every release manifest."""

import json
import re
import tomllib
from pathlib import Path

from kapa_mcp import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_runtime_version_matches_release_manifests():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))[
        "version"
    ]
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    lock = re.search(
        r'name = "kapa-mcp"\nversion = "([^"]+)"',
        (ROOT / "uv.lock").read_text(encoding="utf-8"),
    ).group(1)
    assert __version__ == project == manifest == server["version"] == lock
    assert {p["version"] for p in server.get("packages", []) if "version" in p} == {
        project
    }
