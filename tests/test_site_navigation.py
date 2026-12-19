# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path


def test_hub_home_link() -> None:
    template = Path(__file__).resolve().parents[1] / "overrides" / "main.html"
    assert '<a href="https://kapanet-dev.github.io/">허브 홈</a>' in template.read_text(
        encoding="utf-8"
    )
