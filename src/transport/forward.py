"""Score the frozen lists on 2025, a year that was finished after they were released.

This sits outside the pipeline on purpose. It keeps its own raw folder and manifest, only reads
the frozen lists and 2024 results, and writes nothing but evidence/forward-2025*.

    python -m transport.forward download
    python -m transport.forward score data/raw/forward-2025/<folder>
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from scipy.stats import binomtest, fisher_exact

from transport import acquire
from transport.acquire import dump, read_snapshot
from transport.ingest import validate
from transport.roads import road_fields
from transport.spatial import locate

YEAR = 2025
BUDGETS = (10, 20, 40)
RAW = "data/raw/forward-2025"
OUTPUT = "evidence/forward-2025"
COLUMNS = [
    "crash_id",
    "year",
    "month",
    "severity",
    "serious",
    "authority",
    "cell_id",
    "longitude_gda2020",
    "latitude_gda2020",
]


def download(root):
    """Save the source's current 2024 and 2025 rows. 2024 shows how far the source was revised."""
    raw = root / RAW / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    raw.mkdir(parents=True)
    sources = []
    rows, metadata = acquire.download_crashes(
        acquire.recorder(raw, sources),
        {
            "Loc_Local_Government_Area": "Gold Coast City",
            "Crash_Year": [str(YEAR - 1), str(YEAR)],
        },
    )
    dump(raw / "manifest.json", acquire.snapshot_manifest(rows, metadata, sources))
    return raw


def crash_table(rows, cells):
    """One row per casualty crash, with its 500 m square and who manages the road."""
    good, bad, _ = validate(rows)
    if len(bad):
        raise ValueError(f"rows failed validation: {bad.reason.value_counts().to_dict()}")
    crashes = good[good.severity != "Property damage only"].merge(
        road_fields(rows)[["crash_id", "authority"]], on="crash_id", validate="one_to_one"
    )
    return pd.DataFrame(locate(crashes, cells)).rename(
        columns={"longitude": "longitude_gda2020", "latitude": "latitude_gda2020"}
    )[COLUMNS]


def interval(hits, total):
    """Share caught with a 95% Wilson interval, in percent."""
    low, high = binomtest(hits, total).proportion_ci(method="wilson")
    return {
        "caught": hits,
        "serious_crashes": total,
        "share_pct": 100 * hits / total,
        "low_pct": 100 * low,
        "high_pct": 100 * high,
    }


def frozen_lists(results, roads):
    own = {m["manager"]: [r["cell_id"] for r in m["own_shortlist"]] for m in roads["by_manager"]}
    return {"all": [r["cell_id"] for r in results["shortlist"]]} | own


def frozen_2024(results, roads):
    """Published 2024 scores as (caught, serious crashes, caught by the all-roads list)."""
    scores = {
        ("all", r["k"]): (r["numerator"], r["denominator"], r["numerator"])
        for r in results["evaluation"]
        if r["method"] == "count"
    }
    for m in roads["by_manager"]:
        for b in m["budgets"]:
            scores[m["manager"], b["k"]] = (
                b["captured_by_own_shortlist"],
                m["holdout_serious"],
                b["captured_by_combined_shortlist"],
            )
    return scores


def own_roads(serious, name):
    """The crashes a list is scored on: all of them, or those on its own kind of road."""
    return serious if name == "all" else serious[serious.authority == name]


def caught(serious, squares):
    return int(serious.cell_id.isin(squares).sum())


def score_lists(serious, lists, before):
    """Each list at each size: 2024 as published, 2025, July to December, and both years."""
    scores, change = [], []
    for name, squares in lists.items():
        year = own_roads(serious, name)
        for k in BUDGETS:
            old = before[name, k]
            new, second_half = (
                (caught(part, squares[:k]), len(part), caught(part, lists["all"][:k]))
                for part in (year, year[year.month >= 7])
            )
            both = [a + b for a, b in zip(old, new, strict=True)]
            periods = {"2024": old, "2025": new, "2025-h2": second_half, "both": both}
            for period, (hits, total, by_all) in periods.items():
                scores.append(
                    {"list": name, "k": k, "period": period}
                    | interval(hits, total)
                    | {"caught_by_all": by_all}
                )
            table = [[hits, total - hits] for hits, total, _ in (old, new)]
            change.append({"list": name, "k": k, "p_value": float(fisher_exact(table).pvalue)})
    return scores, change


