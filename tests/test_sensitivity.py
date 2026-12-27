"""How far the scores depend on the tie rule, and on ranking serious crashes only."""

import json
from itertools import combinations
from math import comb
from pathlib import Path

import pandas as pd
import pytest
from test_published_numbers import ranked, years

from transport import sensitivity

ROOT = Path(__file__).resolve().parents[1]


def crashes(**squares):
    """A crash table with this many crashes in each square."""
    return pd.DataFrame({"cell_id": [cell for cell, n in squares.items() for _ in range(n)]})


@pytest.fixture(scope="module")
def published():
    return json.loads((ROOT / "evidence/sensitivity.json").read_text())


@pytest.fixture(scope="module")
def all_years(events):
    later = pd.read_csv(ROOT / "evidence/forward-2025-crashes.csv")
    return pd.concat([events, later])


def test_three_squares_tied_for_the_last_place_give_a_range():
    training = crashes(a=5, b=2, c=2, d=2, e=1)
    test = crashes(a=4, b=1, d=3, e=9)
    assert sensitivity.tie_range(training, test, 2) == {
        "tied_squares": 3,
        "places": 1,
        "low": 4,
        "high": 7,
    }


def test_there_is_no_range_when_every_tied_square_gets_a_place():
    tie = sensitivity.tie_range(crashes(a=5, b=2, c=2, d=1), crashes(a=4, b=1, d=3), 3)
    assert (tie["tied_squares"], tie["places"]) == (2, 2)
    assert tie["low"] == tie["high"] == 5


def test_the_published_file_is_what_the_code_writes(published):
    # It only needs files in this repository, so this runs in CI.
    assert sensitivity.run(ROOT) == published


def test_p_values_are_rounded_so_every_computer_writes_the_same_file(published):
    # The last digits that SciPy returns are different on a Mac and on GitHub's Linux machines.
    for row in published["all_casualty_ranking"]["over_all_years"]:
        assert row["p_value"] == round(row["p_value"], 4)


def test_tie_ranges_cover_every_possible_choice(published, all_years):
    checked = 0
    for tie in published["ties"]:
        serious = all_years[all_years.serious]
        if tie["list"] != "all":
            serious = serious[serious.authority == tie["list"]]
        training = serious[serious.year.between(2021, 2023)].cell_id.value_counts()
        scored = {"2024": [2024], "2025": [2025], "both": [2024, 2025]}[tie["period"]]
        hits = serious[serious.year.isin(scored)].cell_id.value_counts()
        cutoff = sorted(training, reverse=True)[tie["k"] - 1]
        tied = [hits.get(cell, 0) for cell in training.index[training == cutoff]]
        assert len(tied) == tie["tied_squares"]
        assert tie["places"] == tie["k"] - (training > cutoff).sum()
        if comb(len(tied), tie["places"]) > 1000:
            continue
        checked += 1
        certain = sum(hits.get(cell, 0) for cell in training.index[training > cutoff])
        possible = {certain + sum(choice) for choice in combinations(tied, tie["places"])}
        assert (tie["low"], tie["high"]) == (min(possible), max(possible))
    assert checked == 24  # All but the council top 40, which has millions of choices.


def test_ranking_on_all_casualty_crashes_recomputes(published, all_years):
    windows = {2023: (2020, 2022), 2024: (2021, 2023), 2025: (2021, 2023)}
    rows = published["all_casualty_ranking"]["scores"]
    assert [(r["year"], r["k"]) for r in rows] == [(y, k) for k in (10, 20, 40) for y in windows]
    for r in rows:
        test = years(all_years, r["year"], r["year"])
        serious = years(all_years, *windows[r["year"]])
        casualty = all_years[all_years.year.between(*windows[r["year"]])]
        assert r["serious_crashes"] == len(test)
        assert r["all_casualty"] == test.cell_id.isin(ranked(casualty)[: r["k"]]).sum()
        assert r["serious_only"] == test.cell_id.isin(ranked(serious)[: r["k"]]).sum()


def test_the_published_ranking_is_the_one_being_compared(published, results, forward):
    ours = {
        (r["year"], r["k"]): r["serious_only"] for r in published["all_casualty_ranking"]["scores"]
    }
    for r in (r for r in results["evaluation"] if r["method"] == "count"):
        assert ours[2024, r["k"]] == r["numerator"]
    for s in (s for s in forward["scores"] if (s["list"], s["period"]) == ("all", "2025")):
        assert ours[2025, s["k"]] == s["caught"]
