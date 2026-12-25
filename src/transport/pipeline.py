"""Two explicit commands: freeze on validation, then evaluate untouched 2024."""

import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

from transport.acquire import dump, read_snapshot
from transport.analysis import capture, rank_cells
from transport.evaluate import uncertainty, verify_freeze
from transport.ingest import validate
from transport.spatial import SIZE, locate, make_grid

# The study design. evidence/freeze.json records it, and every year filter reads it from here.
DESIGN = {
    "grid_size_m": SIZE,
    "origin": [0, 0],
    "fit_years": [2020, 2021, 2022],
    "validation_year": 2023,
    "refit_years": [2021, 2022, 2023],
    "holdout_year": 2024,
    "k": 20,
    "sensitivity_k": [10, 40],
    "denominator": "All geocoded source-LGA serious crashes, including boundary disagreements",
    "baseline_tie": "serious_count DESC, cell_id ASC",
    "dbscan_tie": "density_count DESC, serious_count DESC, cell_id ASC",
    "eps_candidates": [100, 250, 500],
    "min_samples_candidates": [5, 10],
}
PERIOD = [DESIGN["fit_years"][0], DESIGN["holdout_year"]]


def spatial_quality(pts):
    located = pts.geocoded
    outside = located & ~pts.within_current_boundary
    return {
        "missing_coordinates": int((~located).sum()),
        "outside_current_boundary": int(outside.sum()),
        "serious_outside_current_boundary": int((pts.serious & outside).sum()),
        "serious_outside_grid": int((pts.serious & located & pts.cell_id.isna()).sum()),
    }


def load(root):
    raw = root / Path((root / "evidence/snapshot-path.txt").read_text().strip())
    manifest, rows = read_snapshot(raw)
    expected, _, _ = validate(rows)
    f = pd.read_parquet(root / "data/curated/crashes.parquet")
    try:
        pd.testing.assert_frame_equal(f, expected, check_exact=True)
    except AssertionError as exc:
        raise ValueError("curated data differs from manifested source derivation") from exc
    if "boundary.json" not in {source["file"] for source in manifest["sources"]}:
        raise ValueError("boundary absent from source manifest")
    boundary = gpd.read_file(raw / "boundary.json")
    if boundary.crs is None or boundary.crs.to_epsg() != 7844:
        raise ValueError("boundary CRS not declared GDA2020")
    grid = make_grid(boundary)
    f = f[f.year.between(*PERIOD) & (f.severity != "Property damage only")].copy()
    pts = locate(f, grid)
    area = boundary.to_crs(7856).geometry.union_all()
    pts["within_current_boundary"] = pts.geometry.covered_by(area)
    grid_hash = hashlib.sha256(
        b"".join(grid.geometry.to_wkb()) + "|".join(grid.cell_id).encode()
    ).hexdigest()
    contract = {"snapshot_id": manifest["snapshot_id"], "grid_hash": grid_hash} | DESIGN
    return pts, grid, boundary, contract


def choose_settings(pts, grid, design):
    """Pick the DBSCAN settings on the validation year. The test year is never used."""
    train = pts[pts.year.isin(design["fit_years"])]
    val = pts[pts.year == design["validation_year"]]
    k = design["k"]
    candidates = [
        {
            "eps": eps,
            "min_samples": min_samples,
            **capture(rank_cells(train, grid, eps, min_samples), val, k),
        }
        for eps in design["eps_candidates"]
        for min_samples in design["min_samples_candidates"]
    ]
    best = sorted(candidates, key=lambda c: (-c["numerator"], c["eps"], -c["min_samples"]))[0]
    return {
        "selected": {"eps": best["eps"], "min_samples": best["min_samples"]},
        "validation_candidates": candidates,
        "validation_baseline": capture(rank_cells(train, grid), val, k),
    }


def freeze(root):
    pts, grid, boundary, contract = load(root)
    record = {"contract": contract} | choose_settings(pts, grid, contract)
    path = root / "evidence/freeze.json"
    if path.exists():
        verify_freeze(json.loads(path.read_text()), record)
    else:
        dump(path, record)
    print(
        {
            "frozen": record["selected"],
            "grid_cells": len(grid),
            "validation_baseline": record["validation_baseline"],
        }
    )


