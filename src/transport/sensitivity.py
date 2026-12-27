"""How far the scores depend on two choices in the ranking.

Squares that tie for the last places on a list are picked by square ID, and squares are ranked on
serious crashes only. Both checks were added after the 2024 and 2025 results were known. They
change no list or score, and read only files kept in this repository.

    python -m transport.sensitivity
"""

import json
from pathlib import Path

import pandas as pd
from scipy.stats import binomtest

from transport.acquire import dump
from transport.forward import BUDGETS, OUTPUT, YEAR, own_roads
from transport.pipeline import DESIGN
from transport.roads import rank_counts

HOLDOUT = DESIGN["holdout_year"]
PERIODS = {str(HOLDOUT): [HOLDOUT], str(YEAR): [YEAR], "both": [HOLDOUT, YEAR]}
TRAINING = {
    DESIGN["validation_year"]: DESIGN["fit_years"],
    HOLDOUT: DESIGN["refit_years"],
    YEAR: DESIGN["refit_years"],
}


def tie_range(training, test, k):
    """The lowest and highest score if the squares tied for the last places were picked freely."""
    counts, hits = training.cell_id.value_counts(), test.cell_id.value_counts()
    cutoff = counts.iloc[k - 1]
    certain, tied = counts.index[counts > cutoff], counts.index[counts == cutoff]
    places = k - len(certain)
    base = int(hits.reindex(certain, fill_value=0).sum())
    choices = hits.reindex(tied, fill_value=0).sort_values()
    return {
        "tied_squares": len(tied),
        "places": places,
        "low": base + int(choices.iloc[:places].sum()),
        "high": base + int(choices.iloc[-places:].sum()),
    }


def tie_ranges(serious):
    rows = []
    for name in ("all", "council", "state"):
        crashes = own_roads(serious, name)
        training = crashes[crashes.year.isin(DESIGN["refit_years"])]
        for k in BUDGETS:
            for period, years in PERIODS.items():
                tie = tie_range(training, crashes[crashes.year.isin(years)], k)
                rows.append({"list": name, "k": k, "period": period} | tie)
    return rows


def all_casualty_ranking(crashes):
    """Serious crashes caught by a ranking on all casualty crashes and by the published one."""
    scores, over_all_years = [], []
    for k in BUDGETS:
        only_one = {"all_casualty": 0, "serious_only": 0}
        for year, training_years in TRAINING.items():
            training = crashes[crashes.year.isin(training_years)]
            test = crashes[crashes.serious & (crashes.year == year)]
            casualty = test.cell_id.isin(rank_counts(training, k))
            serious = test.cell_id.isin(rank_counts(training[training.serious], k))
            scores.append(
                {
                    "year": year,
                    "k": k,
                    "serious_crashes": len(test),
                    "all_casualty": int(casualty.sum()),
                    "serious_only": int(serious.sum()),
                }
            )
            only_one["all_casualty"] += int((casualty & ~serious).sum())
            only_one["serious_only"] += int((serious & ~casualty).sum())
        # Exact McNemar test: if the rankings were equally good, a crash that only one of them
        # catches would be as likely to belong to either.
        p_value = binomtest(only_one["all_casualty"], sum(only_one.values())).pvalue
        # Rounded because SciPy's last digits depend on the computer.
        p_value = round(float(p_value), 4)
        over_all_years.append({"k": k, "caught_by_one_only": only_one, "p_value": p_value})
    return {"scores": scores, "over_all_years": over_all_years}


def run(root):
    events = pd.read_csv(root / "exports/cloud/events.csv")
    managers = pd.read_csv(root / "exports/road-authority.csv")
    crashes = pd.concat(
        [
            events.merge(managers, on="crash_id", validate="one_to_one"),
            pd.read_csv(root / f"{OUTPUT}-crashes.csv"),
        ]
    )
    return {
        "note": "Added after the 2024 and 2025 results were known. No published list or score changes.",
        "snapshot_id": json.loads((root / "evidence/results.json").read_text())["snapshot_id"],
        "ties": tie_ranges(crashes[crashes.serious]),
        "all_casualty_ranking": all_casualty_ranking(crashes),
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    dump(root / "evidence/sensitivity.json", run(root))
