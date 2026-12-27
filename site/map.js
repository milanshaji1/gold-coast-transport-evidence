// The map is an extra view of the shortlist. The rest of the page works without it.
import { escape, MANAGERS, roadName } from "./metrics.js?v=1.2.0";

// On a touch screen one finger scrolls the page, and two fingers move the map.
const TOUCH = matchMedia("(pointer: coarse)").matches;
const FINGER = 24; // The smallest size in px that is easy to tap.
const CLOSE_UP = 14; // At this zoom a square is about 59 px wide.
const CLUSTER_COLOURS = ["#7157a6", "#965320", "#276e48", "#a2395d", "#3466a3"];

export function createMap(element, cells, onSelect) {
  const map = L.map(element, { scrollWheelZoom: false, zoomSnap: 0.25, dragging: !TOUCH });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  const layer = L.featureGroup().addTo(map),
    points = L.layerGroup().addTo(map),
    canvas = L.canvas({ padding: 0.5 }),
    squares = new Map();

  const centre = (square) => square.getBounds().getCenter();
  function tooSmall() {
    if (!TOUCH) return false;
    const bounds = squares.values().next().value.getBounds(),
      [left, right] = [bounds.getSouthWest(), bounds.getNorthEast()].map(
        (corner) => map.latLngToContainerPoint(corner).x,
      );
    return right - left < FINGER;
  }
  // Phones start with squares smaller than a fingertip, and some of them are neighbours. So the
  // first tap zooms in on the nearest square, and the next tap picks one.
  map.on("click", ({ containerPoint }) => {
    if (!tooSmall()) return;
    const distance = (square) =>
      containerPoint.distanceTo(map.latLngToContainerPoint(centre(square)));
    const nearest = [...squares.values()].sort((a, b) => distance(a) - distance(b))[0];
    if (distance(nearest) <= FINGER) map.setView(centre(nearest), CLOSE_UP);
  });

  return {
    showSquares(rows) {
      layer.clearLayers();
      squares.clear();
      for (const { cell_id, rank } of rows) {
        const cell = cells[cell_id];
        const square = L.polygon(
          cell.outline.map(([lon, lat]) => [lat, lon]),
          { className: `square ${cell.manager}` },
        );
        square
          .bindTooltip(`${rank}. ${escape(roadName(cell))} (${MANAGERS[cell.manager]})`)
          .on("click", () => tooSmall() || onSelect(cell_id))
          // The menu and the table are the keyboard route, so Tab skips the squares.
          .on("add", () => square.getElement().setAttribute("tabindex", "-1"))
          .addTo(layer);
        squares.set(cell_id, square);
      }
      // The wider left margin keeps squares out from under the zoom buttons.
      map.fitBounds(layer.getBounds(), {
        paddingTopLeft: [60, 30],
        paddingBottomRight: [30, 30],
        animate: false,
      });
    },
    select(id, move) {
      for (const [cell_id, square] of squares)
        square.getElement().classList.toggle("selected", cell_id === id);
      const square = squares.get(id).bringToFront();
      if (move)
        map.flyTo(centre(square), Math.max(map.getZoom(), CLOSE_UP), {
          duration: 0.6,
        });
    },
    showPoints(features) {
      points.clearLayers();
      for (const { geometry, properties: crash } of features) {
        const [lon, lat] = geometry.coordinates,
          clustered = crash.cluster >= 0;
        L.circleMarker([lat, lon], {
          renderer: canvas,
          radius: clustered ? 3.5 : 2.5,
          weight: 0.5,
          color: "#fff",
          fillColor: clustered
            ? CLUSTER_COLOURS[crash.cluster % CLUSTER_COLOURS.length]
            : "#596368",
          fillOpacity: 0.8,
        })
          .bindTooltip(
            `${clustered ? `Cluster ${crash.cluster}` : "Unclustered"}: ${crash.year}, ${escape(crash.suburb)}`,
          )
          .addTo(points);
      }
    },
    // Draws the city boundary and returns a function that zooms out to all of it.
    showCity(boundary) {
      const city = L.geoJSON(boundary, {
        interactive: false,
        style: { color: "#4d6f7b", weight: 1.5, fill: false, dashArray: "4 3" },
      }).addTo(map);
      return () => map.fitBounds(city.getBounds(), { padding: [8, 8] });
    },
  };
}
