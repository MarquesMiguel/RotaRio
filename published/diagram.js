/** The trip as a straight line with its stops. The route leaves the map and becomes it. */

import { $, distance, element, plate, stopName } from "./dom.js";
import { bandText } from "./exposure.js";
import { hoursText, nameParts, warningsOf } from "./list.js";
import { WIDE, screenPoints } from "./map.js";
import { colorOf, shownLines } from "./trip.js";

const FLIGHT_MS = 1500;
const LAG = 0.3; // the end of the trip leaves the map a little after its start
const STEPS = 140;
const INK = "#0b1f55";
const END_MARGIN = 100; // room for the walks, beside the line
const NAME_GAP = 25; // between two names, so that they can be read
// On a phone the line is vertical, beside the texts of the two ends.
const TALL = { x: 20, start: 42, end: 476, height: 518, nameGap: 21, endGap: 58 };
const still = matchMedia("(prefers-reduced-motion: reduce)");

let shown = null;
let stop = () => {}; // ends the animation that is running

function draw(tag, attributes, text = "") {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.textContent = text;
  return node;
}

/** The name without the number of the stop sector ("BRS") and the side of the street. */
const shortName = ({ stop }) => stop.split(" :: ")[0].replace(/^BRS [\d,I]+: /, "");

/** Choose the names that fit, from the first stop on. Every stop has its mark. */
function named(places, length, gap, endGap) {
  let last = endGap - gap;
  return places.filter(({ at }) => {
    if (at - last < gap || length - at < endGap) return false;
    last = at;
    return true;
  });
}

/** Return the parts that also fly: the line and the marks of the stops. */
function lineParts(points, marks, color) {
  const d = `M${points.map((point) => point.map((n) => n.toFixed(1)).join(" ")).join("L")}`;
  const path = { d, fill: "none", "stroke-linecap": "round", "stroke-linejoin": "round" };
  return [
    draw("path", { ...path, stroke: INK, "stroke-width": 17 }),
    draw("path", { ...path, stroke: color, "stroke-width": 12 }),
    ...marks.map(([x, y], i) => {
      const isEnd = i === 0 || i === marks.length - 1;
      return draw("circle", { cx: x.toFixed(1), cy: y.toFixed(1), r: isEnd ? 9 : 3.2,
        fill: "#fff", stroke: INK, "stroke-width": isEnd ? 4 : 1.4 });
    }),
  ];
}

