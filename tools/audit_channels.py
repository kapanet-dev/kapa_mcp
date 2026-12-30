# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only release metadata audit. No downloads of distribution artifacts."""

import json
import re
from urllib.request import Request, urlopen

NAME = "io.github.kapanet-dev/kapa-mcp"
REPO = "kapanet-dev/kapa_mcp"
REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers/io.github.kapanet-dev%2Fkapa-mcp/versions/latest"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify(registry, github, pypi):
    meta = registry["_meta"]["io.modelcontextprotocol.registry/official"]
    server = registry["server"]
    version = server["version"]
    require(
        server["name"] == NAME
        and meta["status"] == "active"
        and meta["isLatest"] is True,
        "registry status",
    )
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), "stable release required")
    require(
        github["tag_name"] == "v" + version
        and not github["draft"]
        and not github["prerelease"],
        "GitHub version",
    )
    require(
        pypi["info"]["name"] == "kapa-mcp"
        and pypi["info"]["version"] == version
        and any(not f["yanked"] for f in pypi["urls"]),
        "PyPI version or availability",
    )
    for kind in ("mcpb", "pypi"):
        packages = [p for p in server["packages"] if p["registryType"] == kind]
        require(len(packages) == 1, kind + " package count")
        pkg = packages[0]
        require(pkg["transport"]["type"] == "stdio", kind + " transport")
        if kind == "pypi":
            require(
                pkg["identifier"] == "kapa-mcp" and pkg["version"] == version,
                "registry PyPI",
            )
            continue
        name = f"kapa-mcp-{version}.mcpb"
        url = f"https://github.com/{REPO}/releases/download/v{version}/{name}"
        assets = [a for a in github["assets"] if a["name"] == name]
        require(
            len(assets) == 1
            and assets[0]["browser_download_url"] == url == pkg["identifier"],
            "MCPB location",
        )
        digest = pkg["fileSha256"]
        require(
            re.fullmatch("[0-9a-f]{64}", digest)
            and assets[0]["digest"] == "sha256:" + digest,
            "MCPB digest",
        )
    return version


def fetch(url):
    with urlopen(
        Request(url, headers={"User-Agent": "kapanet-channel-audit"}), timeout=20
    ) as response:
        return json.load(response)


if __name__ == "__main__":
    print(
        "Published metadata matches:",
        verify(
            fetch(REGISTRY),
            fetch(f"https://api.github.com/repos/{REPO}/releases/latest"),
            fetch("https://pypi.org/pypi/kapa-mcp/json"),
        ),
    )
