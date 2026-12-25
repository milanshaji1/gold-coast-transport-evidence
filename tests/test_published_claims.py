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

import pytest

from transport.pipeline import DESIGN

ROOT = Path(__file__).resolve().parents[1]
BRIEFS = ["docs/decision-brief.md", "site/decision-brief.md", "site/decision-brief.html"]
NOTES = ["methods", "platforms", "sources", "quality-checks", "mcp-tools"]
NUMBER = r"\d[\d,]*(?:\.\d+)?"


def prose(name):
    """A document as plain text: no styles, tags or bold markers, and single spaces."""
    text = re.sub(r"<style>.*?</style>|<[^>]+>", " ", (ROOT / name).read_text(), flags=re.S)
    return " ".join(unescape(text).replace("**", "").split())


def score(forward, list_name, period, k=20):
    return next(
        s for s in forward["scores"] if (s["list"], s["period"], s["k"]) == (list_name, period, k)
    )


def numbers(text):
    return tuple(float(n.replace(",", "")) for n in re.findall(NUMBER, text))


def close_to_any(text, values):
    """Whether a printed figure is one of the values at the precision it is printed to."""
    decimals = len(text.partition(".")[2])
    return any(f"{value:.{decimals}f}" == text for value in values)


@pytest.fixture(scope="module")
def known(events, results, roads, forward, sensitivity):
    """Every count, share and multiple that the data files support."""

    def read(name):
        return json.loads((ROOT / name).read_text())

    yearly = events.groupby("year").agg(
        crashes=("crash_id", "size"),
        serious=("serious", "sum"),
        people=("serious_casualties", "sum"),
    )
    fatal = events[(events.year == 2024) & (events.severity == "Fatal")]
    quality, revised = results["quality"], forward["revision_2024"]
    managers = roads["managers"]
    evaluation, scores, area = results["evaluation"], forward["scores"], roads["concentration"]
    counts = {(r["numerator"], r["denominator"]) for r in evaluation}
    for s in scores:
        counts |= {(s[key], s["serious_crashes"]) for key in ("caught", "caught_by_all")}
    for r in sensitivity["all_casualty_ranking"]["scores"]:
        counts |= {(r[key], r["serious_crashes"]) for key in ("all_casualty", "serious_only")}
    counts |= {
        (managers["shortlist_cells"]["state"], roads["k"]),
        tuple(yearly.crashes),
        tuple(yearly.loc[2024]),
        (len(fatal), int(fatal.serious.sum()), int(fatal.serious_casualties.sum())),
        tuple(DESIGN["eps_candidates"]),
        tuple(DESIGN["min_samples_candidates"]),
    }
    for name in ("final-tool-results", "final-tool-results-original-scoring"):
        tools = read(f"evidence/ai/{name}.json")
        counts.add((tools["passed"], tools["cases"]))
    shares = [r["capture_pct"] for r in evaluation] + [s["share_pct"] for s in scores]
    shares += [100 * managers[key]["state_share"] for key in managers if "training" in key]
    shares += [r["area_share_pct"] for r in area if r["k"] == 20]
    shares += [100 * results["uncertainty"]["training_zero_fraction"]]
    shares += [80, 90, 95]  # The uncertainty model's rejection rule and the interval levels.
    shares += [0, 10, 20]  # The scale above the intervals on the page.
    multiples = [r[key] for r in area for key in r if key.startswith("times") and r["k"] == 20]
    for s in (s for s in scores if (s["list"], s["k"]) == ("all", 20)):
        multiples += [s["times_city_average"], s["times_active_average"]]
    return {
        "counts": counts,
        "shares": shares,
        "intervals": [(s["low_pct"], s["high_pct"]) for s in scores],
        "multiples": multiples,
        "totals": [
            quality["analysis_crashes"],
            quality["serious_crashes"],
            quality["serious_casualties"],
            quality["grid_cells"],
            read("evidence/quality.json")["accepted_rows"],
            read("evidence/forward-2025-manifest.json")["row_count"],
            roads["active_squares"]["squares"],
            roads["total_area_km2"],
            forward["crashes"]["casualty_crashes"],
            *revised["casualty_crashes"].values(),
            *yearly.crashes,
            *(s["serious_crashes"] for s in scores),
        ],
    }


