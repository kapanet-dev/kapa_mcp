# SPDX-License-Identifier: AGPL-3.0-only
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAQ = (ROOT / "CONNECTION-FAQ.md").read_text(encoding="utf-8")


def test_faq_destinations() -> None:
    config = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    base = re.search(r"(?m)^site_url: +(\S+)", config)
    assert base
    links = re.findall(r"\]\(([^)]+)\)", FAQ)
    assert base[1] + "install/" in links
    assert base[1] + "maintenance/#verify-installation" in links
    for link in links:
        assert link.startswith(base[1]), link
        path, _, anchor = link.removeprefix(base[1]).partition("#")
        page = ROOT / "docs" / (path.rstrip("/") + ".md")
        assert page.is_file(), link
        if anchor:
            assert "{ #" + anchor + " }" in page.read_text(encoding="utf-8"), link


def test_faq_matches_install_check() -> None:
    guide = (ROOT / "docs/maintenance.md").read_text(encoding="utf-8")
    result = re.search(
        r"`Server: ([^\x60]+)`, `Tools: (\d+)`, `Question: (\S+) ", guide
    )
    assert result
    version, count, question = result.groups()
    assert f"kapa-mcp {version} 기준" in FAQ
    assert f"kapa-mcp=={version}" in FAQ
    assert f"서버 {version}, 도구 {count}개, 문항 `{question}`" in FAQ
