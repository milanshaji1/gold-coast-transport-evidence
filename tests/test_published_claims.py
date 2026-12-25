"""Check the words and numbers we publish against the committed data files.

Everything here runs from files in the repository, so it needs no download.
"""

import calendar
import json
import re
import runpy
from html import unescape
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
BRIEFS = ["docs/decision-brief.md", "site/decision-brief.md", "site/decision-brief.html"]


def prose(name):
    """A document as plain text: no styles, tags or bold markers, and single spaces."""
    text = re.sub(r"<style>.*?</style>|<[^>]+>", " ", (ROOT / name).read_text(), flags=re.S)
    return " ".join(unescape(text).replace("**", "").split())


@pytest.fixture(scope="module")
def events():
    return pd.read_csv(ROOT / "exports/cloud/events.csv")


@pytest.fixture(scope="module")
def roads():
    return json.loads((ROOT / "exports/roads.json").read_text())


@pytest.mark.parametrize("name", BRIEFS)
def test_brief_dates_the_crashes_outside_the_boundary(events, name):
    outside = events[events.serious & ~events.within_current_boundary].sort_values("year")
    when = [f"{calendar.month_name[row.month]} {row.year}" for row in outside.itertuples()]
    assert len(when) == 2 and 2024 not in set(outside.year)
    assert f"Two serious crashes ({when[0]} and {when[1]}) fall just outside" in prose(name)
    assert "2024 denominator" not in prose(name)


def test_site_copies_of_the_brief_are_up_to_date():
    render = runpy.run_path(str(ROOT / "scripts/render_brief.py"))["render"]
    source = (ROOT / "docs/decision-brief.md").read_text()
    assert (ROOT / "site/decision-brief.md").read_text() == source
    assert (ROOT / "site/decision-brief.html").read_text() == render(source)


@pytest.mark.parametrize("name", ["README.md", "site/index.html", *BRIEFS])
def test_area_multiple_says_by_area_and_gives_the_stricter_figure(roads, name):
    row = next(r for r in roads["concentration"] if r["k"] == 20)
    text = prose(name)
    assert f"By area, that is about {row['times_city_average']:.0f} times" in text
    assert f"Against only the {roads['active_squares']['squares']:,} squares" in text
    assert f"about {row['times_active_average']:.0f} times" in text
