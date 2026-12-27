"""The CSV files that Power BI and BigQuery read, and the hashes that identify them."""

import hashlib
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from transport.spatial import CRS

EVENT_COLUMNS = [
    "crash_id",
    "year",
    "month",
    "severity",
    "serious",
    "serious_casualties",
    "cell_id",
    "within_current_boundary",
]


def event_table(located, snapshot_id):
    """One row per crash. The saved table has no geometry, so the points are made again."""
    points = gpd.points_from_xy(located.longitude, located.latitude, crs=7844)
    points = points.to_crs(CRS).to_crs(4326)
    return located[EVENT_COLUMNS].assign(
        longitude_wgs84=points.x, latitude_wgs84=points.y, snapshot_id=snapshot_id
    )


def cell_table(grid, snapshot_id):
    """One row per square: its area inside the city, and its full outline to about 10 cm."""
    return pd.DataFrame(
        {
            "cell_id": grid.cell_id,
            "clipped_area_km2": grid.clipped_area_km2,
            "geometry_wkt": shapely.to_wkt(grid.to_crs(4326).geometry, rounding_precision=6),
            "snapshot_id": snapshot_id,
        }
    )


def export_cloud(located, grid, monthly, snapshot_id, target):
    contents = {
        "monthly.csv": Path(monthly).read_text(),
        "events.csv": event_table(located, snapshot_id).to_csv(index=False),
        "cells.csv": cell_table(grid, snapshot_id).to_csv(index=False),
    }
    manifest = {
        "snapshot_id": snapshot_id,
        "events": len(located),
        "cells": len(grid),
        "serious_events": int(located.serious.sum()),
        "serious_casualties": int(located.serious_casualties.sum()),
        "projection": f"EPSG:{CRS} to EPSG:4326",
        "cell_geometry": "full 500m grid square; clipped area retained separately",
        "files": {
            name: {
                "sha256": hashlib.sha256(content.encode()).hexdigest(),
                "bytes": len(content.encode()),
            }
            for name, content in contents.items()
        },
    }
    contents["load-manifest.json"] = json.dumps(manifest, indent=2) + "\n"
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for name, content in contents.items():
        (target / name).write_text(content)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    export_cloud(
        pd.read_parquet(root / "data/curated/located.parquet"),
        gpd.read_parquet(root / "data/curated/grid.parquet"),
        root / "exports/monthly.csv",
        json.loads((root / "evidence/results.json").read_text())["snapshot_id"],
        root / "exports/cloud",
    )
