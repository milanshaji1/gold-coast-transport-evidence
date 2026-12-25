"""The 2025 check: the lists stay frozen, and every 2025 figure can be recomputed offline."""

import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest
from pyproj import Transformer
from scipy.stats import binomtest, fisher_exact
from test_ingest import row

from transport import acquire, forward

ROOT = Path(__file__).resolve().parents[1]
TOP, OTHER, UNLISTED = "1060_13800", "1061_13800", "1063_13800"


def crash(number, cell, year, month, severity, authority):
    x, y = (int(part) * 500 + 250 for part in cell.split("_"))
    lon, lat = Transformer.from_crs(7856, 7844, always_xy=True).transform(x, y)
    return row(
        number,
        Crash_Year=str(year),
        Crash_Month=month,
        Crash_Severity=severity,
        Crash_Longitude=str(lon),
        Crash_Latitude=str(lat),
        Crash_Street="Marine Pde",
        Crash_Street_Intersecting=None,
        State_Road_Name=None,
        Crash_Controlling_Authority=authority,
    )


STATE, COUNCIL = "State-controlled", "Locally-controlled"
ROWS = [
    crash(1, TOP, 2025, "January", "Fatal", STATE),
    crash(2, OTHER, 2025, "August", "Hospitalisation", COUNCIL),
    crash(3, UNLISTED, 2025, "September", "Hospitalisation", COUNCIL),
    crash(4, UNLISTED, 2025, "December", "Hospitalisation", STATE),
    crash(5, OTHER, 2025, "October", "Minor injury", COUNCIL),
    crash(6, TOP, 2024, "March", "Hospitalisation", STATE),
    crash(7, UNLISTED, 2024, "March", "Minor injury", STATE),
]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A tiny repository with two listed squares, and an upstream that serves ROWS."""

    def write(name, content):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content))

    write(
        "exports/cloud/cells.csv", f"cell_id,clipped_area_km2\n{TOP},1\n{OTHER},1\n{UNLISTED},2\n"
    )
    write(
        "exports/cloud/events.csv",
        f"year,serious,cell_id\n2021,True,{TOP}\n2022,True,{OTHER}\n2022,False,{TOP}\n2024,True,{TOP}\n",
    )
    write(
        "evidence/results.json",
        {
            "snapshot_id": "frozen",
            "shortlist": [{"cell_id": TOP}, {"cell_id": OTHER}],
            "evaluation": [
                {"method": m, "k": k, "numerator": n, "denominator": 6}
                for k in (10, 20, 40)
                for m, n in (("count", 1), ("density", 0))
            ],
        },
    )
    write(
        "exports/roads.json",
        {
            "training_years": [2021, 2023],
            "concentration": [
                {"k": k, "area_share_pct": 20.0, "active_area_share_pct": 40.0}
                for k in (10, 20, 40)
            ],
            "by_manager": [
                {
                    "manager": manager,
                    "holdout_serious": 2,
                    "own_shortlist": [{"cell_id": cell}],
                    "budgets": [
                        {
                            "k": k,
                            "captured_by_own_shortlist": 1,
                            "captured_by_combined_shortlist": 1,
                        }
                        for k in (10, 20, 40)
                    ],
                }
                for manager, cell in (("council", OTHER), ("state", TOP))
            ],
        },
    )

    def download(url):
        if "package_show" in url:
            resource = {"id": acquire.RESOURCE, "last_modified": "2026-11-17", "hash": "abc"}
            return json.dumps({"result": {"resources": [resource]}}).encode()
        query = parse_qs(urlparse(url).query)
        assert json.loads(query["filters"][0])["Crash_Year"] == ["2024", "2025"]
        page = ROWS[int(query["offset"][0]) :]
        return json.dumps(
            {"success": True, "result": {"total": len(ROWS), "records": page}}
        ).encode()

    monkeypatch.setattr(acquire, "download", download)
    return tmp_path


def files(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def score_of(result, list_name, period, k=20):
    return next(
        s for s in result["scores"] if (s["list"], s["period"], s["k"]) == (list_name, period, k)
    )


def test_download_only_adds_its_own_raw_folder(repo):
    before = files(repo)
    raw = forward.download(repo)
    after = files(repo)
    assert raw.parent == repo / "data/raw/forward-2025"
    assert {name: after[name] for name in before} == before
    assert all(name.startswith("data/raw/forward-2025/") for name in after.keys() - before.keys())


def test_download_stops_if_the_source_changes_part_way(repo, monkeypatch):
    serve, calls = acquire.download, []

    def changing(url):
        calls.append(url)
        content = json.loads(serve(url))
        if "package_show" in url and len(calls) > 1:
            content["result"]["resources"][0]["hash"] = "changed"
        return json.dumps(content).encode()

    monkeypatch.setattr(acquire, "download", changing)
    with pytest.raises(ValueError, match="changed during download"):
        forward.download(repo)
    assert not list(repo.rglob("manifest.json"))


def test_scores_the_frozen_lists_on_the_new_year(repo):
    raw = forward.download(repo)
    before = files(repo)
    result = forward.score(repo, raw)
    after = files(repo)
    # It adds three files and changes nothing that was there.
    assert {name: after[name] for name in before} == before
    assert after.keys() - before.keys() == {
        "evidence/forward-2025.json",
        "evidence/forward-2025-crashes.csv",
        "evidence/forward-2025-manifest.json",
    }
    # Four serious crashes in 2025: one in each listed square and two elsewhere.
    row_2025 = score_of(result, "all", "2025")
    assert (row_2025["caught"], row_2025["serious_crashes"]) == (2, 4)
    assert row_2025["share_pct"] == pytest.approx(50)
    # Wilson interval for 2 of 4, worked by hand.
    assert (row_2025["low_pct"], row_2025["high_pct"]) == pytest.approx((15.0, 85.0), abs=0.01)
    assert row_2025["times_city_average"] == pytest.approx(50 / 20)
    assert row_2025["times_active_average"] == pytest.approx(50 / 40)
    # 2024 comes from the frozen results, not from the revised download.
    row_2024 = score_of(result, "all", "2024")
    assert (row_2024["caught"], row_2024["serious_crashes"]) == (1, 6)
    pooled = score_of(result, "all", "both")
    assert (pooled["caught"], pooled["serious_crashes"]) == (3, 10)
    # January was already in the older file, so July to December is reported on its own.
    later = score_of(result, "all", "2025-h2")
    assert (later["caught"], later["serious_crashes"]) == (1, 3)
    council = score_of(result, "council", "2025")
    assert (council["caught"], council["serious_crashes"], council["caught_by_all"]) == (1, 2, 1)
    # Fisher exact test on 1 of 6 against 2 of 4, worked by hand: 105/210.
    change = next(c for c in result["change_from_2024"] if (c["list"], c["k"]) == ("all", 20))
    assert change["p_value"] == pytest.approx(1 / 2)
    assert result["revision_2024"]["serious_crashes"] == {"frozen": 6, "now": 1}
    assert [r["top20_serious"] for r in result["by_year"]] == [1, 1, 1, 2]


def test_a_second_download_cannot_quietly_replace_the_published_check(repo):
    raw = forward.download(repo)
    forward.score(repo, raw)
    published = files(repo / "evidence")
    forward.score(repo, raw)
    assert files(repo / "evidence") == published
    manifest = json.loads((raw / "manifest.json").read_text())
    extra = raw / "note.json"
    extra.write_text("{}")
    manifest["sources"].append(
        {"file": extra.name, "sha256": hashlib.sha256(extra.read_bytes()).hexdigest()}
    )
    manifest["snapshot_id"] = hashlib.sha256(
        "".join(s["sha256"] for s in manifest["sources"]).encode()
    ).hexdigest()[:16]
    (raw / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="another download"):
        forward.score(repo, raw)
    assert files(repo / "evidence") == published


# The published 2025 figures, recomputed from the committed files with plain pandas.


@pytest.fixture(scope="module")
def published():
    return json.loads((ROOT / "evidence/forward-2025.json").read_text())


@pytest.fixture(scope="module")
def crashes():
    return pd.read_csv(ROOT / "evidence/forward-2025-crashes.csv")


@pytest.fixture(scope="module")
def lists():
    results = json.loads((ROOT / "evidence/results.json").read_text())
    roads = json.loads((ROOT / "exports/roads.json").read_text())
    own = {m["manager"]: [r["cell_id"] for r in m["own_shortlist"]] for m in roads["by_manager"]}
    return {"all": [r["cell_id"] for r in results["shortlist"]], **own}


def test_published_check_scores_the_frozen_lists(published, lists):
    scored = {name: [r["cell_id"] for r in rows] for name, rows in published["squares"].items()}
    assert scored == lists
    frozen = json.loads((ROOT / "evidence/results.json").read_text())
    assert published["lists_from"]["snapshot_id"] == frozen["snapshot_id"]


def test_crash_file_covers_all_of_2025_and_puts_each_crash_in_the_right_square(crashes):
    assert set(crashes.year) == {2025} and set(crashes.month) == set(range(1, 13))
    assert crashes.crash_id.is_unique
    assert (crashes.serious == crashes.severity.isin(["Fatal", "Hospitalisation"])).all()
    x, y = Transformer.from_crs(7844, 7856, always_xy=True).transform(
        crashes.longitude_gda2020, crashes.latitude_gda2020
    )
    square = [f"{int(a // 500)}_{int(b // 500)}" for a, b in zip(x, y, strict=True)]
    assert square == crashes.cell_id.tolist()


@pytest.mark.parametrize("k", [10, 20, 40])
@pytest.mark.parametrize("name", ["all", "council", "state"])
def test_published_2025_scores_recompute_from_the_crash_file(published, crashes, lists, name, k):
    serious = crashes[crashes.serious]
    if name != "all":
        serious = serious[serious.authority == name]
    later = serious[serious.month >= 7]
    old = score_of(published, name, "2024", k)
    expected = {
        "2025": (int(serious.cell_id.isin(lists[name][:k]).sum()), len(serious)),
        "2025-h2": (int(later.cell_id.isin(lists[name][:k]).sum()), len(later)),
    }
    expected["both"] = (
        old["caught"] + expected["2025"][0],
        old["serious_crashes"] + expected["2025"][1],
    )
    for period, (caught, total) in expected.items():
        got = score_of(published, name, period, k)
        assert (got["caught"], got["serious_crashes"]) == (caught, total), period
        assert got["share_pct"] == pytest.approx(100 * caught / total)
        low, high = binomtest(caught, total).proportion_ci(method="wilson")
        assert (got["low_pct"], got["high_pct"]) == pytest.approx((100 * low, 100 * high))
        if name != "all":
            in_all = serious if period == "2025" else later
            if period != "both":
                assert got["caught_by_all"] == in_all.cell_id.isin(lists["all"][:k]).sum()
    caught, total = expected["2025"]
    table = [
        [old["caught"], old["serious_crashes"] - old["caught"]],
        [caught, total - caught],
    ]
    change = next(c for c in published["change_from_2024"] if (c["list"], c["k"]) == (name, k))
    assert change["p_value"] == pytest.approx(fisher_exact(table).pvalue)


def test_published_2024_scores_are_the_frozen_ones(published):
    results = json.loads((ROOT / "evidence/results.json").read_text())
    roads = json.loads((ROOT / "exports/roads.json").read_text())
    for r in (r for r in results["evaluation"] if r["method"] == "count"):
        got = score_of(published, "all", "2024", r["k"])
        assert (got["caught"], got["serious_crashes"]) == (r["numerator"], r["denominator"])
    for m in roads["by_manager"]:
        for b in m["budgets"]:
            got = score_of(published, m["manager"], "2024", b["k"])
            assert got["caught"] == b["captured_by_own_shortlist"]
            assert got["caught_by_all"] == b["captured_by_combined_shortlist"]
            assert got["serious_crashes"] == m["holdout_serious"]


def test_yearly_counts_in_the_top_20_recompute(published, crashes, lists):
    events = pd.read_csv(ROOT / "exports/cloud/events.csv")
    top = lists["all"][:20]
    for r in published["by_year"]:
        year = events[events.year == r["year"]] if r["year"] < 2025 else crashes
        serious = year[year.serious]
        assert r["serious_crashes"] == len(serious)
        assert r["top20_serious"] == serious.cell_id.isin(top).sum()
        assert r["used_to_rank"] == (r["year"] in (2021, 2022, 2023))


def test_july_to_december_was_not_in_the_frozen_snapshot():
    counts = json.loads((ROOT / "evidence/quality.json").read_text())["year_month_counts"]
    assert max((c["year"], c["month"]) for c in counts) == (2025, 6)
