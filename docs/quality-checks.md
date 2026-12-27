# Quality checks

How the project is tested, how rebuilds are protected, what a code review changed, and what the dashboard checks covered.

## Automated checks

Every push to `main` runs these in GitHub Actions before the dashboard is deployed:

- **Formatting and lint:** `ruff format --check`, `ruff check` and Prettier keep the Python and dashboard code in one readable style.
- **Python tests (pytest):** small hand-checked fixtures for pagination, row validation, duplicates, grid edges, map projection, ranking ties, capture counts, the uncertainty model, exports, road context and the MCP tool limits.
- **MCP server:** a test starts the server with the configuration from the [docs](mcp-tools.md) and asks it for the main result, the squares and twelve things it should refuse. Each refusal must say why.
- **Ties and a simpler ranking:** `evidence/sensitivity.json` is written again from the CSV files and must come out the same. The tie ranges are also checked against every possible choice of tied squares.
- **Test-year leak:** a small fixture puts all of 2024's serious crashes in a square that was quiet before. That may change the score, but not the DBSCAN settings or the ranking. The years in the code must also match `evidence/freeze.json`.
- **Published numbers:** the 2024 ranking, scores, road-manager lists and area figures are recomputed from the CSV files in `exports/`. Every "55 of 695", percentage and "times" in the README, the dashboard page, the brief and these notes must match a value in the data files.
- **SQL check:** `sql/headline_check.sql` works out the 2024 and 2025 results again in DuckDB from the same CSV files.
- **JavaScript tests (node --test):** the dashboard's count filters, the method comparison lookup, road-manager labels and the council/state shortlists. Another test checks that the three road-manager colours stay apart for readers with red-green colour blindness.
- **Dashboard tests in Chrome:** the real page is opened at desktop and phone sizes. Every square on every list must be in view, a phone must be able to scroll past the map and pick a square, and the results must still show when the map or one of its layers can't load.
- **2025 check:** every published 2025 count, percentage, interval and p value is recomputed from `evidence/forward-2025-crashes.csv`, and the scored squares must be the frozen lists.
- **Full-data test:** one test reconciles the real snapshot (8,142 crashes, 3,407 serious crashes, 4,079 people killed or hospitalised). It runs only when the frozen data has been downloaded, so CI never fetches changing external data.

## How rebuilds are protected

The checks look at outputs, not at the code itself:

1. Every raw file must match its SHA-256 hash in the manifest, only manifest files are read, and the total row count must match.
2. The cleaned table must exactly equal a fresh derivation from those raw files.
3. `pipeline freeze` must reproduce `evidence/freeze.json` exactly: the DBSCAN settings chosen on 2023.
4. `pipeline evaluate` must reproduce `evidence/results.json` exactly: the 2024 result.
5. `scripts/verify_rebuild.py` copies the committed code and the v1.0.0 data archive into an empty folder, deletes every published data file, reruns every step and compares the new files with the published ones byte for byte. That includes the files Power BI and BigQuery read. The latest run is in `evidence/reproducibility.json`.

Any code change that alters a result fails step 3, 4 or 5. Version 1.0.0 also fingerprinted the source files, which added no protection beyond this and meant the code couldn't be reformatted. Version 1.1.0 removed it, reformatted the code and removed unused BigQuery client packages from the pinned requirements. The frozen settings and the 2024 result came out identical.

`requirements.txt` pins every package, and Dependabot proposes updates once a month. CI recomputes the published numbers, but it doesn't run the full rebuild. Run `scripts/verify_rebuild.py` before merging an update to pandas, GeoPandas, Shapely, pyproj or pyogrio.

## Fixes from code review

