# Where should road-safety investigation start on the Gold Coast?

Start with the 20-square count shortlist, and split it by who manages each road. Clustering did not improve on simple counts, and the data cannot identify the riskiest roads per trip. Scored again on 2025, the council and state lists held up, while the all-roads list caught less than in 2024.

The 2020–2024 source contains 8,142 casualty crashes, including 3,407 serious crashes and 4,079 people killed or hospitalised. A serious crash is one classified as Fatal or Hospitalisation. A fixed 500 m grid covers the current Gold Coast boundary. Squares are ranked on serious crashes in 2021–2023, and the ranking is checked against 2024, which was kept aside.

| 2024 evaluation | Top 10 squares | Top 20 squares | Top 40 squares |
|---|---:|---:|---:|
| Simple counts | 30 / 695 (4.32%) | 55 / 695 (7.91%) | 82 / 695 (11.80%) |
| DBSCAN clustering | 30 / 695 (4.32%) | 54 / 695 (7.77%) | 83 / 695 (11.94%) |

The top 20 squares cover 4.82 km², or 0.35% of the city, but held 55 of the 695 serious crashes in 2024 (7.9%). By area, that is about 23 times their share; spread evenly, the same area would hold about 2.4. The boundary also takes in open water and national park, where crashes hardly happen. Against only the 1,269 squares that had any casualty crash in 2020–2023, it is about 5 times their share. Clustering caught one fewer crash at 20 squares, and the small differences at all three sizes do not show that either method is better. Thirteen of the 20 squares were also in the previous three-year fit's top 20. Most serious crashes in 2024 still happened outside the shortlist.

Fourteen of the top 20 squares are mostly on state-controlled roads, nine of them on the Pacific Motorway (M1) between Coomera and Nerang. In 2021–2023, 66% of the serious crashes in these squares were on state-controlled roads, against 50% citywide. TMR manages those roads, not the City. Ranking council roads separately gives the City a list it can act on: its top 20 squares caught 40 of the 384 serious crashes on council roads in 2024, against 24 for the combined list. This split was added after the 2024 evaluation and does not change the original result.

The same lists were then scored on 2025 without changes. The source published July to December 2025 in November 2026, after the lists were released. 2024 stays the main test.

| Serious crashes inside the top 20 squares | 2024 | 2025 | Both years (95% interval) |
|---|---:|---:|---:|
| All-roads list | 55 / 695 (7.9%) | 40 / 661 (6.1%) | 95 / 1,356 (7.0%; 5.8 to 8.5%) |
| Council-roads list, council roads only | 40 / 384 (10.4%) | 38 / 365 (10.4%) | 78 / 749 (10.4%; 8.4 to 12.8%) |
| State-roads list, state roads only | 36 / 311 (11.6%) | 36 / 295 (12.2%) | 72 / 606 (11.9%; 9.5 to 14.7%) |

The all-roads share fell from 7.9% to 6.1%. A gap that size comes up by chance about one time in five (p = 0.20), so one lower year does not show that the list has stopped working. Some fall is normal: part of a high count is luck, so squares picked for high counts tend to drop back. The top 20 squares had 71 serious crashes a year in 2021–2023, the years used to pick them, then 55 in 2024 and 40 in 2025. The 2025 result is about 17 times an even spread by area, or 4 times against the squares that had any casualty crash in 2020–2023.

The council list was added after the 2024 result was known, so 2025 is its first real test. It caught 38 council-road crashes, against 19 for the all-roads list. The strictest part is July to December 2025, which was not public when the lists were released: the all-roads list caught 20 of 332 (6.0%) and the council list 25 of 181 (13.8%). The source calls its latest 12 months preliminary, and it revises older years too: its 2024 count has since gone from 695 to 698.

Some of these scores depend on ties, which are broken by square ID. On the council list, 13 squares tie for the last two places. On the state list, 7 tie for the last four. With other picks, the council list would catch 37 to 43 in 2024 and 36 to 41 in 2025, and the state list 36 to 41 and 32 to 37. Even the lowest beats the all-roads list on the same roads. The all-roads top 20 has no tie, but its 2024 scores at 10 and 40 squares could have been 29 to 34 and 81 to 85.

A ranking on all casualty crashes, not only serious ones, was tried after these results were known. Its top 20 caught 59 serious crashes in 2023, 59 in 2024 and 41 in 2025, against 57, 55 and 40 for the published ranking. That gap is within what chance can explain (p = 0.58). A method picked after seeing the results needs a new year to test it, so the published ranking stays.

The Gamma-Poisson experiment was rejected for decisions about individual sites. In the training period, 84.85% of grid squares had no serious crashes. Pooling road and non-road land can give high overall interval coverage without reliable estimates for individual sites. Using the same prior for every square also leaves the ranking unchanged.

Two serious crashes (April 2020 and September 2023) fall just outside the present boundary but stay in the 2020–2024 totals. Neither is from 2024, so the 695 is unaffected. Both are in squares that touch the boundary. No crashes are missing coordinates in this snapshot.

Next steps: refer the state-road squares to TMR. For the council squares, add traffic volumes, road and intersection layout, existing treatments, an engineering inspection and community input. Counts do not measure risk per trip, establish causes or choose a treatment. This independent study is not commissioned or endorsed by the City.

Source: Queensland Government open crash and boundary data, CC BY 4.0. Data snapshot `8c293a52745057c4`, with 2025 rows from download `727cfbba4e8d3b7d`; DBSCAN settings were frozen on 2023 before the 2024 evaluation. Pandemic effects, reporting gaps, the current boundary and later source revisions limit interpretation.
