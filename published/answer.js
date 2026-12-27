/** The answer of a search: the list, the places to get on and what the person chooses. */

import { $, count, distance, element, stopName } from "./dom.js";
import { bandText, explain } from "./exposure.js";
import { describeLine, HINT, press, say } from "./list.js";
import { drawTrip, fitTrip } from "./map.js";
import { boardingRadius, colorOf, isTrip, shownLines, trip } from "./trip.js";

export function choose(line) {
  trip.chosen = line;
  pressChosen();
  // After a tap on the map, the item and its warnings may be out of sight in the list.
  $("list").querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest" });
  drawTrip();
  fitTrip([line]);
}

/** Offer the places to get on in the panel too: on the map they can be too close to tap. */
export function showPlaces() {
  const options = trip.answer?.boarding_places ?? [];
  $("by-place").hidden = !isTrip() || !options.length;
  if (!isTrip()) return;
  $("all").hidden = !trip.place;
  const texts = options.map((option) => {
    const { lat, lon } = option.at;
    // The first line of the list may stop somewhere else near this place.
    const { board } = option.lines.find(({ board_at: at }) => at.lat === lat && at.lon === lon);
    const walk = distance(board.walk_m); // two places can have the same name
    return `${stopName(option)}, a ${walk}${option.crosses_water ? " (cruza a água)" : ""}`;
  });
  $("place").replaceChildren(
    ...["O melhor local de cada linha", ...texts].map((text) => element("option", text)),
  );
  $("place").selectedIndex = options.indexOf(trip.place) + 1;
}

/** Show only the lines that stop near a place to get on, or every line again. */
export function choosePlace(option) {
  trip.place = option;
  [trip.chosen] = shownLines();
  showAnswer();
  drawTrip();
  fitTrip();
}

export function showAnswer() {
  const { walk_limit_m: limit, unchecked_lines: unchecked } = trip.answer;
  const found = shownLines();
  const radius = trip.answer.boarding_radius_m;
  const items = found.map((line) => ({
    ...describeLine(line, bandText(line, found), Boolean(radius)),
    color: colorOf(line),
    choose: () => choose(line),
  }));
  let status = "Não encontramos linha direta entre esses pontos nesse horário.";
  if (trip.place) {
    status = `Embarque a até 400 m da parada ${stopName(trip.place)}: ${count(found)}. ${explain(found, limit)}`;
  } else if (found.length && limit) {
    status = `${found.length === 1 ? "1 linha direta" : `${found.length} linhas diretas`}. ${explain(found, limit)}`;
    if (boardingRadius()) {
      status += " Para embarcar em outro lugar, escolha um ponto do círculo ou use a caixa “Embarque”.";
    }
  } else if (radius) {
    const places = found.length === 1
      ? "1 local de embarque"
      : `${found.length} locais de embarque, para você escolher na lista ou no mapa`;
    status = `Nenhuma linha a até 1 km. No círculo de ${distance(radius)} em volta da origem, mostramos ${places}. ${explain(found, limit)}`;
  } else if (found.length) {
    const walk = Math.max(found[0].board.walk_m, found[0].alight.walk_m);
    status = `Nenhuma linha a até 1 km. A de menor caminhada exige ${distance(walk)} a pé em uma das pontas. ${explain(found, limit)}`;
  }
  const passes = unchecked.length === 1 ? "Também passa" : "Também passam";
  const extra = unchecked.length
    ? `${passes} perto dos dois pontos, mas não conferimos paradas, sentido nem horário: ${unchecked.join(", ")}.`
    : "";
  say(items, status, extra);
  showPlaces();
  pressChosen();
}

export function pressChosen() {
  if (isTrip() && trip.chosen) {
    press($("list").querySelectorAll("button")[shownLines().indexOf(trip.chosen)]);
  }
}

export function dropAnswer(status = HINT) {
  trip.version.search++;
  trip.answer = trip.chosen = trip.place = null;
  showPlaces();
  say([], status);
}
