"""Recompute the published results from the committed CSV files.

The full rebuild needs the raw data archive, so CI can't run it. These checks need no download.
They use plain pandas rather than the project's own code, except for DBSCAN.
"""

import hashlib
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest

from transport.analysis import capture, rank_cells
from transport.exports import export_site

ROOT = Path(__file__).resolve().parents[1]
CLOUD = ROOT / "exports/cloud"


def read(name):
    return json.loads((ROOT / name).read_text())


@pytest.fixture(scope="module")
def area():
    return pd.read_csv(CLOUD / "cells.csv").set_index("cell_id").clipped_area_km2


def years(events, first, last):
    return events[events.serious & events.year.between(first, last)]


def ranked(crashes):
    """Squares by number of crashes, then square ID."""
    counts = crashes.groupby("cell_id").size().reset_index(name="crashes")
    return counts.sort_values(["crashes", "cell_id"], ascending=[False, True]).cell_id.tolist()


def test_cloud_files_match_their_recorded_hashes():
    for name, recorded in read("exports/cloud/load-manifest.json")["files"].items():
        assert hashlib.sha256((CLOUD / name).read_bytes()).hexdigest() == recorded["sha256"], name


def test_totals_recompute(events, area, results):
    quality = results["quality"]
    assert quality["analysis_crashes"] == len(events)
    assert quality["serious_crashes"] == events.serious.sum()
    assert quality["serious_casualties"] == events.serious_casualties.sum()
    assert quality["grid_cells"] == len(area)
    outside = events[events.serious & ~events.within_current_boundary]
    assert quality["serious_outside_current_boundary"] == len(outside)
    keys = ["year", "month", "severity"]
    totals = events.groupby(keys).agg(
        crashes=("crash_id", "size"),
        serious_crashes=("serious", "sum"),
        serious_casualties=("serious_casualties", "sum"),
    )
    published = pd.DataFrame(results["monthly"]).set_index(keys)[totals.columns]
    pd.testing.assert_frame_equal(totals, published, check_dtype=False)


def test_ranking_and_2024_scores_recompute(events, area, results):
    train, test = years(events, 2021, 2023), years(events, 2024, 2024)
    order = ranked(train)
    shortlist = pd.DataFrame(results["shortlist"])
    assert shortlist.cell_id.tolist() == order[:40]
    for row in shortlist.itertuples():
        assert row.serious_count == (train.cell_id == row.cell_id).sum()
        assert row.holdout_serious_count == (test.cell_id == row.cell_id).sum()
    previous = ranked(years(events, 2020, 2022))
    rows = [r for r in results["evaluation"] if r["method"] == "count"]
    assert [r["k"] for r in rows] == [10, 20, 40]
    for r in rows:
        top = order[: r["k"]]
        assert (r["numerator"], r["denominator"]) == (test.cell_id.isin(top).sum(), len(test))
        assert r["capture_pct"] == pytest.approx(100 * r["numerator"] / r["denominator"])
        assert r["clipped_area_km2"] == pytest.approx(area[top].sum())
        assert r["validation_refit_overlap"] == len(set(top) & set(previous[: r["k"]]))


def test_clustering_scores_recompute(events, area, results):
    points = gpd.GeoDataFrame(
        events,
        geometry=gpd.points_from_xy(events.longitude_wgs84, events.latitude_wgs84),
        crs=4326,
    ).to_crs(7856)
    settings = read("evidence/freeze.json")["selected"]
    ranking = rank_cells(points[points.year.between(2021, 2023)], area.reset_index(), **settings)
    for r in (r for r in results["evaluation"] if r["method"] == "density"):
        again = capture(ranking, points[points.year == 2024], r["k"])
        assert (r["numerator"], r["denominator"]) == (again["numerator"], again["denominator"])


def test_road_manager_lists_and_scores_recompute(events, results, roads):
    train, test = years(events, 2021, 2023), years(events, 2024, 2024)
    combined = [s["cell_id"] for s in results["shortlist"]]
    assert [m["manager"] for m in roads["by_manager"]] == ["council", "state"]
    for m in roads["by_manager"]:
        own_train = train[train.authority == m["manager"]]
        own_test = test[test.authority == m["manager"]]
        own = ranked(own_train)[:40]
        assert [r["cell_id"] for r in m["own_shortlist"]] == own
        for r in m["own_shortlist"]:
            assert r["training_serious"] == (own_train.cell_id == r["cell_id"]).sum()
            assert r["holdout_serious"] == (own_test.cell_id == r["cell_id"]).sum()
        assert m["holdout_serious"] == len(own_test)
        for b in m["budgets"]:
            assert b["captured_by_own_shortlist"] == own_test.cell_id.isin(own[: b["k"]]).sum()
            in_combined = own_test.cell_id.isin(combined[: b["k"]]).sum()
            assert b["captured_by_combined_shortlist"] == in_combined


def test_who_manages_the_top_20_recomputes(events, results, roads):
    train = years(events, 2021, 2023)
    train = train[train.authority != "not_coded"]
    top = [s["cell_id"] for s in results["shortlist"][:20]]
    state_share = {c: (train[train.cell_id == c].authority == "state").mean() for c in top}
    managers = roads["managers"]
    assert managers["shortlist_cells"] == {
        "state": sum(s >= 2 / 3 for s in state_share.values()),
        "council": sum(s <= 1 / 3 for s in state_share.values()),
        "mixed": sum(1 / 3 < s < 2 / 3 for s in state_share.values()),
    }
    in_top = train[train.cell_id.isin(top)]
    for name, crashes in {"shortlist_training": in_top, "citywide_training": train}.items():
        assert managers[name]["state_share"] == pytest.approx((crashes.authority == "state").mean())


def test_area_comparison_recomputes(events, area, results, roads):
    order = [s["cell_id"] for s in results["shortlist"]]
    test = years(events, 2024, 2024)
    active = events[events.year.between(2020, 2023)].cell_id.unique()
    published = roads["active_squares"]
    assert published["squares"] == len(active)
    assert published["area_km2"] == pytest.approx(area[active].sum())
    assert published["holdout_serious"] == test.cell_id.isin(active).sum()
    for r in roads["concentration"]:
        top = order[: r["k"]]
        share, active_share = (
            area[top].sum() / whole for whole in (area.sum(), area[active].sum())
        )
        caught = test.cell_id.isin(top).mean()
        assert r["area_share_pct"] == pytest.approx(100 * share)
        assert r["times_city_average"] == pytest.approx(caught / share)
        assert r["expected_if_spread_by_area"] == pytest.approx(len(test) * share)
        assert r["times_active_average"] == pytest.approx(caught / active_share)


def test_site_data_is_exactly_what_the_export_writes(tmp_path):
    export_site(ROOT / "exports", tmp_path, ROOT / "evidence")
    written = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert {p.name: p.read_bytes() for p in (ROOT / "site/data").iterdir()} == written


def test_exported_results_are_the_frozen_results(results):
    assert read("exports/results.json") == results
