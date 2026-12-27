/** The trip on the screen: what was asked, the answer and what the person chose from it. */

// The maintainer chose green so that this line stands out. It does not mean "safe": the
// notice on the page says so. No other line is green, and none is red.
const LOWEST_COLOR = "#00b368";
const SHORTEST_COLOR = "#ffd700";
// Neither orange: with green and yellow it would look like a traffic light.
export const ROUTE_COLORS = ["#0a6fe0", "#d11c7e", "#7b3ff2", "#8d5524", "#008a99", "#475569"];

export const trip = {
  places: { origin: null, destination: null },
  answer: null,
  chosen: null,
  place: null, // the place to get on that the person chose, or null for the whole answer
  choosing: false, // whether the person is choosing a place to get on
  // Each change gets a new number, so that a late answer to an older one is ignored.
  version: { origin: 0, destination: 0, search: 0 },
};

/** Tell whether the tab "Trajeto" is open, and not "Linhas". */
export const isTrip = () => document.body.classList.contains("trip");

export const shownLines = () => (trip.place ?? trip.answer)?.lines ?? [];

/** Return the radius of the circle with the places to get on, or null without a choice. */
export const boardingRadius = () =>
  trip.answer?.boarding_radius_m ??
  (trip.answer?.boarding_places?.length ? trip.answer.walk_limit_m : null);

/** Return the places to get on, the nearest first, each with its walk. */
export function boardingPlaces() {
  const places = (trip.answer?.boarding_places ?? []).map((option) => {
    const { lat, lon } = option.at;
    // The first line of the list may stop somewhere else near this place.
    const { board } = option.lines.find(({ board_at: at }) => at.lat === lat && at.lon === lon);
    return { option, walk: board.walk_m };
  });
  return places.sort((a, b) => a.option.crosses_water - b.option.crosses_water || a.walk - b.walk);
}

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
