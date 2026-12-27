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

/** A short stroke in the color that a line has on the map. */
export function stroke(color, weight) {
  const line = element("i");
  line.style.borderTop = `${weight}px solid ${color}`;
  return line;
}

export const stopName = ({ stop }) => stop.replaceAll(" :: ", " · ");

export const count = (found) => (found.length === 1 ? "1 linha" : `${found.length} linhas`);
