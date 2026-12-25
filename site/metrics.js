export const fmt = (n) => Number(n).toLocaleString("en-AU");
export const escape = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
export const roadName = (cell) => cell.roads.join(" & ") || "No road recorded";
export function summarise(rows, year = "All", severity = "All") {
  return rows
    .filter(
      (r) =>
        (year === "All" || r.year === Number(year)) &&
        (severity === "All" || r.severity === severity),
    )
    .reduce(
      (a, r) => ({
        crashes: a.crashes + r.crashes,
        serious_crashes: a.serious_crashes + r.serious_crashes,
        serious_casualties: a.serious_casualties + r.serious_casualties,
      }),
      { crashes: 0, serious_crashes: 0, serious_casualties: 0 },
    );
}
export function comparison(rows, k, method) {
  return rows.find((r) => r.k === Number(k) && r.method === method) || null;
}
export function score(forward, list, k, period) {
  const found = forward.scores.find(
    (s) => s.list === list && s.k === Number(k) && s.period === period,
  );
  if (!found) throw Error(`no ${period} score for the ${list} list, top ${k}`);
  return found;
}
export const shareText = (s) => `${s.share_pct.toFixed(1)}%`;
export const intervalText = (s) => `${s.low_pct.toFixed(1)} to ${s.high_pct.toFixed(1)}%`;
// Says how far a list's score depends on how ties are broken. Empty if it has no tie.
export function tieText(sensitivity, list, k) {
  const [first, later] = ["2024", "2025"].map((year) =>
    sensitivity.ties.find((t) => t.list === list && t.k === Number(k) && t.period === year),
  );
  if (first.tied_squares === first.places) return "";
  const places = first.places === 1 ? "place" : `${first.places} places`;
  return `${first.tied_squares} squares tie for the last ${places}, and the lowest square ID wins. Other picks would catch from ${first.low} to ${first.high} in 2024 and from ${later.low} to ${later.high} in 2025.`;
}
// Positions in percent along a track that runs from 0 to max.
export function intervalMarks(s, max) {
  return {
    left: (100 * s.low_pct) / max,
    width: (100 * (s.high_pct - s.low_pct)) / max,
    dot: (100 * s.share_pct) / max,
  };
}
// The boundary takes in open water and national park, so the multiple by area is never shown
// without the comparison against squares that had any crash.
export function areaText(first, later, active) {
  const [from, to] = active.years,
    times = (s, key) => Math.round(s[key]);
  return `By area, that is about ${times(first, "times_city_average")} times the city average in 2024 and ${times(later, "times_city_average")} times in 2025. Against only the ${fmt(active.squares)} squares that had any casualty crash in ${from}–${to}, it is about ${times(first, "times_active_average")} times and ${times(later, "times_active_average")} times.`;
}
export function headline(roads, forward) {
  const area = roads.concentration.find((c) => c.k === 20),
    [first, later] = ["2024", "2025"].map((year) => score(forward, "all", 20, year));
  return `20 squares, ${area.area_share_pct.toFixed(2)}% of the city, held ${shareText(first)} of 2024's serious crashes and ${shareText(later)} of 2025's.`;
}
export function headlineDetail(results, roads, forward) {
  const [first, later] = ["2024", "2025"].map((year) => score(forward, "all", 20, year)),
    [counts, clusters] = ["count", "density"].map((m) => comparison(results.evaluation, 20, m));
  return `${areaText(first, later, roads.active_squares)} Clustering caught ${clusters.numerator} of ${clusters.denominator} in 2024 against ${counts.numerator} for simple counts, so the simpler method stays. ${roads.managers.shortlist_cells.state} of the 20 squares are mostly on state-controlled roads, mainly the Pacific Motorway.`;
}
export const MANAGERS = { state: "State-controlled (TMR)", council: "Council", mixed: "Mixed" };
export function managerText(cell) {
  const c = cell.authority_counts,
    coded = c.state + c.council;
  if (!coded) return "Not coded";
  return cell.manager === "council"
    ? `Council: ${c.council} of ${coded} crashes`
    : cell.manager === "state"
      ? `State: ${c.state} of ${coded} crashes`
      : `Mixed: ${c.state} state, ${c.council} council`;
}
export function shortlistRows(results, roads, forward, list, k) {
  const later = new Map((forward.squares[list] ?? []).map((r) => [r.cell_id, r.serious_crashes]));
  if (list === "all")
    return results.shortlist.slice(0, k).map((r) => ({
      rank: r.rank,
      cell_id: r.cell_id,
      train: r.serious_count,
      holdout: r.holdout_serious_count,
      later: later.get(r.cell_id),
      suburbs: r.suburbs,
    }));
  const own = roads.by_manager.find((m) => m.manager === list);
  if (!own) throw Error(`unknown road list ${list}`);
  return own.own_shortlist.slice(0, k).map((r) => ({
    rank: r.rank,
    cell_id: r.cell_id,
    train: r.training_serious,
    holdout: r.holdout_serious,
    later: later.get(r.cell_id),
    suburbs: roads.cells[r.cell_id].suburbs.join(", "),
  }));
}
