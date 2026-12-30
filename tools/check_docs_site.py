# SPDX-License-Identifier: AGPL-3.0-only
"""Check public documentation metadata and navigation in the built HTML."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

HUB = "https://kapanet.dev/"
SITE = urljoin(HUB, "kapa_mcp/")
ROUTES = {
    "": ("install/", "maintenance/", "compare-price/"),
    "install/": ("maintenance/#verify-installation",),
    "maintenance/": ("install/",),
    "RELEASING/": ("maintenance/#verify-installation",),
    "compare-price/": ("",),
}


class Page(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.title = ""
        self.descriptions = []
        self.canonicals = []
        self.links = set()
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta" and attributes.get("name") == "description":
            self.descriptions.append((attributes.get("content") or "").strip())
        if tag == "link" and "canonical" in (attributes.get("rel") or "").split():
            self.canonicals.append(attributes.get("href"))
        if tag == "a" and attributes.get("href"):
            self.links.add(urljoin(self.url, attributes["href"]))

    def handle_data(self, data):
        if self.in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False


def check(site):
    titles, descriptions = set(), set()
    for route, destinations in ROUTES.items():
        url = urljoin(SITE, route)
        page = Page(url)
        page.feed((site / route / "index.html").read_text(encoding="utf-8"))
        page.close()
        title = page.title.strip()
        if not title or title in titles:
            raise SystemExit(f"{url}: missing or duplicate page title")
        titles.add(title)
        if len(page.descriptions) != 1 or not page.descriptions[0]:
            raise SystemExit(f"{url}: expected exactly one non-empty description")
        if page.descriptions[0] in descriptions:
            raise SystemExit(f"{url}: duplicate description")
        descriptions.add(page.descriptions[0])
        if page.canonicals != [url]:
            raise SystemExit(f"{url}: incorrect canonical: {page.canonicals}")
        missing = {
            HUB,
            *(urljoin(SITE, target) for target in destinations),
        } - page.links
        if missing:
            raise SystemExit(f"{url}: missing links: {', '.join(sorted(missing))}")
    print(f"Verified metadata and navigation for {len(ROUTES)} documentation pages.")


if __name__ == "__main__":
    check(Path("site"))