@pytest.mark.parametrize(
    "name", ["README.md", "site/index.html", *BRIEFS, *(f"docs/{n}.md" for n in NOTES)]
)
def test_every_figure_in_the_text_comes_from_the_data(known, name):
    text = prose(name)
    counts = re.findall(rf"(?<![\d.,]){NUMBER}(?:(?: of (?:the |top )*| ?/ ?){NUMBER})+", text)
    assert [c for c in counts if numbers(c) not in known["counts"]] == []
    shares = re.findall(rf"({NUMBER})%", text)
    ends = {high for _, high in re.findall(rf"({NUMBER}) to ({NUMBER})%", text)}
    assert [s for s in shares if s not in ends and not close_to_any(s, known["shares"])] == []
    for pair in re.findall(rf"({NUMBER}) to ({NUMBER})%", text):
        assert any(
            all(close_to_any(end, [value]) for end, value in zip(pair, interval, strict=True))
            for interval in known["intervals"]
        ), pair
    multiples = re.findall(rf"({NUMBER}) times", text)
    assert [m for m in multiples if not close_to_any(m, known["multiples"])] == []
    totals = [n.replace(",", "") for n in re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", text)]
    assert [t for t in totals if not close_to_any(t, known["totals"])] == []


@pytest.mark.parametrize("name", ["README.md", *BRIEFS])
def test_the_main_2024_result_is_stated_correctly(results, roads, name):
    text = prose(name).replace("of the ", "of ")
    scores = {(r["method"], r["k"]): r for r in results["evaluation"]}
    top, area = scores["count", 20], next(r for r in roads["concentration"] if r["k"] == 20)
    assert f"{area['area_share_pct']:.2f}% of city" in text.replace("the ", "")
    assert (
        f"held {top['numerator']} of {top['denominator']} serious crashes in 2024"
        f" ({top['capture_pct']:.1f}%)" in text
    )
    assert f"would hold about {area['expected_if_spread_by_area']:.1f}." in text
    council = next(m for m in roads["by_manager"] if m["manager"] == "council")
    own = next(b for b in council["budgets"] if b["k"] == 20)
    assert (
        f"caught {own['captured_by_own_shortlist']} of {council['holdout_serious']} serious "
        "crashes on council roads in 2024, "
        f"against {own['captured_by_combined_shortlist']} for the combined list" in text
    )


@pytest.mark.parametrize("name", BRIEFS)
def test_the_method_table_matches_the_2024_result(results, name):
    text = prose(name).replace("|", " ")
    for method, label in {"count": "Simple counts", "density": "DBSCAN clustering"}.items():
        row = " ".join(
            f"{r['numerator']} / {r['denominator']} ({r['capture_pct']:.2f}%)"
            for r in results["evaluation"]
            if r["method"] == method
        )
        assert f"{label} {row}" in " ".join(text.split())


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
    [
        "site/index.html",
        "site/app.js",
        "site/map.js",
        "scripts/render_brief.py",
        "site/decision-brief.html",
    ],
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


def tie(sensitivity, list_name, period, k=20):
    return next(
        t for t in sensitivity["ties"] if (t["list"], t["period"], t["k"]) == (list_name, period, k)
    )


@pytest.mark.parametrize("name", ["README.md", "site/index.html", *BRIEFS])
def test_scores_that_depend_on_a_tie_say_so(forward, sensitivity, name):
    text = prose(name)
    first, later = (tie(sensitivity, "council", year) for year in ("2024", "2025"))
    assert first["tied_squares"] > first["places"]
    assert f"the council list would catch {first['low']} to {first['high']} in 2024" in text
    assert f"{later['low']} to {later['high']} in 2025" in text
    first, later = (tie(sensitivity, "state", year) for year in ("2024", "2025"))
    ranges = f"{first['low']} to {first['high']} and {later['low']} to {later['high']}"
    assert f"the state list {ranges}" in text
    if name != "site/index.html":
        words = {2: "two", 4: "four"}
        council, state = (tie(sensitivity, which, "2024") for which in ("council", "state"))
        tied = (
            f"list, {council['tied_squares']} squares tie for the last {words[council['places']]}"
        )
        assert f"On the council {tied} places." in text
        tied = f"list, {state['tied_squares']} tie for the last {words[state['places']]}"
        assert f"On the state {tied}." in text
        assert "Even the lowest beats the all-roads list on the same roads" in text
        for which in ("council", "state"):
            for year in ("2024", "2025"):
                all_roads = score(forward, which, year)["caught_by_all"]
                assert tie(sensitivity, which, year)["low"] > all_roads
    main = tie(sensitivity, "all", "2024")
    assert main["tied_squares"] == main["places"] and "The all-roads top 20 has no tie" in text


@pytest.mark.parametrize("name", BRIEFS)
def test_the_brief_gives_the_tie_range_for_10_and_40_squares(sensitivity, name):
    ten, forty = (tie(sensitivity, "all", "2024", k) for k in (10, 40))
    ranges = f"{ten['low']} to {ten['high']} and {forty['low']} to {forty['high']}"
    assert f"could have been {ranges}" in prose(name)


def test_methods_table_of_ties_matches_the_data(forward, sensitivity):
    text = prose("docs/methods.md")
    for list_name, label in {"all": "All roads", "council": "Council", "state": "State"}.items():
        for k in (10, 20, 40):
            cells = []
            for period in ("2024", "2025", "both"):
                t, caught = (
                    tie(sensitivity, list_name, period, k),
                    score(forward, list_name, period, k),
                )
                spread = "" if t["low"] == t["high"] else f" ({t['low']} to {t['high']})"
                cells.append(f"{caught['caught']}{spread}")
            tied = t["tied_squares"] > t["places"]
            tie_cell = f"{t['tied_squares']} for {t['places']}" if tied else "none"
            assert f"| {label} | {k} | {tie_cell} | {' | '.join(cells)} |" in text


def test_the_later_comparison_with_all_casualty_crashes_matches_the_data(sensitivity):
    found, text = sensitivity["all_casualty_ranking"], prose("docs/methods.md")
    for k in (10, 20, 40):
        years = [r for r in found["scores"] if r["k"] == k]
        cells = " | ".join(f"{r['all_casualty']} against {r['serious_only']}" for r in years)
        assert f"| {k} | {cells} |" in text
    assert sum(r["all_casualty"] > r["serious_only"] for r in found["scores"]) == 8
    assert "ahead in eight of the nine comparisons" in text
    p_values = {r["k"]: r["p_value"] for r in found["over_all_years"]}
    assert f"the smallest of the three p values is {min(p_values.values()):.2f}" in text
    top = [r for r in found["scores"] if r["k"] == 20]
    ours, theirs = ([r[key] for r in top] for key in ("serious_only", "all_casualty"))
    for name in BRIEFS:
        text = prose(name)
        assert (
            f"caught {theirs[0]} serious crashes in 2023, {theirs[1]} in 2024 and {theirs[2]} in "
            f"2025, against {ours[0]}, {ours[1]} and {ours[2]}" in text
        )
        assert f"(p = {p_values[20]:.2f})" in text


def test_methods_quotes_the_smallest_p_value(forward):
    smallest = min(c["p_value"] for c in forward["change_from_2024"])
    assert len(forward["change_from_2024"]) == 9
    assert f"the smallest of the nine p values is {smallest:.2f}" in prose("docs/methods.md")
