import hashlib
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
import shapely

from transport.cloud_export import export_cloud

ROOT = Path(__file__).resolve().parents[1]
CLOUD = ROOT / "exports/cloud"


def test_the_files_have_the_columns_and_coordinates_the_other_tools_expect(tmp_path):
    crash = {
        "crash_id": "80905",
        "year": 2021,
        "month": 2,
        "severity": "Hospitalisation",
        "serious": True,
        "serious_casualties": 3,
        "suburb": "Southport",
        "longitude": 153.394817,
        "latitude": -27.962117,
        "cell_id": "1077_13813",
        "within_current_boundary": True,
    }
    square = shapely.box(538500, 6906500, 539000, 6907000)
    grid = gpd.GeoDataFrame(
        [{"cell_id": "1077_13813", "clipped_area_km2": 0.2, "geometry": square}], crs=7856
    )
    (tmp_path / "monthly.csv").write_text("year,month\n2021,2\n")
    export_cloud(pd.DataFrame([crash]), grid, tmp_path / "monthly.csv", "test", tmp_path / "cloud")

    for name in ("events", "cells"):
        columns = [
            column["name"] for column in json.loads((CLOUD / f"{name}-schema.json").read_text())
        ]
        assert pd.read_csv(tmp_path / f"cloud/{name}.csv").columns.tolist() == columns
    event = pd.read_csv(tmp_path / "cloud/events.csv").iloc[0]
    assert event.longitude_wgs84 == pytest.approx(153.394817, abs=1e-6)
    assert event.latitude_wgs84 == pytest.approx(-27.962117, abs=1e-6)
    # the whole square, although only part of it is inside the city
    outline = shapely.from_wkt(pd.read_csv(tmp_path / "cloud/cells.csv").geometry_wkt[0])
    assert outline.contains(shapely.Point(event.longitude_wgs84, event.latitude_wgs84))
    back = gpd.GeoSeries([outline], crs=4326).to_crs(7856)
    assert back.area[0] == pytest.approx(250_000, rel=1e-3)

    manifest = json.loads((tmp_path / "cloud/load-manifest.json").read_text())
    assert (manifest["events"], manifest["serious_events"]) == (1, 1)
    assert (manifest["cells"], manifest["serious_casualties"]) == (1, 3)
    for name, recorded in manifest["files"].items():
        content = (tmp_path / "cloud" / name).read_bytes()
        assert recorded == {
            "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content),
        }


def test_the_published_files_can_be_made_again(tmp_path):
    if not (ROOT / "data/curated/located.parquet").exists():
        pytest.skip("full snapshot integration; scripts/verify_rebuild.py compares every file")
    export_cloud(
        pd.read_parquet(ROOT / "data/curated/located.parquet"),
        gpd.read_parquet(ROOT / "data/curated/grid.parquet"),
        ROOT / "exports/monthly.csv",
        json.loads((ROOT / "evidence/results.json").read_text())["snapshot_id"],
        tmp_path,
    )
    for name in ("events.csv", "cells.csv", "monthly.csv", "load-manifest.json"):
        assert (tmp_path / name).read_bytes() == (CLOUD / name).read_bytes(), name
