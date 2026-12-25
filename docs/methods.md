# Analytical contract

See `sources.md`, `evidence/freeze.json` and the code. Projection is GDA2020 geographic → GDA2020/MGA zone 56. Grid origin (0,0) is independent of outcomes. Cells are half-open for unique membership and included only for positive intersection area with the boundary. Capture uses whole cells, while clipped area is reported separately.

Distinct events at identical coordinates remain separate observations. Event IDs are unique within a snapshot, not across source revisions. The database has one crash fact per event, one month row per year/month and one location row per suburb; key joins are many-to-one. Coordinates may be null and remain in descriptive totals, excluded only from geocoded capture denominators. Quarantines retain source rows and reasons.

DBSCAN uses eps 100/250/500 m and min_samples 5/10. The validation-selected setting is 250 m / 5 events; neighbourhood distance does not cap cluster span. Selection uses 2023 capture at K=20, ties smaller eps then larger min_samples. Ranking is density count, total serious count, then stable cell ID. Baseline ranks count then ID. Equal budgets include zero-score cells if necessary. Baseline zero-density fields are not a DBSCAN diagnostic.

Gamma-Poisson empirical Bayes uses training mean and variance; positive overdispersion estimates a shared Gamma prior. Prediction is negative binomial for the following year. Diagnostics include all cells and the subset with training events. The conservative rejection rule is >80% training-zero cells or <80% coverage among training-active cells. It is a project interpretation rule, not a formal goodness-of-fit test. Discrete central nominal-90% intervals can exceed 90% empirical coverage; high coverage does not prove calibration. No formal road-network exposure or stationarity test is available.

The model settings and count rankings were frozen before 2024 performance was inspected. Rebuilds verify immutable source hashes, grid contract and result equality. A refreshed source needs a new release, not reuse of the old holdout. Current revisions prevent historical as-of performance claims.

## Road names, road managers and concentration

Added after the 2024 evaluation (`src/transport/roads.py`, output `exports/roads.json`). It reads the same verified snapshot and does not change the frozen ranking. Road names are the two streets most often recorded (`Crash_Street` or `Crash_Street_Intersecting`) for a square's 2021–2023 serious crashes. The road manager comes from the source's `Crash_Controlling_Authority` field: a square is "state" or "council" when at least two-thirds of its coded serious crashes are on that kind of road, otherwise "mixed". The council-only and state-only shortlists rank squares by serious crashes on that kind of road in 2021–2023 (ties by square ID) and are scored on 2024 serious crashes on the same kind of road. Concentration compares each shortlist's share of 2024 serious crashes with its share of the city's in-boundary area (1,375.5 km²).

That area includes open water and national park, so the same score is also compared with "active" squares only: the 1,269 squares (309.2 km²) that had any casualty crash in 2020–2023. The top 20 squares then hold 5.1 times their share, not 22.6. This keeps all 695 crashes in the comparison. Counting only the 629 that fell inside active squares gives 5.6 times, so the lower figure is the one quoted.

## The 2025 check

`src/transport/forward.py` scores the released lists on 2025. It is kept out of the pipeline, so the frozen snapshot and the 2024 result can't change. It writes `evidence/forward-2025.json`, the 1,638 crashes behind it (`evidence/forward-2025-crashes.csv`) and its own download record. The lists, the three sizes and the scoring rule are the ones released in October 2026. Nothing was chosen after seeing 2025.

- **Scores.** 2024 figures are the published ones. For 2025, every serious crash the source places in the Gold Coast counts, as before. The council and state lists are scored on crashes on their own kind of road.
- **Chance.** Shares have 95% Wilson intervals. 2024 and 2025 are compared with a two-sided Fisher exact test for each list at each size; the smallest of the nine p values is 0.20. Both methods treat crashes as independent, so they are a guide to chance, not a model of crash risk.
- **July to December.** The frozen snapshot already held January to June 2025, although no list was chosen or scored with it. July to December was published later, so it is also reported on its own.
- **Falling back.** Part of a high count is luck, so squares picked for high counts tend to have fewer crashes afterwards. The all-roads top 20 had 69, 67 and 78 serious crashes in 2021, 2022 and 2023, then 55 and 40. That can explain the step down after 2023. The further step from 2024 to 2025 is within chance, and only later years can settle it.
- **Revisions.** The newer file has 698 serious crashes for 2024, not 695. The top 10, 20 and 40 squares still catch 30, 55 and 82 of them. The published 2024 result keeps the 695 it was scored on.

## Ties

`src/transport/sensitivity.py` reads the CSV files in this repository and writes `evidence/sensitivity.json`. It was added after the 2024 and 2025 results were known, and changes no list or score.

Squares are ranked on crash counts, so several can tie for the last places on a list. The lowest square ID wins, which is repeatable but arbitrary. The table shows each score, then the lowest and highest it could have been with other picks among the tied squares.

| List | Squares | Tied for the last places | 2024 | 2025 | Both years |
|---|---:|---:|---:|---:|---:|
| All roads | 10 | 6 for 2 | 30 (29 to 34) | 25 (22 to 29) | 55 (52 to 60) |
| All roads | 20 | none | 55 | 40 | 95 |
| All roads | 40 | 12 for 1 | 82 (81 to 85) | 73 (72 to 75) | 155 (154 to 159) |
| Council | 10 | none | 22 | 23 | 45 |
| Council | 20 | 13 for 2 | 40 (37 to 43) | 38 (36 to 41) | 78 (74 to 82) |
| Council | 40 | 27 for 9 | 57 (54 to 75) | 52 (47 to 65) | 109 (104 to 137) |
| State | 10 | 5 for 4 | 22 (19 to 23) | 17 (17 to 18) | 39 (37 to 41) |
| State | 20 | 7 for 4 | 36 (36 to 41) | 36 (32 to 37) | 72 (70 to 76) |
| State | 40 | 18 for 17 | 69 (65 to 69) | 61 (59 to 62) | 130 (125 to 130) |

The main result, the all-roads top 20, has no tie. The council top 40 depends on it most: 27 squares with the same count compete for its last 9 places.

## Ranking on all casualty crashes

An even simpler ranking counts every casualty crash, not only serious ones. It was tried after the results were known, so it is exploratory. It uses the same training years and is scored on serious crashes as before. Each cell gives this ranking against the published one.

| Squares | 2023 | 2024 | 2025 |
|---:|---:|---:|---:|
| 10 | 34 against 33 | 37 against 30 | 23 against 25 |
| 20 | 59 against 57 | 59 against 55 | 41 against 40 |
| 40 | 101 against 98 | 88 against 82 | 79 against 73 |

It was ahead in eight of the nine comparisons, but not by much. An exact McNemar test at each size compares the crashes that only one of the two rankings caught, over all three years; the smallest of the three p values is 0.24. The published ranking stays. Choosing between them needs a year that nobody has looked at yet.

## Reproduction safeguards

Before analysis, the pipeline checks the raw files against their recorded hashes and requires the cleaned table to equal a fresh derivation from them. A rebuild must then reproduce the frozen settings (`evidence/freeze.json`) and the 2024 result (`evidence/results.json`) exactly, so any code or dependency change that alters a result is rejected. New downloads compare two full sorted passes and the publisher's version metadata; the original download was a single pass. The publisher offers no transactional snapshot. See `quality-checks.md` for the tests, review fixes and remaining limits.