def by_year(serious, top, training):
    """Serious crashes in the top squares each year, to show the fall after the ranking years."""
    return [
        {
            "year": int(year),
            "top20_serious": caught(group, top),
            "serious_crashes": len(group),
            "used_to_rank": training[0] <= year <= training[1],
        }
        for year, group in serious.groupby("year")
    ]


def score(root, raw):
    manifest, rows = read_snapshot(raw)
    output = root / f"{OUTPUT}.json"
    if output.exists():
        published = json.loads(output.read_text())["source"]["snapshot_id"]
        if published != manifest["snapshot_id"]:
            raise ValueError(f"{OUTPUT}.json was scored from another download, {published}")
    results = json.loads((root / "evidence/results.json").read_text())
    roads = json.loads((root / "exports/roads.json").read_text())
    cells = pd.read_csv(root / "exports/cloud/cells.csv")
    events = pd.read_csv(root / "exports/cloud/events.csv")
    table = crash_table(rows, cells)
    crashes, revised = table[table.year == YEAR], table[table.year == YEAR - 1]
    # As in the pipeline, a crash without coordinates can't count for or against a list.
    serious = crashes[crashes.serious & crashes.longitude_gda2020.notna()]
    lists, before = frozen_lists(results, roads), frozen_2024(results, roads)
    scores, change = score_lists(serious, lists, before)
    area = {c["k"]: c for c in roads["concentration"]}
    for s in (s for s in scores if s["list"] == "all"):
        s["times_city_average"] = s["share_pct"] / area[s["k"]]["area_share_pct"]
        s["times_active_average"] = s["share_pct"] / area[s["k"]]["active_area_share_pct"]
    metadata = json.loads((raw / "crash_metadata.json").read_text())
    result = {
        "note": "The frozen lists, unchanged, scored on a later year. The 2024 result in evidence/results.json stays the main test.",
        "year": YEAR,
        "lists_from": {
            "snapshot_id": results["snapshot_id"],
            "training_years": roads["training_years"],
        },
        "source": {
            "snapshot_id": manifest["snapshot_id"],
            "retrieved_utc": manifest["sources"][0]["retrieved_utc"],
            "file_last_modified": acquire.crash_resource(metadata)["last_modified"],
            "attribution": "Crash data © State of Queensland (Department of Transport and Main Roads), CC BY 4.0",
            "preliminary": "The publisher calls the latest 12 months preliminary, so these counts may still change.",
        },
        "crashes": {
            "casualty_crashes": len(crashes),
            "serious_crashes": len(serious),
            "serious_by_road_manager": {
                k: int(v) for k, v in serious.authority.value_counts().sort_index().items()
            },
            "missing_coordinates": int(crashes.longitude_gda2020.isna().sum()),
            "serious_outside_grid": int(serious.cell_id.isna().sum()),
        },
        "scores": scores,
        "change_from_2024": change,
        "by_year": by_year(
            pd.concat([events[events.serious], serious]), lists["all"][:20], roads["training_years"]
        ),
        "revision_2024": {
            "casualty_crashes": {
                "frozen": int((events.year == YEAR - 1).sum()),
                "now": len(revised),
            },
            "serious_crashes": {
                "frozen": before["all", 20][1],
                "now": int(revised.serious.sum()),
            },
            "caught_now": {
                str(k): caught(revised[revised.serious], lists["all"][:k]) for k in BUDGETS
            },
        },
        "squares": {
            name: [
                {"cell_id": cell, "serious_crashes": caught(own_roads(serious, name), [cell])}
                for cell in squares
            ]
            for name, squares in lists.items()
        },
    }
    crashes.to_csv(root / f"{OUTPUT}-crashes.csv", index=False)
    dump(root / f"{OUTPUT}-manifest.json", manifest)
    dump(output, result)
    return result


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    if sys.argv[1:] == ["download"]:
        print(download(root).relative_to(root))
    elif len(sys.argv) == 3 and sys.argv[1] == "score":
        for s in score(root, root / sys.argv[2])["scores"]:
            print(
                f"{s['list']:8} top {s['k']}  {s['period']:8} {s['caught']} of {s['serious_crashes']}"
                f"  {s['share_pct']:.1f}% ({s['low_pct']:.1f} to {s['high_pct']:.1f})"
            )
    else:
        raise SystemExit("Use download, or score <raw folder>")
