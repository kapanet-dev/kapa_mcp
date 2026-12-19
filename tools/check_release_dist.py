# SPDX-License-Identifier: AGPL-3.0-only
"""Check that a Git release tag, the project, and both distributions agree."""

import argparse
from email import policy
from email.parser import BytesParser
from pathlib import Path
import re
import tarfile
import tomllib
from zipfile import ZipFile


NUMBER = r"(?:0|[1-9][0-9]*)"
TAG = re.compile(rf"v({NUMBER}\.{NUMBER}\.{NUMBER})(?:-rc\.({NUMBER}))?")


def package_version(tag: str) -> str:
    match = TAG.fullmatch(tag)
    if match is None:
        raise ValueError("release tag must be vX.Y.Z or vX.Y.Z-rc.N")
    base, rc = match.groups()
    return base if rc is None else f"{base}rc{rc}"


def check(tag: str, project_file: Path, dist: Path) -> None:
    version = package_version(tag)
    project = tomllib.loads(project_file.read_text(encoding="utf-8"))["project"]
    name = "kapa-mcp"
    if (project["name"], project["version"]) != (name, version):
        raise ValueError(f"pyproject.toml must declare {name} {version} for {tag}")

    stem = f"kapa_mcp-{version}"
    wheel = f"{stem}-py3-none-any.whl"
    sdist = f"{stem}.tar.gz"
    if {p.name for p in dist.iterdir()} != {wheel, sdist}:
        raise ValueError(
            "expected exactly one universal wheel and one sdist matching the tag"
        )
    with ZipFile(dist / wheel) as archive:
        wheel_metadata = archive.read(f"{stem}.dist-info/METADATA")
    with tarfile.open(dist / sdist, "r:gz") as archive:
        stream = archive.extractfile(f"{stem}/PKG-INFO")
        if stream is None:
            raise ValueError("sdist is missing PKG-INFO")
        sdist_metadata = stream.read()
    for filename, metadata in ((wheel, wheel_metadata), (sdist, sdist_metadata)):
        headers = BytesParser(policy=policy.default).parsebytes(metadata)
        if (headers["Name"], headers["Version"]) != (name, version):
            raise ValueError(f"{filename}: distribution metadata does not match {tag}")
    print(f"Verified {wheel} and {sdist} for {tag}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--dist", type=Path, required=True)
    args = parser.parse_args()
    try:
        check(args.tag, Path("pyproject.toml"), args.dist)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Distribution check failed: {exc}\n")


if __name__ == "__main__":
    main()