/** Draw the straight line. Return its drawing and where each part of the trip is in it. */
function straight(line, width) {
  const tall = !WIDE.matches;
  const [start, end] = tall ? [TALL.start, TALL.end] : [END_MARGIN, width - END_MARGIN];
  const height = tall ? TALL.height : 122;
  const point = (at) => (tall ? [TALL.x, at] : [at, height - 16]);
  const length = end - start;
  const places = (line.middle_stops ?? []).map((item) => ({
    text: shortName(item), at: (item.bus_m / line.bus_m) * length,
  }));
  const fractions = [0, ...places.map(({ at }) => at / length), 1];
  const place = (fraction) => point(start + fraction * length);

  const walk = tall ? 38 : 74;
  const [[ax, ay], [bx, by], [cx, cy], [dx, dy]] =
    [start - walk, start - 12, end + 12, end + walk].map(point);
  const drawing = draw("svg", { width, height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": true });
  const names = tall
    ? named(places, length, TALL.nameGap, TALL.endGap)
    : named(places, length, NAME_GAP, NAME_GAP);
  drawing.append(
    draw("path", { d: `M${ax} ${ay}L${bx} ${by}M${cx} ${cy}L${dx} ${dy}`, stroke: INK,
      "stroke-width": 4, "stroke-linecap": "round", "stroke-dasharray": "0.1 9" }),
    draw("circle", { cx: ax, cy: ay, r: 8, fill: "#039" }),
    draw("circle", { cx: dx, cy: dy, r: 8, fill: "#ff8a1f", stroke: INK, "stroke-width": 2 }),
    ...lineParts([place(0), place(1)], fractions.map(place), colorOf(line)),
    ...names.map(({ text, at }) => {
      const [x, y] = point(start + at);
      const cut = !tall && text.length > 20 ? `${text.slice(0, 19).trimEnd()}…` : text;
      const transform = tall
        ? `translate(${x + 20} ${y + 4.5})`
        : `translate(${x + 3} ${y - 15}) rotate(-36)`;
      const name = draw("text", { transform }, cut);
      name.style.transitionDelay = `${Math.round((at / length) * 300)}ms`;
      return name;
    }),
  );
  return { drawing, fractions, place };
}

/** Return a function that gives the point of a route at a fraction of its length. */
function along(points) {
  const lengths = [0];
  for (let i = 1; i < points.length; i++) {
    const [[ax, ay], [bx, by]] = [points[i - 1], points[i]];
    lengths.push(lengths[i - 1] + Math.hypot(bx - ax, by - ay));
  }
  return (fraction) => {
    const target = fraction * lengths.at(-1);
    const i = Math.max(1, lengths.findIndex((length) => length >= target));
    const part = (target - lengths[i - 1]) / (lengths[i] - lengths[i - 1] || 1);
    return points[i].map((end, axis) => points[i - 1][axis] + (end - points[i - 1][axis]) * part);
  };
}

const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);

/** Move the route from the map to the straight line. */
function fly(line, { drawing, fractions, place }) {
  const box = drawing.getBoundingClientRect();
  const onMap = along(screenPoints(line.route));
  const steps = Array.from({ length: STEPS + 1 }, (_, i) => i / STEPS);
  const overlay = draw("svg", { class: "flight", "aria-hidden": true });
  const color = colorOf(line);
  const position = (fraction, time) => {
    const progress = ease(Math.min(1, Math.max(0, time * (1 + LAG) - LAG * fraction)));
    const [x, y] = onMap(fraction);
    const [toX, toY] = place(fraction);
    const lift = 22 * Math.sin(Math.PI * progress);
    return [x + (box.x + toX - x) * progress, y + (box.y + toY - y) * progress - lift];
  };
  let frame;
  const start = performance.now();
  const step = (now) => {
    const time = Math.min(1, Math.max(0, (now - start) / FLIGHT_MS));
    if (time === 1) return stop();
    const at = (fraction) => position(fraction, time);
    overlay.replaceChildren(...lineParts(steps.map(at), fractions.map(at), color));
    frame = requestAnimationFrame(step);
  };
  stop = () => {
    cancelAnimationFrame(frame);
    overlay.remove();
    drawing.classList.remove("waiting");
    stop = () => {};
  };
  drawing.classList.add("waiting");
  document.body.append(overlay);
  step(start);
}

function endText(className, title, end) {
  const text = element("p", "", { className: `end ${className}` });
  text.append(
    element("small", title),
    element("strong", stopName(end)),
    element("span", `${distance(end.walk_m)} a pé em linha reta`),
  );
  return text;
}

function header(line) {
  const { number, kind } = nameParts(line.name);
  const title = element("h2", `para ${line.destination}`);
  if (kind) title.append(element("small", ` (${kind})`));
  const texts = element("div");
  texts.append(title, element("p", bandText(line, shownLines())));
  const close = element("button", "Fechar", { type: "button", className: "close-line" });
  const top = element("div", "", { className: "line-top" });
  top.append(plate(number, colorOf(line)), texts, element("p", hoursText(line), { className: "hours" }), close);
  return top;
}

function stopsButton(line) {
  const text = element("p", "", { className: "ride" });
  text.append(element("strong", distance(line.bus_m)));
  // The site is published some minutes before the API, which may not send the stops yet.
  if (!line.middle_stops) return text;
  const count = line.middle_stops.length;
  if (!count) {
    text.append(element("span", "Nenhuma parada no caminho"));
    return text;
  }
  const label = count === 1 ? "1 parada no caminho" : `${count} paradas no caminho`;
  const button = element("button", label, { type: "button" });
  button.dataset.dialog = "about-stops";
  $("title-stops").textContent = `${label} da linha ${line.name}`;
  $("stops").replaceChildren(
    ...line.middle_stops.map((item) =>
      element("li", `${stopName(item)}, a ${distance(item.bus_m)} do embarque`)),
  );
  text.append(button);
  return text;
}

/** Show the trip of a line. It moves only when a person has just asked for it. */
export function showDiagram(line, { moves = false } = {}) {
  stop();
  shown = line;
  const section = $("diagram");
  section.hidden = false;
  const box = element("div", "", { className: "drawing" });
  section.replaceChildren(header(line), box);
  const result = straight(line, box.clientWidth);
  box.append(
    result.drawing,
    endText("board", "Embarque", line.board),
    stopsButton(line),
    endText("alight", "Desembarque", line.alight),
  );
  const notes = warningsOf(line);
  if (line.also?.length) notes.push(`Também nestas paradas: ${line.also.join(", ")}.`);
  section.append(...notes.map((text) => element("p", text, { className: "warning" })));
  section.scrollTop = 0;
  if (moves && !still.matches && line.route.length > 1) fly(line, result);
}

export function hideDiagram() {
  stop();
  shown = null;
  $("diagram").hidden = true;
  $("diagram").replaceChildren();
}

// The line is horizontal or vertical, and as long as the space it has.
let width = innerWidth;
addEventListener("resize", () => {
  if (shown && innerWidth !== width) showDiagram(shown);
  width = innerWidth;
});
