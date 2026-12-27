"""The main result again, this time in SQL, as a check on the Python."""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def test_sql_gives_the_published_result(monkeypatch):
    monkeypatch.chdir(ROOT)  # The query reads the committed CSVs by relative path.
    query = duckdb.sql(Path("sql/headline_check.sql").read_text())
    assert query.columns == [
        "year",
        "caught",
        "serious_crashes",
        "share_pct",
        "area_share_pct",
        "times_by_area",
        "times_active_squares",
    ]
    assert [tuple(float(value) for value in row) for row in query.fetchall()] == [
        (2024, 55, 695, 7.91, 0.3507, 22.6, 5.1),
        (2025, 40, 661, 6.05, 0.3507, 17.3, 3.9),
    ]
