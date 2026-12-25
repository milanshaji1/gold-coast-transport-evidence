import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import {
  areaText,
  comparison,
  headline,
  headlineDetail,
  intervalMarks,
  managerText,
  score,
  shortlistRows,
  summarise,
  tieText,
} from "./metrics.js";
const read = (name) => readFile(new URL(name, import.meta.url), "utf8"),
  data = async (name) => JSON.parse(await read(`data/${name}`));
test("filters retain the distinction between crashes and casualties", () => {
  const rows = [
    { year: 2024, severity: "Fatal", crashes: 2, serious_crashes: 2, serious_casualties: 3 },
    { year: 2023, severity: "Minor injury", crashes: 5, serious_crashes: 0, serious_casualties: 0 },
  ];
  assert.deepEqual(summarise(rows, "2024", "All"), {
    crashes: 2,
    serious_crashes: 2,
    serious_casualties: 3,
  });
  assert.deepEqual(summarise(rows, "2024", "Minor injury"), {
    crashes: 0,
    serious_crashes: 0,
    serious_casualties: 0,
  });
});
test("comparison never silently uses another budget", () => {
  assert.equal(comparison([{ k: 10, method: "count", numerator: 2 }], 20, "count"), null);
});
test("road manager text reports coded crash counts", () => {
  assert.equal(
    managerText({ manager: "state", authority_counts: { state: 16, council: 1, not_coded: 0 } }),
    "State: 16 of 17 crashes",
  );
  assert.equal(
    managerText({ manager: "mixed", authority_counts: { state: 4, council: 3, not_coded: 1 } }),
    "Mixed: 4 state, 3 council",
  );
  assert.equal(
    managerText({ manager: "mixed", authority_counts: { state: 0, council: 0, not_coded: 2 } }),
    "Not coded",
  );
});
test("council list uses council-road counts, the original list keeps the frozen ranking", () => {
  const results = {
    shortlist: [
      { rank: 1, cell_id: "a", serious_count: 9, holdout_serious_count: 2, suburbs: "Nerang" },
    ],
  };
  const roads = {
    cells: { b: { suburbs: ["Southport"] } },
    by_manager: [
      {
        manager: "council",
        own_shortlist: [{ rank: 1, cell_id: "b", training_serious: 4, holdout_serious: 1 }],
      },
    ],
  };
  const forward = {
    squares: {
      all: [
        { cell_id: "z", serious_crashes: 8 },
        { cell_id: "a", serious_crashes: 3 },
      ],
      council: [{ cell_id: "b", serious_crashes: 0 }],
    },
  };
  // 2025 counts are matched by square, not by position in the list.
  assert.deepEqual(shortlistRows(results, roads, forward, "all", 20), [
    { rank: 1, cell_id: "a", train: 9, holdout: 2, later: 3, suburbs: "Nerang" },
  ]);
  assert.deepEqual(shortlistRows(results, roads, forward, "council", 20), [
    { rank: 1, cell_id: "b", train: 4, holdout: 1, later: 0, suburbs: "Southport" },
  ]);
  assert.throws(() => shortlistRows(results, roads, forward, "other", 20));
});
test("the area multiple says it is by area and gives the stricter comparison for both years", () => {
  const first = { times_city_average: 22.56, times_active_average: 5.07 },
    later = { times_city_average: 17.25, times_active_average: 3.88 },
    active = { squares: 1269, years: [2020, 2023] };
  assert.equal(
    areaText(first, later, active),
    "By area, that is about 23 times the city average in 2024 and 17 times in 2025. Against only the 1,269 squares that had any casualty crash in 2020–2023, it is about 5 times and 4 times.",
  );
});
test("a score is only found for the exact list, size and year", () => {
  const forward = { scores: [{ list: "all", k: 20, period: "2025", caught: 40 }] };
  assert.equal(score(forward, "all", "20", "2025").caught, 40);
  assert.throws(() => score(forward, "all", 10, "2025"));
});
test("a tie at the cut-off is explained with its range, and no tie says nothing", () => {
  const row = (k, period, tied_squares, places, low, high) => ({
      ...{ list: "council", k, period, tied_squares, places, low, high },
    }),
    sensitivity = {
      ties: [
        row(10, "2024", 2, 2, 22, 22),
        row(10, "2025", 2, 2, 23, 23),
        row(20, "2024", 13, 2, 37, 43),
        row(20, "2025", 13, 2, 36, 41),
        row(40, "2024", 12, 1, 81, 85),
        row(40, "2025", 12, 1, 72, 75),
      ],
    };
  assert.equal(tieText(sensitivity, "council", 10), "");
  assert.equal(
    tieText(sensitivity, "council", 20),
    "13 squares tie for the last 2 places, and the lowest square ID wins. Other picks would catch from 37 to 43 in 2024 and from 36 to 41 in 2025.",
  );
  assert.match(tieText(sensitivity, "council", 40), /^12 squares tie for the last place, /);
});
test("interval marks sit where the numbers say on a shared scale", () => {
  assert.deepEqual(intervalMarks({ low_pct: 5, share_pct: 8, high_pct: 10 }, 20), {
    left: 25,
    width: 25,
    dot: 40,
  });
});
test("the text in the page before scripts run is the text the scripts write", async () => {
  const [page, results, roads, forward] = await Promise.all([
      read("index.html"),
      data("results.json"),
      data("roads.json"),
      data("forward-2025.json"),
    ]),
    text = (id) =>
      page
        .match(new RegExp(`<(\\w+) id="${id}">([^<]*)</\\1>`))[2]
        .replace(/\s+/g, " ")
        .trim();
  assert.equal(text("headline"), headline(roads, forward));
  assert.equal(text("headline-detail"), headlineDetail(results, roads, forward));
});
