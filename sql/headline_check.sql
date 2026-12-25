-- Recompute the main result from the published CSVs: no Python, no download.
-- Run it from the repository root, because the file paths are relative.
WITH crashes AS (
    SELECT year, cell_id, serious FROM read_csv('exports/cloud/events.csv')
    UNION ALL
    SELECT year, cell_id, serious FROM read_csv('evidence/forward-2025-crashes.csv')
),

-- Rank every square on its serious crashes in 2021-2023. Ties go to the lower square ID.
squares AS (
    SELECT
        cells.cell_id,
        cells.clipped_area_km2 AS area_km2,
        row_number() OVER (ORDER BY count(crashes.year) DESC, cells.cell_id) <= 20 AS in_top_20
    FROM read_csv('exports/cloud/cells.csv') AS cells
    LEFT JOIN crashes
        ON crashes.cell_id = cells.cell_id
        AND crashes.serious
        AND crashes.year BETWEEN 2021 AND 2023
    GROUP BY cells.cell_id, cells.clipped_area_km2
),

-- The stricter comparison leaves out squares with no casualty crash before 2024.
active AS (
    SELECT DISTINCT cell_id FROM crashes WHERE year BETWEEN 2020 AND 2023
),

area AS (
    SELECT
        sum(area_km2) FILTER (WHERE in_top_20) AS top_20,
        sum(area_km2) AS city,
        sum(area_km2) FILTER (WHERE cell_id IN (SELECT cell_id FROM active)) AS active_squares
    FROM squares
),

scores AS (
    SELECT
        crashes.year,
        count(*) FILTER (WHERE squares.in_top_20) AS caught,
        count(*) AS serious_crashes,
        caught / serious_crashes AS share
    FROM crashes
    LEFT JOIN squares USING (cell_id)
    WHERE crashes.serious AND crashes.year >= 2024
    GROUP BY crashes.year
)

SELECT
    scores.year,
    scores.caught,
    scores.serious_crashes,
    round(100 * scores.share, 2) AS share_pct,
    round(100 * area.top_20 / area.city, 4) AS area_share_pct,
    round(scores.share / (area.top_20 / area.city), 1) AS times_by_area,
    round(scores.share / (area.top_20 / area.active_squares), 1) AS times_active_squares
FROM scores
CROSS JOIN area
ORDER BY scores.year;
