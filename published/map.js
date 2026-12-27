/** The map: the paths of all the lines, and the trip drawn over them. */

import { $, distance, element, placeMark, stopName } from "./dom.js";
import { destinations, groupLines, tripPaths } from "./lines.js";
import { showLegend } from "./list.js";
import { boardingPlaces, boardingRadius, colorOf, isTrip, shownLines, trip } from "./trip.js";

const TYPE_STYLES = {
  regular: { label: "Regular", color: "#0a6fe0", weight: 1.5 },
  brt: { label: "BRT", color: "#008a99", weight: 1.5 },
  frescao: { label: "Executivo", color: "#7b3ff2", weight: 1.5 },
};
// One direction is wide and the other thin, so both show on the same street.
const DIRECTION_STYLES = [
  { color: "#ffc400", weight: 8 },
  { color: "#039", weight: 3 },
];
/** Whether the panels float over the map, as on a computer. If not, there is a drawer. */
export const WIDE = matchMedia("(min-width: 900px) and (min-height: 600px)");

const INK = "#0b1f55";
const TAP_PX = 15;
const ZOOM_WIDTH = 50; // the zoom buttons would cover the end of a trip
const SIDES = {
  origin: { label: "Origem", color: "#039" },
  destination: { label: "Destino", color: "#ff8a1f" },
};
// The limit of the city, so that the map does not wait for its file to open.
const CITY = [[-23.083, -43.795], [-22.746, -43.097]];
const WORLD = [[-90, -180], [-90, 180], [90, 180], [90, -180]];

export let lines = []; // empty until their paths arrive

export const map = L.map("map", { preferCanvas: true, zoomControl: false, zoomSnap: 0.25 }).fitBounds(CITY);
L.control.zoom({ zoomInTitle: "Aproximar", zoomOutTitle: "Afastar", position: "topright" }).addTo(map);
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

let limit = []; // the rings of the city and its islands, as [longitude, latitude]

/** Fade what is outside the city: the lines and the search are only for Rio. */
export function addCity({ features }) {
  limit = features.flatMap(({ geometry }) => geometry.coordinates.flat());
  const rings = limit.map((ring) => ring.map(([lon, lat]) => [lat, lon]));
  const pane = map.createPane("city");
  pane.style.zIndex = 250; // over the streets and under the lines
  pane.style.pointerEvents = "none";
  const style = { pane: "city", interactive: false, renderer: L.svg({ pane: "city", padding: 1 }) };
  L.polygon([WORLD, ...rings], { ...style, stroke: false, fillColor: "#fff", fillOpacity: 0.7 })
    .addTo(map);
  // Without the small rocks in the sea, which would be only dots.
  L.polygon(rings.filter((ring) => ring.length > 60), { ...style, fill: false, color: "#039", weight: 2.5 })
    .addTo(map);
}

/** Tell whether a point is in the city. Without its limit, every point is: the API checks it too. */
export function inCity({ lat, lon }) {
  if (!limit.length) return true;
  let inside = false;
  for (const ring of limit) {
    for (let i = 1; i < ring.length; i++) {
      const [[ax, ay], [bx, by]] = [ring[i - 1], ring[i]];
      if (ay > lat !== by > lat && lon < ax + ((lat - ay) / (by - ay)) * (bx - ax)) inside = !inside;
    }
  }
  return inside;
}

let pick = {};

/** Say what to do when the person taps a line or a place to get on: {line, place}. */
export function onPick(actions) {
  pick = actions;
}

/** Return how much of each side of the map the panels cover, in pixels. */
function covered() {
  const top = $("top").getBoundingClientRect();
  const credits = map.attributionControl.getContainer().offsetHeight;
  if (WIDE.matches) return { left: top.right, top: 0, bottom: credits + $("diagram").offsetHeight };
  const drawer = $("drawer").getBoundingClientRect();
  const isBeside = drawer.width < innerWidth; // on a phone held sideways
  return isBeside
    ? { left: drawer.right, top: top.bottom, bottom: credits }
    : { left: 0, top: top.bottom, bottom: credits + drawer.height };
}

