"""The page's own files: nothing blocks it, and shared links show a title, summary and image."""

import base64
import hashlib
from html.parser import HTMLParser
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1] / "site"
URL = "https://milanshaji.com/gold-coast-transport-evidence/"
PAGES = {"index.html": URL, "decision-brief.html": URL + "decision-brief.html"}


class Tags(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.tags = []
        self.feed((SITE / name).read_text())

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def all(self, *names):
        return [attrs for tag, attrs in self.tags if tag in names]


@pytest.mark.parametrize("name", PAGES)
def test_scripts_and_styles_are_our_own_and_never_hold_up_the_page(name):
    page = Tags(name)
    for script in page.all("script"):
        assert "defer" in script or script.get("type") == "module"
    styles = [link for link in page.all("link") if link["rel"] == "stylesheet"]
    for file in [s["src"] for s in page.all("script")] + [s["href"] for s in styles]:
        assert (SITE / file.partition("?")[0]).is_file(), file


def test_leaflet_is_the_official_release_with_its_licence():
    # The hashes Leaflet publishes for 1.9.4.
    official = {
        "leaflet.js": "20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=",
        "leaflet.css": "p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=",
    }
    folder = SITE / "vendor/leaflet-1.9.4"
    for name, expected in official.items():
        digest = hashlib.sha256((folder / name).read_bytes()).digest()
        assert base64.b64encode(digest).decode() == expected
    assert "Volodymyr Agafonkin" in (folder / "LICENSE").read_text()


@pytest.mark.parametrize("name", PAGES)
def test_shared_links_show_a_title_summary_and_image(name):
    page = Tags(name)
    meta = {m.get("property") or m.get("name"): m.get("content") for m in page.all("meta")}
    assert meta["og:url"] == PAGES[name]
    assert {"rel": "canonical", "href": PAGES[name]} in page.all("link")
    assert meta["og:type"] in ("website", "article")
    assert "Gold Coast" in meta["og:title"]
    assert 50 < len(meta["description"]) <= 200 and meta["og:description"] == meta["description"]
    assert meta["twitter:card"] == "summary_large_image"
    assert (meta["og:image:width"], meta["og:image:height"]) == ("1200", "630")
    assert "map" in meta["og:image:alt"].lower()
    assert meta["og:image"].startswith(URL)
    assert (SITE / meta["og:image"].removeprefix(URL)).is_file()
    icon = {"rel": "icon", "href": "/favicon.svg", "type": "image/svg+xml"}
    assert icon in page.all("link")  # The main site serves this file.
