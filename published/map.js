/** The map: the paths of all the lines, and the trip drawn over them. */

import { $, element, stopName, stroke } from "./dom.js";
import { highlights } from "./exposure.js";
import { destinations, groupLines, tripPaths } from "./lines.js";
import { showLegend } from "./list.js";
import { boardingRadius, colorOf, isTrip, shownLines, trip } from "./trip.js";

const TYPE_STYLES = {
  regular: { label: "Regular", color: "#2b6cb0", weight: 1.5 },
  brt: { label: "BRT", color: "#00875a", weight: 1.5 },
  frescao: { label: "Executivo", color: "#8e44ad", weight: 1.5 },
};
// One direction is wide and the other thin, so both show on the same street.
const DIRECTION_STYLES = [
  { color: "#f2a900", weight: 8 },
  { color: "#12305c", weight: 3 },
];
const OUTLINE_COLOR = "#1c2733";
const BACKGROUND_STYLE = { stroke: true, color: "#6b7785", weight: 1, opacity: 0.4 };
const TAP_PX = 15;
const SIDE_LABELS = { origin: "Origem", destination: "Destino" };
// Where the lines are, so that the map does not wait for them to open.
const CITY = [[-23.07, -43.75], [-22.78, -43.16]];

export let lines = []; // empty until their paths arrive