def analyse(pts, grid, design, settings):
    """Rank squares on the refit years, then score them on the test year. Reads no files."""
    train = pts[pts.year.isin(design["refit_years"])]
    test = pts[pts.year == design["holdout_year"]]
    earlier = pts[pts.year.isin(design["fit_years"])]
    budgets = sorted([design["k"], *design["sensitivity_k"]])
    baseline = rank_cells(train, grid)
    density = rank_cells(train, grid, **settings)
    results = {"evaluation": [], "clusters": density.attrs["clusters"]}
    for method, r, previous in [
        ("count", baseline, rank_cells(earlier, grid)),
        ("density", density, rank_cells(earlier, grid, **settings)),
    ]:
        for k in budgets:
            results["evaluation"].append(
                {
                    "method": method,
                    **capture(r, test, k),
                    "validation_refit_overlap": len(
                        set(r.head(k).cell_id) & set(previous.head(k).cell_id)
                    ),
                }
            )
    ids = grid.cell_id
    tr = baseline.set_index("cell_id").reindex(ids).serious_count.to_numpy()
    te = test[test.serious].groupby("cell_id").size().reindex(ids, fill_value=0).to_numpy()
    results["uncertainty"] = uncertainty(tr, te)
    results["uncertainty"].pop("posterior_means", None)
    results["quality"] = {
        "analysis_crashes": len(pts),
        "serious_crashes": int(pts.serious.sum()),
        "serious_casualties": int(pts.serious_casualties.sum()),
        **spatial_quality(pts),
        "grid_cells": len(grid),
    }
    selected = baseline.head(max(budgets)).copy()
    selected["rank"] = range(1, len(selected) + 1)
    names = (
        train[train.serious]
        .groupby("cell_id")
        .suburb.agg(lambda s: ", ".join(s.value_counts().head(2).index))
    )
    selected["suburbs"] = selected.cell_id.map(names).fillna("No training events")
    selected["holdout_serious_count"] = (
        selected.cell_id.map(test[test.serious].groupby("cell_id").size()).fillna(0).astype(int)
    )
    results["shortlist"] = selected.to_dict("records")
    # Full metric outputs share a single canonical aggregation; no BI-specific recreation.
    monthly = pts.groupby(["year", "month", "severity"], as_index=False).agg(
        crashes=("crash_id", "size"),
        serious_crashes=("serious", "sum"),
        serious_casualties=("serious_casualties", "sum"),
    )
    results["monthly"] = monthly.to_dict("records")
    return results


def run_analysis(input_dir, output_dir):
    root = Path(input_dir)
    out = Path(output_dir)
    out.mkdir(exist_ok=True)
    frozen = json.loads((root / "evidence/freeze.json").read_text())
    pts, grid, boundary, contract = load(root)
    verify_freeze(frozen["contract"], contract)
    results = {
        "snapshot_id": contract["snapshot_id"],
        "freeze_sha256": hashlib.sha256((root / "evidence/freeze.json").read_bytes()).hexdigest(),
        "period": PERIOD,
        "primary_method": "count baseline",
    } | analyse(pts, grid, contract, frozen["selected"])
    for month in results["monthly"]:
        month["snapshot_id"] = contract["snapshot_id"]
    final = root / "evidence/results.json"
    if final.exists():
        verify_freeze(json.loads(final.read_text()), results)
    else:
        dump(final, results)
    pd.DataFrame(results["monthly"]).to_csv(out / "monthly.csv", index=False)
    # density_count is a DBSCAN field and is always 0 for the count ranking, so it is
    # kept in results.json (frozen) but left out of the shortlist files.
    published = pd.DataFrame(results["shortlist"]).drop(columns="density_count")
    published.to_csv(out / "shortlist.csv", index=False)
    pts.drop(columns="geometry").to_parquet(root / "data/curated/located.parquet", index=False)
    g = grid.merge(published, on=["cell_id", "clipped_area_km2"]).to_crs(4326)
    g.to_file(out / "shortlist.geojson", driver="GeoJSON")
    boundary.to_crs(4326).to_file(out / "boundary.geojson", driver="GeoJSON")
    grid.to_parquet(root / "data/curated/grid.parquet", index=False)
    dump(out / "results.json", results)
    print({k: v for k, v in results.items() if k in ["quality", "evaluation", "uncertainty"]})
    return results


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    if sys.argv[1] == "freeze":
        freeze(root)
    elif sys.argv[1] == "evaluate":
        run_analysis(root, root / "exports")
    else:
        raise SystemExit("Use freeze or evaluate")