| Problem found | Fix |
|---|---|
| The cleaned Parquet file could change without the frozen settings noticing | Before any analysis, the pipeline rebuilds the table from the hashed raw pages and requires an exact match. |
| A rebuild could read page files that weren't in the manifest | Only manifest files are read. Extra, missing or duplicate pages, changed hashes and wrong row counts all stop the rebuild. |
| An upstream change that kept the row count the same could slip past the pagination checks | New downloads check the publisher's version metadata and compare two complete passes before saving anything. |
| Re-running the MCP tool evaluation could overwrite the original results | Reruns write new, uniquely named files to `evidence/ai/regressions/` and first check that the 30 cases and the documents match the originals. The original result files are never rewritten. |
| Crashes with missing coordinates were counted as boundary disagreements | They are now counted separately. This snapshot has none, so the published numbers didn't change. |
| Dashboard downloads could go stale | Every dashboard data file is exported in one validated step from the canonical results. |
| Downloading fresh data replaced the published snapshot's manifest and quality record | A download now only adds a raw folder, and a rebuild from any other snapshot stops before it writes a file. |
| Training on 2024, or a wrong number in the text, passed the tests | The leak and published-number tests above now fail in both cases. |

None of these fixes changed a method, a setting, the 2024 test year or a result.

### Limits that remain

- The DBSCAN settings were frozen using 2023 before the 2024 evaluation (`evidence/freeze.json`, first recorded in private commit `43726a8`).
- The original download was a single pass. Its raw bytes, hashes and row counts are kept, but a second pass can't be done retroactively. Downloading again would create a new snapshot.
- The MCP tool score is 29/30 with a corrected scorer. The original 17/30 scoring is kept next to it (see [MCP tools](mcp-tools.md)).
- The road-manager breakdown and the area-concentration figures (`exports/roads.json`) were added after the 2024 evaluation. They describe the frozen shortlist and don't change it.
- Ties for the last places on a list are broken by square ID, so part of the council and state scores is arbitrary. The [methods](methods.md#ties) give the range for every list.
- The 2025 figures come from a file the publisher still calls preliminary for its latest 12 months. January to June 2025 was already in the frozen snapshot, so only July to December was unseen when the lists were released.

## Dashboard checks

**25 December 2026, version 1.2.0** (local copy of `site/`, headless Chrome; the tests above now repeat most of this):

- The map library is kept in this repository instead of being loaded from another site. If it fails to load, the text, menus and tables still work.
- Changing the list or the number of squares now zooms the map to fit them. Before, some squares could be off the map, and some sat under the zoom buttons.
- On a phone, one finger scrolls the page and two move the map. The first tap zooms in and the next one picks a square, because the squares start out smaller than a fingertip.
- The city outline the page downloads now has about a seventh of the points. It stays within 17 m of the full outline, which is still in `exports/`.
- The page has no sideways scroll at 320, 390, 768 and 1440 px wide.
- Phone sizes and touch were simulated on a computer, not tried on a real phone. Only Chrome was used.

`node scripts/page_images.mjs` retakes the README picture and the one shown with shared links.

**6 October 2026, version 1.1.0** (local copy of `site/`, Chrome):

- Default totals: 8,142 casualty crashes, 3,407 serious crashes, 4,079 people killed or hospitalised. 2024: 1,688 / 695 / 818. 2024 fatal: 17 / 17 / 27.
- Top 10, 20 and 40 squares caught 30, 55 and 82 of 695 serious crashes in 2024.
- Council-roads list, top 20: 40 of 384 council-road serious crashes in 2024 (the original list caught 24). State-roads list: 36 of 311 (original: 31).
- The road list, square count, crash-point and square selectors all update the map, table and summary. Table buttons select the matching square and highlight it on the map.
- At 375 px wide the page has no horizontal scroll. The selectors and table buttons give a keyboard route to every square without using the map.

**5 October 2026, before the street map:** every one of the 40 shortlist entries, 90 cluster choices and 30 year/severity combinations was checked against independent sums from the monthly CSV. All five downloads matched the canonical files byte for byte. A 1.5 px overflow on mobile was fixed.

Not covered: screen-reader testing and a full WCAG audit.

## Public copy

This repository is a cleaned public copy of the working project, and its history starts at the first public commit. Commit hashes in the evidence files (such as `43726a8`) refer to the private working history. The BigQuery SQL uses `YOUR_PROJECT_ID` instead of the real project ID, and account screenshots aren't published. The raw source data is in the [v1.0.0 release](https://github.com/milanshaji1/gold-coast-transport-evidence/releases/tag/v1.0.0), not in Git.