let fitted = null; // what the map was last moved to show

/** Fit the map in the part of it that no panel covers. */
function fit(bounds, margin = 10, right = ZOOM_WIDTH) {
  fitted = [bounds, margin, right];
  map.invalidateSize({ animate: false }); // its size changes with the window
  const { left, top, bottom } = covered();
  const { x, y } = map.getSize();
  // With a keyboard open there may be no room left, and Leaflet would lose the map.
  if (x <= left + right + 2 * margin || y <= top + bottom + 2.5 * margin) return;
  map.fitBounds(bounds, {
    paddingTopLeft: [left + margin, top + 1.5 * margin], // a label may be above its place
    paddingBottomRight: [right + margin, bottom + margin],
    maxZoom: 16,
    animate: false, // Leaflet ignores a new view while it is still zooming
  });
}

export const fitCity = () => fit(CITY, 6, 0); // it is below the zoom buttons

/** Show something beside a point of the map, where no panel covers it. */
export function showPopup({ lat, lon }, content, className = "") {
  const { left, top, bottom } = covered();
  L.popup({ className,
    autoPanPaddingTopLeft: [left + 10, top + 10], autoPanPaddingBottomRight: [10, bottom + 10] })
    .setLatLng([lat, lon]).setContent(content).openOn(map);
}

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

function mark({ lat, lon }, side, isNorth) {
  const dot = L.circleMarker([lat, lon], { radius: 7, color: "#fff", weight: 2,
    fillColor: SIDES[side].color, fillOpacity: 1, interactive: false }).addTo(tripLayer);
  if (trip.choosing) return; // the names of the places to get on need the room
  dot.bindTooltip(SIDES[side].label, {
    permanent: true, direction: isNorth ? "top" : "right", className: `pin ${side}`,
  });
}

/** Draw a trip from where the person gets on to where they get off. */
function drawRoute(line, style) {
  return L.polyline(line.route, { color: colorOf(line), opacity: 1, interactive: false, ...style })
    .addTo(tripLayer);
}

const overlap = (a, b) =>
  a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;

/** Draw the places to get on, each with its name where it covers nothing else. */
function drawPlaces() {
  const markers = boardingPlaces().map(({ option, walk }, i) => {
    const icon = L.divIcon({ className: option === trip.place ? "place chosen" : "place",
      iconSize: [44, 44], html: placeMark(i) });
    const marker = L.marker([option.at.lat, option.at.lon], { icon,
      title: `Embarcar em ${stopName(option)}, a ${distance(walk)}` })
      .on("click", () => pick.place(option)).addTo(tripLayer);
    const label = element("span", stopName(option));
    label.append(element("small", `${distance(walk)} a pé`));
    return { marker, label };
  });
  if (!WIDE.matches) return; // there is no room: the letters point to the list
  const taken = markers.map(({ marker }) => marker.getElement().getBoundingClientRect());
  for (const { marker, label } of markers) {
    const fits = ["right", "left", "bottom", "top"].some((direction) => {
      const away = { right: [22, 0], left: [-22, 0], bottom: [0, 22], top: [0, -22] }[direction];
      marker.unbindTooltip().bindTooltip(label, { permanent: true, direction, offset: away,
        className: "stop", opacity: 1 });
      const box = marker.getTooltip().getElement().getBoundingClientRect();
      if (taken.some((other) => overlap(box, other))) return false;
      taken.push(box);
      return true;
    });
    if (!fits) marker.unbindTooltip(); // its name is in the list
  }
}

