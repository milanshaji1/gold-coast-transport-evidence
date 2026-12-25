# Sources and reproducibility

Frozen snapshot `8c293a52745057c4`, retrieved 5 October 2026 AEST. Raw responses and hashes are in the local data/raw directory; `evidence/source-manifest.json` records every URL, retrieval time and hash. Source identifiers are release-specific.

- Queensland Department of Transport and Main Roads: [Crash data](https://www.data.qld.gov.au/dataset/crash-data-from-queensland-roads), resource e88943c0-5968-4972-a15f-38e120d72ec0. CC BY 4.0. Exact source LGA filter `Gold Coast City`. GDA2020 EPSG:7844.
- Queensland Government: [Local government boundaries](https://www.data.qld.gov.au/dataset/local-government-area-boundaries-queensland), CC BY 4.0. Official AdministrativeBoundaries MapServer layer 1, case-sensitive label `Gold Coast City`, code 3430. Service native EPSG:3857; requested explicit EPSG:7844 response and retain its declared spatialReference.

All 45,266 historical source rows accepted; no key duplicates, invalid rows or missing coordinates. Main 2020–2024 subset: 1,514 / 1,672 / 1,626 / 1,642 / 1,688 records respectively; each has all 12 months. This snapshot has only six months of 2025, so 2025 is not in the main results. Publisher coverage through June 2025 and reported nonfatal detail availability through July 2025 support using 2024 as the latest full year. Completeness is assessed, not guaranteed: police reporting omissions and later revisions remain possible. Source notes say recent 12 months are preliminary. Property-damage-only recording stopped after 2010.

## 2025 rows

Download `727cfbba4e8d3b7d`, retrieved 25 December 2026 AEST from the same crash dataset with the same Gold Coast filter, years 2024 and 2025 only. The publisher replaced the file on 17 November 2026 (UTC). It now covers crashes to 31 December 2025. URLs and hashes are in `evidence/forward-2025-manifest.json`. All 3,333 rows were accepted, none are missing coordinates, and 2025 has all 12 months: 1,638 casualty crashes, 661 of them serious.

`evidence/forward-2025-crashes.csv` holds the 2025 rows used: crash data © State of Queensland (Department of Transport and Main Roads), CC BY 4.0. Changes made: a selection of columns, a serious-crash flag, the road manager in short form and the 500 m square.

The publisher says crashes from its latest 12 months are preliminary, because investigations can take up to a year. Older years change too. Between the two downloads 2024 went from 1,688 to 1,695 casualty crashes and from 695 to 698 serious crashes.

## Limits

This is a current revised source snapshot temporal holdout, not an historical as-of backtest. Pandemic-related changes in exposure are not controlled. Boundary vintage is current and may disagree with historical source jurisdiction.

Rebuild frozen data: `PYTHONPATH=src .venv/bin/python -m transport.acquire $(cat evidence/snapshot-path.txt)`.
Download the source as it is now: `PYTHONPATH=src .venv/bin/python -m transport.acquire`. That only adds a timestamped folder under `data/raw/`. A rebuild from it stops before writing anything, because the published settings and results belong to the frozen snapshot. A study on newer data needs its own release.

The [v1.0.0 release](https://github.com/milanshaji1/gold-coast-transport-evidence/releases/tag/v1.0.0) contains the exact raw inputs, the source manifest and these attributions. The raw dataset is kept out of Git. Failed incomplete acquisitions have no manifest and are not analysis inputs.
