import {
  areaText,
  comparison,
  escape,
  fmt,
  headline,
  headlineDetail,
  intervalMarks,
  intervalText,
  MANAGERS,
  managerText,
  roadName,
  score,
  shareText,
  shortlistRows,
  summarise,
  tieText,
} from "./metrics.js?v=1.2.0";
import { createMap } from "./map.js?v=1.2.0";
// Data files carry this file's ?v= so a cached older copy is never mixed with newer code.
const version = new URL(import.meta.url).search;
const $ = (id) => document.getElementById(id);
async function load(file) {
  const response = await fetch(`data/${file}${version}`);
  if (!response.ok) throw Error(`${file}: ${response.status}`);
  return response.json();
}
try {
  const [data, roads, forward, sensitivity] = await Promise.all(
    ["results.json", "roads.json", "forward-2025.json", "sensitivity.json"].map(load),
  );
  const params = new URLSearchParams(location.search);
  for (const [id, key] of [
    ["list", "list"],
    ["budget", "cells"],
  ]) {
    const v = params.get(key);
    if (v && [...$(id).options].some((o) => o.value === v)) $(id).value = v;
  }
  $("cluster").insertAdjacentHTML(
    "beforeend",
    data.clusters.clusters
      .map(
        (c) => `<option value="${c.cluster}">Cluster ${c.cluster} (${c.events} crashes)</option>`,
      )
      .join(""),
  );
  if (
    params.get("points") &&
    [...$("cluster").options].some((o) => o.value === params.get("points"))
  )
    $("cluster").value = params.get("points");

  const nameOf = (id) => escape(roadName(roads.cells[id]));
  let selected = null,
    map = null,
    pointsFile = null;
  try {
    map = createMap($("map"), roads.cells, (id) => {
      selected = id;
      areaDetail(false);
    });
  } catch (error) {
    $("map").className = "unavailable";
    $("map").textContent = "The map could not be loaded. The table below lists the same squares.";
    $("cluster").disabled = true;
    console.error(error);
  }

  // Most visitors never turn the crash points on, so the file is only downloaded when asked for.
  async function showPoints() {
    const choice = $("cluster").value;
    let shown = [];
    if (choice !== "off")
      try {
        pointsFile ??= load("clusters.geojson");
        shown = (await pointsFile).features.filter(
          (f) => choice === "all" || String(f.properties.cluster) === choice,
        );
      } catch (error) {
        pointsFile = null;
        $("points-note").textContent = "The crash points could not be loaded. Please try again.";
        console.error(error);
      }
    // The menu may have changed again while the file was loading.
    if (choice === $("cluster").value) map.showPoints(shown);
  }

  function areaDetail(pan) {
    const row = currentRows().find((r) => r.cell_id === selected),
      cell = roads.cells[selected],
      label = $("list").value === "all" ? "Serious crashes" : "Serious crashes on these roads";
    $("area").value = selected;
    $("area-detail").innerHTML =
      `<p class="context">Rank ${row.rank} • square ${escape(selected)}</p><h3>${nameOf(selected)}</h3><p class="suburbs">${escape(row.suburbs)}</p><dl><dt>${label}, 2021–2023</dt><dd>${row.train}</dd><dt>${label}, 2024</dt><dd>${row.holdout}</dd><dt>${label}, 2025</dt><dd>${row.later}</dd><dt>Road manager</dt><dd>${escape(managerText(cell))}</dd><dt>Area inside the city</dt><dd>${cell.clipped_area_km2.toFixed(2)} km²</dd></dl>${cell.state_road && cell.manager !== "council" ? `<p class="caption">State road: ${escape(cell.state_road)}.</p>` : ""}<p class="caption">Road names are the streets most often recorded for serious crashes in this square, 2021–2023.</p>`;
    map?.select(selected, pan);
  }

  function currentRows() {
    return shortlistRows(data, roads, forward, $("list").value, Number($("budget").value));
  }

  function showShortlist() {
    const k = Number($("budget").value),
      list = $("list").value,
      rows = currentRows();
    if (!rows.some((r) => r.cell_id === selected))
      selected =
        params.get("area") && rows.some((r) => r.cell_id === params.get("area"))
          ? params.get("area")
          : rows[0].cell_id;
    $("shortlist-note").textContent =
      list === "all"
        ? "Ranked on serious crashes in 2021–2023. Checked against 2024 and 2025."
        : `Ranked on serious crashes on ${list === "council" ? "council" : "state-controlled"} roads in 2021–2023. Checked against 2024 and 2025. Added after the original 2024 check.`;
    $("table-caption").textContent =
      list === "all"
        ? "Squares ranked on 2021–2023 serious crashes, with 2024 and 2025 for comparison"
        : `Squares ranked on 2021–2023 serious crashes on ${list === "council" ? "council" : "state-controlled"} roads; counts include only those roads`;
    $("area").innerHTML = rows
      .map(
        (r) =>
          `<option value="${r.cell_id}">${r.rank}. ${nameOf(r.cell_id)} (${escape(r.suburbs)})</option>`,
      )
      .join("");
    $("shortlist-rows").innerHTML = rows
      .map(
        (r) =>
          `<tr><td>${r.rank}</td><td><button class="area-link" data-cell="${r.cell_id}">${nameOf(r.cell_id)}</button><small>${escape(r.suburbs)} • ${r.cell_id}</small></td><td>${escape(MANAGERS[roads.cells[r.cell_id].manager])}</td><td class="num">${r.train}</td><td class="num">${r.holdout}</td><td class="num">${r.later}</td></tr>`,
      )
      .join("");
    const years = ["2024", "2025"].map((year) => score(forward, list, k, year)),
      [first, later] = years,
      where = { all: "", council: " on council roads", state: " on state-controlled roads" }[list],
      share = roads.concentration.find((x) => x.k === k).area_share_pct;
    $("capture-summary").innerHTML =
      `<p>Serious crashes${where} inside these ${k} squares</p><div class="pair">${years
        .map(
          (s) =>
            `<div><strong>${s.caught} / ${s.serious_crashes}</strong><span>${s.period}: ${shareText(s)}</span><small>95% interval ${intervalText(s)}</small></div>`,
        )
        .join("")}</div><p class="caption">${
        list === "all"
          ? `The ${k} squares cover ${share.toFixed(2)}% of the city. ${areaText(first, later, roads.active_squares)}`
          : `The original top ${k} caught ${first.caught_by_all} of them in 2024 and ${later.caught_by_all} in 2025.`
      } ${tieText(sensitivity, list, k)}</p>`;
    map?.showSquares(rows);
    areaDetail(false);
  }

  function descriptive() {
    const year = $("year").value,
      severity = $("severity").value,
      t = summarise(data.monthly, year, severity);
    $("totals").innerHTML = [
      ["crashes", "Casualty crashes"],
      ["serious_crashes", "Serious crashes"],
      ["serious_casualties", "People killed or hospitalised"],
    ]
      .map(
        ([key, label]) =>
          `<div class="total"><strong>${fmt(t[key])}</strong><span>${label}</span></div>`,
      )
      .join("");
    const years = year === "All" ? [2020, 2021, 2022, 2023, 2024] : [Number(year)],
      annual = years.map((y) => ({ year: y, ...summarise(data.monthly, String(y), severity) })),
      max = Math.max(1, ...annual.map((r) => r.crashes));
    $("annual").innerHTML = annual
      .map(
        (r) =>
          `<div class="year-row"><span>${r.year}</span><div class="bar" style="width:${(100 * r.crashes) / max}%" aria-hidden="true"></div><strong>${fmt(r.crashes)}</strong></div>`,
      )
      .join("");
  }

  $("headline").textContent = headline(roads, forward);
  $("headline-detail").textContent = headlineDetail(data, roads, forward);
  $("later-rows").innerHTML = [
    ["all", "All roads (original ranking)"],
    ["council", "Council roads only"],
    ["state", "State-controlled roads only"],
  ]
    .map(
      ([list, name]) =>
        `<tr class="group"><th scope="colgroup" colspan="3">${name}</th></tr>` +
        [
          ["2024", "2024"],
          ["2025", "2025"],
          ["both", "Both years"],
        ]
          .map(([period, label]) => {
            const s = score(forward, list, 20, period),
              m = intervalMarks(s, 20);
            return `<tr class="${period}"><th scope="row">${label}</th><td class="num">${s.caught} of ${fmt(s.serious_crashes)}</td><td>${shareText(s)} <span class="muted">(${intervalText(s)})</span><div class="interval" aria-hidden="true"><i style="left:${m.left}%;width:${m.width}%"></i><b style="left:${m.dot}%"></b></div></td></tr>`;
          })
          .join(""),
    )
    .join("");
  const most = Math.max(...forward.by_year.map((r) => r.top20_serious));
  $("top-by-year").innerHTML =
    `<p class="caption">Serious crashes in the all-roads top 20, by year</p>` +
    forward.by_year
      .map(
        (r) =>
          `<div class="year-row"><span>${r.year}</span><div class="bar${r.used_to_rank ? " picked" : ""}" style="width:${(100 * r.top20_serious) / most}%" aria-hidden="true"></div><strong>${r.top20_serious}</strong></div>`,
      )
      .join("");
  const mg = roads.managers;
  $("manager-stats").innerHTML = [
    [`${mg.shortlist_cells.state} of 20`, "top squares are mostly on state-controlled roads"],
    [
      `${Math.round(100 * mg.shortlist_training.state_share)}%`,
      "of their 2021–2023 serious crashes were on state-controlled roads",
    ],
    [
      `${Math.round(100 * mg.citywide_training.state_share)}%`,
      "is the citywide figure for the same years",
    ],
  ]
    .map(([v, l]) => `<div class="total"><strong>${v}</strong><span>${l}</span></div>`)
    .join("");
  $("manager-rows").innerHTML = ["council", "state"]
    .flatMap((list) => ["2024", "2025"].map((year) => score(forward, list, 20, year)))
    .map(
      (s) =>
        `<tr><td>${s.list === "council" ? "Council roads" : "State-controlled roads"}</td><td>${s.period}</td><td class="num">${s.serious_crashes}</td><td class="num">${s.caught_by_all}</td><td class="num">${s.caught}</td></tr>`,
    )
    .join("");
  const clustered = data.clusters.clusters.reduce((sum, c) => sum + c.events, 0);
  $("cluster-summary").textContent =
    `${fmt(clustered + data.clusters.noise_events)} serious crashes with coordinates in 2021–2023: ${data.clusters.clusters.length} clusters and ${data.clusters.noise_events} unclustered crashes. Clusters do not change the count shortlist.`;
  $("cluster-rows").innerHTML =
    data.clusters.clusters
      .map(
        (c) =>
          `<tr><td>${c.cluster}</td><td class="num">${c.events}</td><td class="num">${fmt(Math.round(c.bounding_box_diagonal_m))}</td></tr>`,
      )
      .join("") +
    `<tr><td>Unclustered (−1)</td><td class="num">${data.clusters.noise_events}</td><td class="num">Not applicable</td></tr>`;
  $("comparison").innerHTML = ["count", "density"]
    .map((method, i) => {
      const r = comparison(data.evaluation, 20, method);
      return `<div class="compare-item ${i ? "alt" : ""}"><h3>${i ? "DBSCAN clustering" : "Simple counts"}</h3><strong>${r.capture_pct.toFixed(2)}%</strong><p>${r.numerator} of ${r.denominator} serious crashes in 2024, top 20 squares</p><p class="caption">${r.validation_refit_overlap} of 20 squares were also in the previous fit's top 20</p></div>`;
    })
    .join("");
  $("quality").innerHTML = [
    `${fmt(data.quality.analysis_crashes)} casualty crashes in 2020–2024`,
    `${fmt(data.quality.grid_cells)} squares in the grid`,
    `${data.quality.missing_coordinates} crashes missing coordinates`,
    `${data.quality.serious_outside_current_boundary} serious crashes just outside the current boundary, kept in the totals`,
  ]
    .map((s) => `<li>${s}</li>`)
    .join("");
  $("uncertainty").textContent =
    `${(data.uncertainty.training_zero_fraction * 100).toFixed(1)}% of squares had no serious crashes in 2021–2023. A Gamma-Poisson model pools those empty squares with the roads, so its good overall interval coverage says little about any single site. It was not used for decisions.`;
  const downloaded = new Date(forward.source.retrieved_utc).toLocaleDateString("en-AU", {
    timeZone: "Australia/Brisbane",
    dateStyle: "long",
  });
  $("snapshot").textContent =
    `Data snapshot ${data.snapshot_id}, downloaded 5 October 2026. Main window 2020–2024. 2025 rows: download ${forward.source.snapshot_id}, ${downloaded}.`;

  $("list").addEventListener("change", showShortlist);
  $("budget").addEventListener("change", showShortlist);
  $("cluster").addEventListener("change", showPoints);
  $("area").addEventListener("change", () => {
    selected = $("area").value;
    areaDetail(true);
  });
  ["year", "severity"].forEach((id) => $(id).addEventListener("change", descriptive));
  document.addEventListener("click", (e) => {
    const target = e.target.closest("button[data-cell]");
    if (target) {
      selected = target.dataset.cell;
      areaDetail(true);
      $(map ? "map" : "area-detail").scrollIntoView({ behavior: "smooth", block: "center" });
    }
  });
  $("status").textContent = "Data loaded • 2020–2025 • Queensland Government open data";
  showShortlist();
  descriptive();
  if (map) {
    showPoints();
    load("boundary.geojson").then((boundary) => {
      $("reset-view").addEventListener("click", map.showCity(boundary));
      $("reset-view").hidden = false;
    }, console.error);
  }
} catch (error) {
  $("status").className = "error";
  $("status").textContent =
    "The data could not be loaded. Please refresh the page. If the problem continues, the source repository linked below has the same files.";
  console.error(error);
}
