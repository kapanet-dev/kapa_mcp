# SPDX-License-Identifier: AGPL-3.0-only
"""Build an unsigned, deterministic MCPB without installing dependencies or publishing."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import tomllib
from zipfile import ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "LICENSE",
    "NOTICE",
    "README.md",  # Required by pyproject.toml when uv installs the adapter.
    "manifest.json",
    "mcpb_stdio.py",
    "pyproject.toml",
    "src/kapa_mcp/__init__.py",
    "src/kapa_mcp/__main__.py",
    "src/kapa_mcp/config.py",
    "src/kapa_mcp/planning.py",
    "src/kapa_mcp/readers.py",
    "src/kapa_mcp/remote.py",
    "src/kapa_mcp/render.py",
    "src/kapa_mcp/server.py",
    "src/kapa_mcp/setup.py",
    "src/kapa_mcp/upstream_pins.json",  # Reviewed public commit pins, not upstream content.
    "src/kapa_mcp/workflow.py",
    "uv.lock",
)


def read_source(root: Path, name: str) -> bytes:
    current = root
    parts = Path(name).parts
    for i, part in enumerate(parts):
        current /= part
        info = current.lstat()
        last = i == len(parts) - 1
        expected = stat.S_ISREG if last else stat.S_ISDIR
        if (not expected(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
                or (last and info.st_nlink != 1)):
            raise ValueError(f"unsafe bundle input: {name}")
    return current.read_bytes()


def build(root: Path, output: Path, tag: str | None = None) -> tuple[Path, str]:
    files = {name: read_source(root, name) for name in sorted(FILES)}
    manifest = json.loads(files["manifest.json"])
    project = tomllib.loads(files["pyproject.toml"].decode("utf-8"))["project"]
    registry = json.loads(read_source(root, "server.json"))
    version = project["version"]
    if (not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version)
            or version != manifest["version"] or version != registry["version"]):
        raise ValueError("pyproject, manifest and Registry draft must agree on a stable X.Y.Z version")
    if tag is not None and tag != f"v{version}":
        raise ValueError("release tag must match the package version")
    package, = registry["packages"]
    if package["registryType"] != "mcpb" or package["transport"] != {"type": "stdio"}:
        raise ValueError("Registry draft must describe one MCPB stdio package")
    package["identifier"] = package["identifier"].replace("<version>", version)
    filename = f"kapa-mcp-{version}.mcpb"
    if package["identifier"] != f"https://github.com/kapanet/kapa_mcp/releases/download/v{version}/{filename}":
        raise ValueError("unexpected Registry release URL")

    # Require a fresh output directory; never overwrite a prior build or template.
    output.mkdir(parents=True, exist_ok=False)
    bundle = output / filename
    with ZipFile(bundle, "x", compression=ZIP_STORED) as archive:
        for name, content in files.items():
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, content)
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    package["fileSha256"] = digest
    (output / "server.json").write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8", newline="\n")
    (output / f"{filename}.sha256").write_text(f"{digest}  {filename}\n", encoding="ascii", newline="\n")
    return bundle, digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new output directory")
    parser.add_argument("--tag", help="optional expected tag (vX.Y.Z)")
    args = parser.parse_args()
    try:
        bundle, digest = build(ROOT, args.output, args.tag)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"MCPB build failed: {exc}\n")
    print(f"{bundle.name}: {bundle.stat().st_size} bytes; SHA-256 {digest}")


if __name__ == "__main__":
    main()
