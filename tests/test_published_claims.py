"""Check the words and numbers we publish against the committed data files.

Everything here runs from files in the repository, so it needs no download.
"""

import calendar
import json
import re
import runpy
import tomllib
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


@pytest.fixture(scope="module")
def forward():
    return json.loads((ROOT / "evidence/forward-2025.json").read_text())


def score(forward, list_name, period, k=20):
    return next(
        s for s in forward["scores"] if (s["list"], s["period"], s["k"]) == (list_name, period, k)
    )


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


@pytest.mark.parametrize(
    "name",
    ["site/index.html", "site/app.js", "scripts/render_brief.py", "site/decision-brief.html"],
)
def test_page_files_carry_the_project_version(name):
    """Browsers cache these files, so a stale ?v= can mix old scripts with new data."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert set(re.findall(r"\?v=([\w.]+)", (ROOT / name).read_text())) == {version}


@pytest.mark.parametrize("name", ["README.md", "site/index.html", *BRIEFS])
def test_area_multiple_says_by_area_and_gives_the_stricter_figure(roads, name):
    row = next(r for r in roads["concentration"] if r["k"] == 20)
    text = prose(name)
    assert f"By area, that is about {row['times_city_average']:.0f} times" in text
    assert f"Against only the {roads['active_squares']['squares']:,} squares" in text
    assert f"about {row['times_active_average']:.0f} times" in text


@pytest.mark.parametrize("name", ["README.md", *BRIEFS])
def test_2025_is_reported_beside_2024(forward, name):
    text = prose(name).replace(" / ", " of ")
    for list_name in ("all", "council", "state"):
        for period in ("2024", "2025", "both"):
            s = score(forward, list_name, period)
            assert f"{s['caught']} of {s['serious_crashes']:,} ({s['share_pct']:.1f}%" in text
        s = score(forward, list_name, "both")
        assert f"{s['low_pct']:.1f} to {s['high_pct']:.1f}%" in text


@pytest.mark.parametrize("name", ["README.md", "site/index.html", *BRIEFS])
def test_the_2025_fall_is_stated_and_explained(forward, name):
    text = prose(name)
    old, new = (score(forward, "all", period) for period in ("2024", "2025"))
    assert new["share_pct"] < old["share_pct"]
    assert f"from {old['share_pct']:.1f}% to {new['share_pct']:.1f}%" in text
    p_value = next(
        c["p_value"] for c in forward["change_from_2024"] if (c["list"], c["k"]) == ("all", 20)
    )
    assert p_value > 0.05 and f"p = {p_value:.2f}" in text
    years = {r["year"]: r["top20_serious"] for r in forward["by_year"]}
    picked = sum(years[y] for y in (2021, 2022, 2023)) / 3
    assert (
        f"{picked:.0f} serious crashes a year in 2021–2023, the years used to pick them, "
        f"then {years[2024]} in 2024 and {years[2025]} in 2025" in text
    )
    # The part nobody could have seen, the preliminary year and the revised 2024 count.
    s = score(forward, "all", "2025-h2")
    assert f"{s['caught']} of {s['serious_crashes']} ({s['share_pct']:.1f}%)" in text
    assert "July to December 2025" in text and "preliminary" in text
    revised = forward["revision_2024"]["serious_crashes"]
    assert f"from {revised['frozen']} to {revised['now']}" in text
    assert "six months of 2025, so 2025 is left out" not in text


def test_methods_quotes_the_smallest_p_value(forward):
    smallest = min(c["p_value"] for c in forward["change_from_2024"])
    assert len(forward["change_from_2024"]) == 9
    assert f"the smallest of the nine p values is {smallest:.2f}" in prose("docs/methods.md")
