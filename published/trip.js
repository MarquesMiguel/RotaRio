/** The trip on the screen: what was asked, the answer and what the person chose from it. */

import { $ } from "./dom.js";

// The maintainer chose green so that this line stands out. It does not mean "safe": the
// notice above the map says so. No other line is green, and none is red.
const LOWEST_COLOR = "#00a86b";
const SHORTEST_COLOR = "#ffc400";
const ROUTE_COLORS = ["#1f6fd6", "#c2338f", "#8a5a2b", "#0097c4", "#7a3fb0", "#475569"];

export const trip = {
  places: { origin: null, destination: null },
  answer: null,
  chosen: null,
  place: null, // the place to get on that the person chose, or null for the whole answer
  // Each change gets a new number, so that a late answer to an older one is ignored.
  version: { origin: 0, destination: 0, search: 0 },
};

/** Tell whether the tab "Trajeto" is open, and not "Linhas". */
export const isTrip = () => $("panel").classList.contains("trip");

export const shownLines = () => (trip.place ?? trip.answer)?.lines ?? [];

/** Return the radius of the circle with the places to get on, or null without a choice. */
export const boardingRadius = () =>
  trip.answer?.boarding_radius_m ??
  (trip.answer?.boarding_places?.length ? trip.answer.walk_limit_m : null);

export function colorOf(line) {
  if (line.lowest) return LOWEST_COLOR;
  // A line keeps its color when the person chooses another place to get on.
  const own = trip.answer.lines.includes(line)
    ? line
    : trip.answer.lines.find(({ name }) => name === line.name);
  if (own.shortest) return SHORTEST_COLOR;
  const others = trip.answer.lines.filter(({ shortest }) => !shortest);
  return ROUTE_COLORS[others.indexOf(own) % ROUTE_COLORS.length];
}
