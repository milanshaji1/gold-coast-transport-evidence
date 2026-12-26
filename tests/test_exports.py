import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest

from transport.exports import export_site, shortlist_table

SHORTLIST_ROW = {
    "cell_id": "1_2",
    "rank": 1,
    "suburbs": "Helensvale, Oxenford",
    "serious_count": 17,
    "holdout_serious_count": 5,
    "density_count": 0,
    "clipped_area_km2": 0.25,
}
ROAD_CELLS = {"1_2": {"roads": ["Pacific Hwy", "Hope Island Rd"], "manager": "state"}}


def export_inputs(tmp_path, roads="test", lists_from="test"):
    source, evidence = tmp_path / "exports", tmp_path / "evidence"
    source.mkdir()
    evidence.mkdir()
    (source / "results.json").write_text(
        json.dumps(
            {"snapshot_id": "test", "monthly": [{"crashes": 7}], "shortlist": [SHORTLIST_ROW]}
        )
    )
    for f in ["boundary.geojson", "shortlist.geojson"]:
        (source / f).write_text('{"type":"FeatureCollection","features":[]}')
    (source / "clusters.geojson").write_text(
        '{"type":"FeatureCollection","features":[],"snapshot_id":"test"}'
    )
    (source / "roads.json").write_text(json.dumps({"snapshot_id": roads, "cells": ROAD_CELLS}))
    (evidence / "source-manifest.json").write_text('{"snapshot_id":"test"}')
    (evidence / "forward-2025.json").write_text(
        json.dumps({"lists_from": {"snapshot_id": lists_from}, "year": 2025})
    )
    (evidence / "sensitivity.json").write_text('{"snapshot_id":"test","ties":[]}')
    return source, evidence


def test_export_preserves_canonical_counts_and_rejects_nan(tmp_path):
    source, evidence = export_inputs(tmp_path)
    export_site(source, tmp_path / "web", evidence)
    assert json.loads((tmp_path / "web/results.json").read_text())["monthly"][0]["crashes"] == 7
    assert pd.read_csv(tmp_path / "web/monthly.csv").crashes.sum() == 7
    shortlist = pd.read_csv(tmp_path / "web/shortlist.csv")
    assert shortlist.cell_id.tolist() == ["1_2"]
    assert "density_count" not in shortlist.columns
    assert (
        "density_count"
        not in json.loads((tmp_path / "web/results.json").read_text())["shortlist"][0]
    )
    assert shortlist.main_roads.tolist() == ["Pacific Hwy & Hope Island Rd"]
    assert shortlist.road_manager.tolist() == ["State-controlled (TMR)"]
    assert json.loads((tmp_path / "web/source-manifest.json").read_text())["snapshot_id"] == "test"
    assert json.loads((tmp_path / "web/forward-2025.json").read_text())["year"] == 2025
    assert json.loads((tmp_path / "web/sensitivity.json").read_text())["ties"] == []
    (source / "results.json").write_text('{"x": NaN}')
    with pytest.raises(ValueError):
        export_site(source, tmp_path / "bad", evidence)


def test_the_site_gets_a_light_city_outline_close_to_the_real_one():
    root = Path(__file__).resolve().parents[1]
    full, light = (
        gpd.read_file(root / folder / "boundary.geojson").to_crs(7856).geometry.iloc[0].exterior
        for folder in ("exports", "site/data")
    )
    assert len(light.coords) < len(full.coords) / 5
    assert full.hausdorff_distance(light) < 20


def test_real_snapshot_exports_reconcile_with_independent_curated_event_counts():
    root = Path(__file__).resolve().parents[1]
    if not (root / "data/curated/crashes.parquet").exists():
        pytest.skip("full snapshot integration; fixtures run in CI")
    f = pd.read_parquet(root / "data/curated/crashes.parquet")
    f = f[f.year.between(2020, 2024)]
    csv = pd.read_csv(root / "exports/monthly.csv")
    r = json.loads((root / "evidence/results.json").read_text())
    assert int(csv.crashes.sum()) == len(f) == 8142
    assert int(csv.serious_crashes.sum()) == int(f.serious.sum()) == 3407
    assert int(csv.serious_casualties.sum()) == int(f.serious_casualties.sum()) == 4079
    geo = json.loads((root / "exports/shortlist.geojson").read_text())
    assert {x["properties"]["cell_id"] for x in geo["features"]} == {
        x["cell_id"] for x in r["shortlist"]
    }


@pytest.mark.parametrize(
    "other, message", [({"roads": "other"}, "road export"), ({"lists_from": "other"}, "2025 check")]
)
def test_export_rejects_files_made_from_another_snapshot(tmp_path, other, message):
    source, evidence = export_inputs(tmp_path, **other)
    with pytest.raises(ValueError, match=message):
        export_site(source, tmp_path / "web", evidence)
    assert not (tmp_path / "web").exists()


def test_shortlist_requires_road_context_for_every_cell():
    with pytest.raises(ValueError, match="road context missing"):
        shortlist_table({"shortlist": [SHORTLIST_ROW]}, {"cells": {}})