export const map = L.map("map", { preferCanvas: true, zoomControl: false }).fitBounds(CITY);
L.control.zoom({ zoomInTitle: "Aproximar", zoomOutTitle: "Afastar" }).addTo(map);
const corner = L.control({ position: "topright" });
corner.onAdd = () => element("div", "", { id: "marked" });
corner.addTo(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution:
    'Mapa: © colaboradores do <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(map);

const layers = new Map();
const network = L.geoJSON(null, {
  interactive: false, // taps are handled by the map, to list every line on the street
  onEachFeature: (path, layer) => layers.set(path, layer),
}).addTo(map);
const tripLayer = L.layerGroup().addTo(map);

/** Add the paths of the lines. The trip has to be drawn again, or they would cover it. */
export function addPaths(data) {
  network.addData(data);
  lines = groupLines(data.features);
}

let pick = {};

/** Say what to do when the person taps a line or a place to get on: {line, place}. */
export function onPick(actions) {
  pick = actions;
}

function fit(bounds, margin = 10) {
  const creditHeight = map.attributionControl.getContainer().offsetHeight;
  map.fitBounds(bounds, {
    paddingTopLeft: [margin, $("marked").offsetHeight + margin],
    paddingBottomRight: [margin, creditHeight + margin],
    maxZoom: 16,
    animate: false, // Leaflet ignores a new view while it is still zooming
  });
}

export const fitNetwork = () => fit(network.getBounds());

export function drawNetwork() {
  for (const [{ properties }, layer] of layers) {
    layer.setStyle({ stroke: true, opacity: 0.5, ...TYPE_STYLES[properties.type] });
    if (properties.type !== "regular") layer.bringToFront(); // regular lines would cover them
  }
  showLegend(Object.values(TYPE_STYLES));
}

/** Draw only one line, with a style for each direction. */
export function drawLine(line) {
  drawNetwork();
  // Hidden lines stay on the map without a stroke, so taps still find them.
  network.setStyle({ stroke: false });
  const legend = [];
  for (const [direction, style] of DIRECTION_STYLES.entries()) {
    const paths = line.paths.filter((path) => path.properties.direction === `${direction}`);
    for (const path of paths) {
      layers.get(path).setStyle({ stroke: true, opacity: 0.9, ...style }).bringToFront();
    }
    if (paths.length) legend.push({ label: `Para ${destinations(paths)}`, ...style });
  }
  showLegend(legend);
  fit(L.featureGroup(line.paths.map((path) => layers.get(path))).getBounds());
}

/** List the lines that pass close to a point of the map. */
export function linesNear(layerPoint) {
  const isNear = (path) => layers.get(path).closestLayerPoint(layerPoint)?.distance <= TAP_PX;
  return lines.filter((line) => line.paths.some(isNear));
}

function mark({ lat, lon }, text, direction, color) {
  L.circleMarker([lat, lon], { radius: 7, color: "#fff", weight: 2, fillColor: color,
    fillOpacity: 1, interactive: false })
    .bindTooltip(text, { permanent: true, direction })
    .addTo(tripLayer);
}

/** Draw a trip from where the person gets on to where they get off. */
function drawRoute(line, style) {
  return L.polyline(line.route, { color: colorOf(line), opacity: 1, interactive: false, ...style })
    .addTo(tripLayer);
}

/** Draw the circle around the origin and the places to get on, which can be tapped. */
function drawBoardingOptions() {
  const { lat, lon } = trip.places.origin;
  L.circle([lat, lon], { radius: boardingRadius(), color: "#12305c", weight: 2,
    dashArray: "6 6", fillOpacity: 0.05, interactive: false }).addTo(tripLayer);
  for (const option of trip.answer.boarding_places ?? []) {
    const icon = L.divIcon({ className: option === trip.place ? "place chosen" : "place",
      iconSize: [26, 26] });
    const name = `Embarcar perto de ${stopName(option)}`;
    L.marker([option.at.lat, option.at.lon], { icon, title: name, alt: name })
      .on("click", () => pick.place(option))
      .addTo(tripLayer);
  }
  if (!trip.answer.boarding_radius_m) return;
  for (const line of trip.answer.lines) {
    if (line === trip.chosen) continue;
    L.circleMarker([line.board_at.lat, line.board_at.lon], { radius: 11, color: "#fff",
      weight: 3, fillColor: colorOf(line), fillOpacity: 1, bubblingMouseEvents: false })
      .bindTooltip(stopName(line.board))
      .on("click", () => pick.line(line))
      .addTo(tripLayer);
  }
}

/** Without a line within 1 km, the options are places, and a line can be in two of them. */
const nameOf = ({ name, board }) =>
  trip.answer.boarding_radius_m ? `linha ${name}, em ${stopName(board)}` : `linha ${name}`;

/** Name the lines that stand out in a corner of the map, where nothing covers them. */
export function showMarked() {
  const items = isTrip() ? highlights(shownLines(), nameOf) : [];
  $("marked").replaceChildren(...items.map(({ text, line }) => {
    const item = element("div", text);
    if (line) item.prepend(stroke(colorOf(line), 5));
    return item;
  }));
}

export function drawTrip() {
  showMarked();
  if (!isTrip()) return;
  network.setStyle(trip.answer ? { stroke: false } : BACKGROUND_STYLE);
  showLegend([]);
  tripLayer.clearLayers();
  if (trip.chosen) {
    // The whole line, faint: only the trip itself is strong.
    const line = lines.find(({ name }) => name === trip.chosen.name);
    const style = { stroke: true, color: colorOf(trip.chosen), weight: 5, opacity: 0.35 };
    // Without the paths of the lines, which may still be on their way, there is no line.
    const paths = line ? tripPaths(line, trip.chosen.destination) : [];
    for (const path of paths) layers.get(path).setStyle(style);

    const lowest = shownLines().find((line) => line.lowest);
    const shortest = trip.answer.lines.find((line) => line.shortest);
    // Without a lowest one, the shortest trip stays strong, or else the shortest walk.
    const fallback = trip.place ? trip.chosen : shortest ?? trip.answer.lines[0];
    const strongest = new Set([trip.chosen, lowest ?? fallback]);
    const others = shownLines().filter((line) => !strongest.has(line));
    for (const other of others) if (!other.shortest) drawRoute(other, { weight: 4, opacity: 0.4 });
    for (const other of others) if (other.shortest) drawRoute(other, { weight: 6, opacity: 0.7 });
    for (const strong of strongest) {
      const extra = strong === lowest ? 3 : 0;
      drawRoute(strong, { color: OUTLINE_COLOR, weight: 10 + 2 * extra });
      drawRoute(strong, { weight: 6 + extra });
    }
    if (boardingRadius()) drawBoardingOptions();
    mark(trip.chosen.board_at, "Embarque", "bottom", "#12305c");
    mark(trip.chosen.alight_at, "Desembarque", "bottom", "#12305c");
  }
  for (const [side, place] of Object.entries(trip.places)) {
    if (place) mark(place, SIDE_LABELS[side], "top", "#b3261e");
  }
  // Drawn last, so that no other label covers it.
  const lowest = trip.chosen && shownLines().find((line) => line.lowest);
  if (lowest) {
    drawRoute(lowest, { opacity: 0 }).bindTooltip("Menor exposição registrada", {
      permanent: true, direction: "top", className: "balloon",
    });
  }
}

export const clearTrip = () => tripLayer.clearLayers();

export function fitTrip(shown = shownLines()) {
  const { origin, destination } = trip.places;
  const points = [origin, destination, ...shown.flatMap(({ route }) => route)];
  const bounds = L.latLngBounds(points.filter(Boolean));
  if (boardingRadius()) {
    bounds.extend(L.latLng(origin.lat, origin.lon).toBounds(2 * boardingRadius()));
  }
  if (isTrip() && bounds.isValid()) fit(bounds, 40);
}
