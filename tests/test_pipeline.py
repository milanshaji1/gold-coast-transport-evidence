"""The test year must never influence the settings or the ranking."""

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, box

from transport.pipeline import DESIGN, analyse, choose_settings
from transport.spatial import locate, make_grid

ROOT = Path(__file__).resolve().parents[1]
BUSY, STEADY, QUIET = "1060_13800", "1061_13800", "1063_13803"
SMALL = DESIGN | {"k": 2, "sensitivity_k": [1, 3]}


@pytest.fixture(scope="module")
def grid():
    return make_grid(gpd.GeoDataFrame(geometry=[box(530000, 6900000, 532000, 6902000)], crs=7856))


def crashes(grid, *groups):
    """Serious crashes as (square, year, how many), all at the middle of the square."""
    rows = [(cell, year) for cell, year, n in groups for _ in range(n)]
    middle = [[int(part) * 500 + 250 for part in cell.split("_")] for cell, _ in rows]
    points = gpd.GeoDataFrame(
        {
            "crash_id": [str(i) for i in range(len(rows))],
            "year": [year for _, year in rows],
            "month": 1,
            "severity": "Hospitalisation",
            "serious": True,
            "serious_casualties": 1,
            "geocoded": True,
            "within_current_boundary": True,
            "suburb": "Southport",
        },
        geometry=[Point(xy) for xy in middle],
        crs=7856,
    )
    return locate(points, grid)


HISTORY = [(BUSY, 2020, 5), (BUSY, 2021, 5), (BUSY, 2022, 6), (BUSY, 2023, 5)]
HISTORY += [(STEADY, 2020, 2), (STEADY, 2021, 2), (STEADY, 2022, 2), (STEADY, 2023, 2)]


def test_test_year_crashes_change_the_score_but_never_the_ranking_or_settings(grid):
    # The 2024 crashes fall in a square that was quiet before, so any leak would lift it.
    expected = crashes(grid, *HISTORY, (BUSY, 2024, 1))
    surprise = crashes(grid, *HISTORY, (QUIET, 2024, 30))
    assert choose_settings(expected, grid, SMALL) == choose_settings(surprise, grid, SMALL)
    settings = choose_settings(surprise, grid, SMALL)["selected"]
    a, b = (analyse(points, grid, SMALL, settings) for points in (expected, surprise))
    ranked = [
        [(s["cell_id"], s["serious_count"]) for s in result["shortlist"]] for result in (a, b)
    ]
    assert ranked[0] == ranked[1]
    assert ranked[1][:2] == [(BUSY, 16), (STEADY, 6)]
    assert a["clusters"] == b["clusters"]
    scores = {(r["method"], r["k"]): (r["numerator"], r["denominator"]) for r in b["evaluation"]}
    assert scores["count", 2] == scores["density", 2] == (0, 30)


def test_years_come_from_the_recorded_design(grid):
    points = crashes(grid, *HISTORY, (QUIET, 2024, 30), (STEADY, 2025, 4))
    later = SMALL | {"refit_years": [2024], "holdout_year": 2025}
    result = analyse(points, grid, later, {"eps": 250, "min_samples": 5})
    assert result["shortlist"][0]["cell_id"] == QUIET
    assert result["evaluation"][0]["denominator"] == 4
    settings = choose_settings(points, grid, SMALL | {"fit_years": [2024], "validation_year": 2025})
    assert settings["validation_baseline"]["denominator"] == 4


def test_code_still_uses_the_frozen_design():
    contract = json.loads((ROOT / "evidence/freeze.json").read_text())["contract"]
    assert contract.pop("snapshot_id") and contract.pop("grid_hash")
    assert contract == DESIGN
    used_before_testing = [*DESIGN["fit_years"], *DESIGN["refit_years"], DESIGN["validation_year"]]
    assert DESIGN["holdout_year"] not in used_before_testing


def test_monthly_totals_add_up(grid):
    points = crashes(grid, *HISTORY, (QUIET, 2024, 3))
    monthly = pd.DataFrame(analyse(points, grid, SMALL, {"eps": 250, "min_samples": 5})["monthly"])
    assert monthly.crashes.sum() == len(points)
    assert monthly[monthly.year == 2024].serious_crashes.sum() == 3
