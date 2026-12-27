"""Read-only in-memory queries over canonical aggregates; no arbitrary SQL surface."""

import re
from typing import Literal, get_args

from transport.retrieval import Retriever

Severity = Literal["All", "Fatal", "Hospitalisation", "Medical treatment", "Minor injury"]
Roads = Literal["all", "council", "state"]
ListSize = Literal[10, 20, 40]


class EvidenceTools:
    """Each question returns a dict. One that is refused raises ValueError with the reason."""

    def __init__(self, results, documents, roads, forward, sensitivity):
        self.results = results
        self.roads = roads
        self.forward = forward
        self.sensitivity = sensitivity
        self.retriever = Retriever(documents)

    def envelope(self, period=None, filters=None, sources=("evidence/results.json",)):
        return {
            "snapshot_id": self.results["snapshot_id"],
            "period": period,
            "filters": filters or {},
            "metric_definitions": {
                "crashes": "distinct casualty crash events",
                "serious_crashes": "Fatal or Hospitalisation crash events",
                "serious_casualties": "fatal plus hospitalised people",
            },
            "source_locators": [*sources, "evidence/source-manifest.json"],
        }

    def aggregate_stats(self, start_year, end_year, severity="All"):
        if (
            type(start_year) is not int
            or type(end_year) is not int
            or not 2020 <= start_year <= end_year <= 2024
        ):
            raise ValueError(
                "the data covers 2020–2024: start_year and end_year must be in that range, in order"
            )
        if severity not in get_args(Severity):
            raise ValueError(f"severity must be one of: {', '.join(get_args(Severity))}")
        rows = [
            r
            for r in self.results["monthly"]
            if start_year <= r["year"] <= end_year
            and (severity == "All" or r["severity"] == severity)
        ]
        return self.envelope([start_year, end_year], {"severity": severity}) | {
            "status": "ok" if rows else "no_records",
            **{
                k: sum(r[k] for r in rows)
                for k in ["crashes", "serious_crashes", "serious_casualties"]
            },
        }

    def shortlist(self, roads="all"):
        """The top 20 squares of one list, with what happened in them before and after."""
        if roads == "all":
            ranked = [
                (row["cell_id"], row["serious_count"], row["holdout_serious_count"])
                for row in self.results["shortlist"]
            ]
        else:
            (own,) = (
                group["own_shortlist"]
                for group in self.roads["by_manager"]
                if group["manager"] == roads
            )
            ranked = [(r["cell_id"], r["training_serious"], r["holdout_serious"]) for r in own]
        in_2025 = {row["cell_id"]: row["serious_crashes"] for row in self.forward["squares"][roads]}
        squares = []
        for rank, (cell_id, ranked_on, in_2024) in enumerate(ranked[:20], 1):
            cell = self.roads["cells"][cell_id]
            squares.append(
                {
                    "rank": rank,
                    "cell_id": cell_id,
                    "main_roads": cell["roads"],
                    "road_manager": cell["manager"],
                    "suburbs": cell["suburbs"],
                    "serious_crashes": {
                        "2021-2023": ranked_on,
                        "2024": in_2024,
                        "2025": in_2025[cell_id],
                    },
                }
            )
        return self.envelope(
            [2021, 2025],
            {"roads": roads},
            ("evidence/results.json", "exports/roads.json", "evidence/forward-2025.json"),
        ) | {
            "squares": squares,
            "how_to_read": (
                "500 m squares, ranked by serious crashes in 2021–2023. The all-roads list was "
                "fixed before 2024 was counted. The council and state lists were added after the "
                "2024 result was known, use the same rule, and count only crashes on roads that "
                "the council or the state manages. A mixed square has both."
            ),
            "interpretation": "Places to investigate first. Not a risk per trip, and not a "
            "recommendation for any road treatment.",
        }

    def shortlist_scores(self, size=20):
        """How many of the later serious crashes each list caught."""
        ties = {
            (row["list"], row["period"]): [row["low"], row["high"]]
            for row in self.sensitivity["ties"]
            if row["k"] == size
        }
        scores = [
            {"squares" if key == "k" else key: value for key, value in row.items()}
            | {"if_ties_broke_differently": ties.get((row["list"], row["period"]))}
            for row in self.forward["scores"]
            if row["k"] == size
        ]
        return self.envelope(
            [2024, 2025],
            {"size": size},
            ("evidence/results.json", "evidence/forward-2025.json", "evidence/sensitivity.json"),
        ) | {
            "scores": scores,
            "how_to_read": (
                "Each list was ranked on 2021–2023. The 2024 result of the all-roads list is the "
                "main test. The council and state lists were added after it, and 2025 was added "
                "later without changing a list. 2025-h2 is July to December 2025, and both is 2024 "
                "and 2025 together. caught is the number of serious crashes that fell in the "
                "squares, out of serious_crashes on the roads the list covers. caught_by_all is "
                "what the all-roads list caught of the same crashes. low_pct and high_pct are a "
                "95% interval on the share. times_city_average compares by area, and "
                "times_active_average with squares that had any casualty crash in 2020–2023. Where "
                "squares tie for the last places the square ID decides, and "
                "if_ties_broke_differently gives the lowest and highest count another pick would "
                f"give. {self.forward['source']['preliminary']}"
            ),
        }

    def inspect_area(self, cell_id):
        if not isinstance(cell_id, str) or not re.fullmatch(r"-?\d{1,6}_-?\d{1,6}", cell_id):
            raise ValueError("a cell_id looks like 1062_13830, and shortlist gives them")
        area = next((r for r in self.results["shortlist"] if r["cell_id"] == cell_id), None)
        if area is None:
            raise ValueError("that square is not in the published top 40")
        return self.envelope([2021, 2023], {"cell_id": cell_id}) | {
            # density_count belongs to a method that was not used, and is always 0 here
            "area": {key: value for key, value in area.items() if key != "density_count"},
            "holdout_period": [2024, 2024],
            "interpretation": "Investigation candidate; not a risk-per-trip or engineering treatment recommendation.",
        }

    def quality_provenance(self):
        return self.envelope([2020, 2024]) | {
            "quality": self.results["quality"],
            "limitations": [
                "Current revised source snapshot, not historical as-of data",
                "No traffic exposure denominator",
                "Current boundary may disagree with source jurisdiction",
                "Independent project; no council endorsement",
            ],
        }

    def search_documents(self, query, limit=5):
        return self.envelope(filters={"query": query}) | {
            "documents": self.retriever.search(query, limit),
            "guidance_checked": "2026-10-05",
            "status_note": "Only current corpus passages returned; check publisher for later changes.",
        }
