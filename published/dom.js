/** Small helpers to write on the page. */

export const $ = (id) => document.getElementById(id);

export function element(tag, text = "", properties = {}) {
  return Object.assign(document.createElement(tag), { textContent: text }, properties);
}

export const day = (iso) => iso.split("-").reverse().join("/");

export function distance(meters) {
  if (meters < 1000) return `${meters} m`;
  return `${(meters / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} km`;
}

/** The mark of a place to get on, on the map and in the list: a bus or, on a phone, a letter. */
export function placeMark(index) {
  const mark = element("span", "", { className: "mark" });
  const icon = document.querySelector("#elsewhere svg").cloneNode(true);
  mark.append(icon, element("span", String.fromCharCode(65 + index)));
  return mark;
}

const DARK_TEXT = new Set(["#00b368", "#ffd700"]); // white text would not have enough contrast

/** The number of a line over its color. */
export function plate(number, color) {
  const box = element("span", number, { className: "plate" });
  box.style.background = color;
  if (DARK_TEXT.has(color)) box.classList.add("dark");
  return box;
}

/** A short stroke in the color that a line has on the map. */
export function stroke(color, weight) {
  const line = element("i");
  line.style.borderTop = `${weight}px solid ${color}`;
  return line;
}

export const stopName = ({ stop }) => stop.replaceAll(" :: ", ", ");

export const count = (found) => (found.length === 1 ? "1 linha" : `${found.length} linhas`);
