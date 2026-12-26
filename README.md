# Gold Coast serious crash hotspots

**[Open the dashboard](https://milanshaji.com/gold-coast-transport-evidence/)** · [Read the decision brief](https://milanshaji.com/gold-coast-transport-evidence/decision-brief.html) · [Download the data release](https://github.com/milanshaji1/gold-coast-transport-evidence/releases/tag/v1.0.0)

![Dashboard showing the top 20 crash squares on a Gold Coast street map](evidence/platforms/dashboard-desktop.jpg)

## The question

If the City of Gold Coast could only investigate a handful of places for road safety, where should it start?

## What I did

- Took every police-reported casualty crash on the Gold Coast from 2020 to 2024: **8,142 crashes**, from Queensland Government open data.
- Split the city into 500 m squares and ranked them by **serious crashes** (someone killed or hospitalised) in 2021–2023.
- Kept 2024 aside and checked how many of that year's serious crashes happened inside the top-ranked squares.
- Tested whether DBSCAN clustering builds a better shortlist than simple counts. Its settings were chosen using 2023, so 2024 stayed unseen.
- Added each square's main roads and who manages them (council or state), using fields in the same crash records.
- Scored the same lists again on 2025, once the source had published the whole year.

## What I found

- **A small area holds a lot of the harm.** The top 20 squares cover 0.35% of the city but held **55 of 695** serious crashes in 2024 (7.9%). By area, that is about 23 times its share: spread evenly over the city, the same space would hold about 2.4. The boundary also takes in open water and national park, so there is a stricter comparison. Against only the 1,269 squares that had any casualty crash in 2020–2023, it is about 5 times.
- **Clustering didn't help.** DBSCAN caught 54 of 695. The difference is too small to matter, so the simpler count method stays.
- **Most hotspots are on state roads.** 14 of the top 20 squares are mostly on state-controlled roads, nine of them on the Pacific Motorway (M1). TMR manages those, not the City. A separate council-roads shortlist caught **40 of 384** serious crashes on council roads in 2024, against 24 for the combined list. (This split was added after the 2024 check, so it doesn't change the original result.)
- **Limits.** Most serious crashes still happen outside any shortlist, and without traffic volumes the counts can't say which road is riskiest per trip.

## Did it hold up in 2025?

The council and state lists did. The all-roads list caught less, though the drop is within what chance can explain.

The source published July to December 2025 in November 2026, after these lists were released. I scored the lists on the whole year without changing them. 2024 is still the main test.

| Serious crashes inside the top 20 squares | 2024 | 2025 | Both years | 95% interval, both years |
|---|---:|---:|---:|---:|
| All-roads list | 55 of 695 (7.9%) | 40 of 661 (6.1%) | 95 of 1,356 (7.0%) | 5.8 to 8.5% |
| Council-roads list, council roads only | 40 of 384 (10.4%) | 38 of 365 (10.4%) | 78 of 749 (10.4%) | 8.4 to 12.8% |
| State-roads list, state roads only | 36 of 311 (11.6%) | 36 of 295 (12.2%) | 72 of 606 (11.9%) | 9.5 to 14.7% |

- **The all-roads share fell from 7.9% to 6.1%.** A gap that size comes up by chance about one time in five (p = 0.20), so one lower year doesn't show the list has stopped working.
- **Some fall is normal.** Part of a high count is luck, so squares picked for high counts tend to drop back. The top 20 had 71 serious crashes a year in 2021–2023, the years used to pick them, then 55 in 2024 and 40 in 2025.
- **The council list passed its first real test.** It was added after the 2024 result was known. In 2025 it caught twice as many council-road crashes as the all-roads list (38 against 19).
- **Ties move the council and state scores a little.** On the council list, 13 squares tie for the last two places. On the state list, 7 tie for the last four. The square ID decides. With other picks, the council list would catch 37 to 43 in 2024 and 36 to 41 in 2025, and the state list 36 to 41 and 32 to 37. Even the lowest beats the all-roads list on the same roads. The all-roads top 20 has no tie.
- **The strictest part is July to December 2025**, which wasn't public when the lists came out. The all-roads list caught 20 of 332 (6.0%).
- **These numbers can still move.** The source calls its latest 12 months preliminary, and it revises older years too: its 2024 count has since gone from 695 to 698.

**Next step:** send the state-road hotspots to TMR. For the council list, add traffic volumes and road layout so sites can be compared by risk per trip, then inspect the top sites on the ground.

## Tools

Python (pandas, GeoPandas, scikit-learn, SciPy), DuckDB and SQL, BigQuery for an independent spatial check, a [Power BI report](docs/platforms.md#power-bi) on a star schema with DAX measures, and a static dashboard (JavaScript and Leaflet, hosted on GitHub Pages). Tested with pytest, Node and headless Chrome, formatted with ruff and Prettier, and checked in GitHub Actions on every push. A small read-only [MCP server](docs/mcp-tools.md) also lets AI tools query the results.

## How it works

1. **Download and freeze the data** (`acquire.py`). Every source file is saved with a SHA-256 hash so the analysis always uses the same bytes.
2. **Validate** (`ingest.py`). Rows with bad years, severities, casualty totals or coordinates are set aside with a reason, never silently fixed. All 45,266 rows passed. The clean data also goes into a small DuckDB star schema (`sql/schema.sql`).
3. **Build the grid** (`spatial.py`). Coordinates are converted to metres (GDA2020 / MGA zone 56) and each crash is placed in a fixed 500 m square.
4. **Rank and compare** (`analysis.py`, `pipeline.py`). DBSCAN settings are chosen on 2020–2022 → 2023, frozen, then both methods are refitted on 2021–2023 and scored on 2024.
5. **Check uncertainty** (`evaluate.py`). A Gamma-Poisson model was tried and rejected: 85% of squares have no serious crashes, so its intervals say little about any single site.
6. **Add road context** (`roads.py`) and **export the dashboard data** (`exports.py`).
7. **Check a later year** (`forward.py`). This is kept apart from the steps above. It has its own download and only writes `evidence/forward-2025*`, so it can't change the 2024 result.
8. **Test two choices** (`sensitivity.py`): how much the scores depend on the way ties are broken, and whether ranking on all casualty crashes would do better.

More detail: [methods](docs/methods.md) · [data sources](docs/sources.md) · [Power BI and BigQuery](docs/platforms.md) · [quality checks](docs/quality-checks.md) · [full results](evidence/results.json)

## Run it yourself

You need Python 3.12+ and Node.js 24+.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
node --test "site/*.test.js" "tests/*.test.mjs"
```

The dashboard tests open the page in Chrome. They are skipped if Chrome isn't installed.

To rebuild every result from the original data, download `transport-inputs-8c293a52745057c4.tar.gz` from the [release](https://github.com/milanshaji1/gold-coast-transport-evidence/releases/tag/v1.0.0), check its SHA-256 against `evidence/release.json`, then:

```sh
tar -xzf transport-inputs-8c293a52745057c4.tar.gz data/raw
export PYTHONPATH=src
.venv/bin/python -m transport.acquire "$(cat evidence/snapshot-path.txt)"
.venv/bin/python -m transport.pipeline freeze
.venv/bin/python -m transport.pipeline evaluate
.venv/bin/python -m transport.map_layers
.venv/bin/python -m transport.roads
.venv/bin/python -m transport.cloud_export
.venv/bin/python -m transport.sensitivity
.venv/bin/python -m transport.exports
.venv/bin/python -m http.server 8765 --bind 127.0.0.1 --directory site
```

Then open http://127.0.0.1:8765. The rebuild reproduces the published files exactly, and the pipeline refuses to continue if the frozen settings or the 2024 result would change. Running `transport.acquire` with no argument saves the source's current data in a new folder under `data/raw/` and changes nothing else. A rebuild from any other snapshot stops before it writes a file.

The tests recompute the 2024 and 2025 results from the CSV files in this repository, so they need no download. You can check the main result in SQL the same way:

```sh
.venv/bin/python -c "import duckdb; print(duckdb.sql(open('sql/headline_check.sql').read()))"
```

To download the source's current 2025 rows and score the lists on them:

```sh
.venv/bin/python -m transport.forward download
.venv/bin/python -m transport.forward score data/raw/forward-2025/<folder it prints>
```

If the source has changed since the published check, this stops instead of replacing it.

## Repository layout

| Folder | Contents |
|---|---|
| `src/transport/` | The pipeline, analysis, road context and MCP server |
| `tests/` | Python tests with small hand-checked fixtures |
| `sql/` | DuckDB schema, a DuckDB check of the main result and the BigQuery reconciliation query |
| `site/` | The dashboard (static HTML, CSS and JavaScript) and its data |
| `exports/` | Analysis outputs and the CSVs loaded into BigQuery and Power BI |
| `powerbi/` | The Power BI model: tables, relationships, DAX measures and Power Query steps |
| `evidence/` | Frozen settings, results, the 2025 check, data quality and rebuild records |
| `docs/` | Methods, sources, decision brief and quality checks |

## Data and licence

The code is released under the [MIT licence](LICENSE). Crash and boundary data © State of Queensland, used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); source links and hashes are in `evidence/source-manifest.json` and `evidence/forward-2025-manifest.json`. The map uses [Leaflet](https://leafletjs.com) 1.9.4, kept in `site/vendor/` with its BSD-2-Clause licence, and street map images © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. This is an independent project, not commissioned or endorsed by the City of Gold Coast or TMR.

Built by [Milan Shaji](https://milanshaji.com), with AI coding assistance.