/** Draw the circle around the origin and what can be tapped in it. */
function drawBoardingOptions() {
  const { lat, lon } = trip.places.origin;
  L.circle([lat, lon], { radius: boardingRadius(), color: "#039", weight: 2,
    dashArray: "2 6", fillOpacity: 0.08, interactive: false }).addTo(tripLayer);
  const south = L.latLng(lat, lon).toBounds(2 * boardingRadius()).getSouth();
  L.marker([south, lon], { icon: L.divIcon({ className: "radius", iconSize: [58, 24],
    html: distance(boardingRadius()) }), interactive: false, keyboard: false }).addTo(tripLayer);
  if (trip.choosing) drawPlaces();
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

/** Draw a trip over a border, so that it stands out from the streets. */
function drawBordered(line, weight, [border, width], [edge, edgeWidth]) {
  drawRoute(line, { color: edge, weight: edgeWidth });
  drawRoute(line, { color: border, weight: width });
  drawRoute(line, { weight });
}

export function drawTrip() {
  if (!isTrip()) return;
  network.setStyle({ stroke: false });
  showLegend([]);
  tripLayer.clearLayers();
  const { origin, destination } = trip.places;
  if (trip.chosen) {
    // The whole line, faint: only the trip itself is strong.
    const line = lines.find(({ name }) => name === trip.chosen.name);
    const style = { stroke: true, color: colorOf(trip.chosen), weight: 5, opacity: 0.35 };
    // Without the paths of the lines, which may still be on their way, there is no line.
    const paths = line ? tripPaths(line, trip.chosen.destination) : [];
    for (const path of paths) layers.get(path).setStyle(style);

    // The first ones of the list go over the others.
    const others = shownLines().filter((line) => line !== trip.chosen).reverse();
    for (const other of others) {
      const stands = other.lowest || other.shortest;
      drawBordered(other, 5, [stands ? INK : "#fff", 8], ["#fff", stands ? 11 : 8]);
    }
    drawBordered(trip.chosen, 8, [INK, 13], ["#fff", 17]);
    if (boardingRadius()) drawBoardingOptions();
    for (const { lat, lon } of [trip.chosen.board_at, trip.chosen.alight_at]) {
      L.circleMarker([lat, lon], { radius: 7, color: INK, weight: 4, fillColor: "#fff",
        fillOpacity: 1, interactive: false }).addTo(tripLayer);
    }
  }
  // The labels go away from each other, to stay out of the way of the lines.
  const isNorth = (place, other) => !other || place.lat >= other.lat;
  if (origin) mark(origin, "origin", isNorth(origin, destination));
  if (destination) mark(destination, "destination", isNorth(destination, origin));
}

// Closer or farther, the names of the places have other rooms to fit in.
map.on("zoomend", () => {
  if (trip.choosing) drawTrip();
});

export const clearTrip = () => tripLayer.clearLayers();

/** Return where the points of a route are on the screen, in pixels. */
export function screenPoints(route) {
  const { left, top } = map.getContainer().getBoundingClientRect();
  return route.map((point) => {
    const { x, y } = map.latLngToContainerPoint(point);
    return [left + x, top + y];
  });
}

// A panel that opens or closes changes the size of the map on a phone.
new ResizeObserver(() => map.invalidateSize({ animate: false })).observe(map.getContainer());

// A phone was turned, or the window is so narrow that the panels take other places. On a
// computer the panels stay where they are, and so does what the person was looking at.
let format = { width: innerWidth, isWide: WIDE.matches };
addEventListener("resize", () => {
  const before = format;
  format = { width: innerWidth, isWide: WIDE.matches };
  if (before.width === format.width || (before.isWide && format.isWide)) return; // or a keyboard opened
  if (fitted) fit(...fitted);
});

export function fitTrip(shown = trip.choosing ? [] : shownLines()) {
  const { origin, destination } = trip.places;
  const points = [origin, !trip.choosing && destination, ...shown.flatMap(({ route }) => route)];
  const bounds = L.latLngBounds(points.filter(Boolean));
  if (boardingRadius()) {
    bounds.extend(L.latLng(origin.lat, origin.lon).toBounds(2 * boardingRadius()));
  }
  if (isTrip() && bounds.isValid()) fit(bounds, 24);
}
