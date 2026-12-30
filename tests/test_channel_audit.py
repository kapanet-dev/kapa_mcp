# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import runpy

import pytest

audit = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "tools/audit_channels.py")
)


def test_channels():
    name = "kapa-mcp-1.2.3.mcpb"
    url = f"https://github.com/kapanet-dev/kapa_mcp/releases/download/v1.2.3/{name}"
    meta = {"status": "active", "isLatest": True}
    bundle = {
        "registryType": "mcpb",
        "identifier": url,
        "fileSha256": "a" * 64,
        "transport": {"type": "stdio"},
    }
    wheel = {
        "registryType": "pypi",
        "identifier": "kapa-mcp",
        "version": "1.2.3",
        "transport": {"type": "stdio"},
    }
    server = {"name": audit["NAME"], "version": "1.2.3", "packages": [bundle, wheel]}
    registry = {
        "_meta": {"io.modelcontextprotocol.registry/official": meta},
        "server": server,
    }
    asset = {"name": name, "browser_download_url": url, "digest": "sha256:" + "a" * 64}
    release = {
        "tag_name": "v1.2.3",
        "draft": False,
        "prerelease": False,
        "assets": [asset],
    }
    index = {
        "info": {"name": "kapa-mcp", "version": "1.2.3"},
        "urls": [{"yanked": False}],
    }
    verify = audit["verify"]
    assert verify(registry, release, index) == "1.2.3"
    for obj, key, bad in [
        (meta, "status", "deleted"),
        (meta, "isLatest", False),
        (release, "draft", True),
        (release, "tag_name", "v1.2.4"),
        (asset, "digest", None),
        (bundle, "identifier", "https://invalid.example"),
        (bundle, "fileSha256", "b" * 64),
        (server, "packages", [wheel, bundle, bundle]),
        (wheel, "version", "1.2.2"),
        (index["urls"][0], "yanked", True),
        (index["info"], "version", "1.2.4"),
        (wheel["transport"], "type", "http"),
    ]:
        old = obj[key]
        obj[key] = bad
        with pytest.raises(ValueError):
            verify(registry, release, index)
        obj[key] = old
