/** The answer of a search: the list, the places to get on and what the person chooses. */

import { hideDiagram, showDiagram } from "./diagram.js";
import { $, count, distance, element, plate, placeMark, stopName } from "./dom.js";
import { raise } from "./drawer.js";
import { bandText, explain, groupsOf } from "./exposure.js";
import { describeLine, nameParts, press, say, warningsOf } from "./list.js";
import { WIDE, drawTrip, fitTrip } from "./map.js";
import { boardingPlaces, boardingRadius, colorOf, isTrip, shownLines, trip } from "./trip.js";

let listed = []; // the lines in the order of the list

export function choose(line) {
  trip.chosen = line;
  pressChosen();
  drawTrip();
  openLine();
  // The list is hidden on a phone: go on from the trip that took its place.
  if (!WIDE.matches) $("diagram").focus({ preventScroll: true });
  // After a tap on the map, the item and its warnings may be out of sight in the list.
  else $("list").querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest" });
}

/** Open the trip of the chosen line. Its route leaves the map, so the map has to be ready. */
export function openLine({ moves = true } = {}) {
  document.body.classList.add("open");
  raise();
  $("diagram").hidden = false; // the map leaves room for it
  showOthers();
  fitTrip([trip.chosen]);
  showDiagram(trip.chosen, { moves });
}

export function closeLine() {
  if (!document.body.classList.contains("open")) return;
  document.body.classList.remove("open");
  hideDiagram();
}

/** Go back to the list, where the person was. */
export function backToList() {
  closeLine();
  fitTrip();
  $("list").querySelector("[aria-pressed=true]")?.focus();
}

/** On a phone, the other lines are at the bottom of the open one. */
function showOthers() {
  $("others").replaceChildren(...listed.map((line) => {
    const button = element("button", "", { type: "button" });
    button.append(plate(nameParts(line.name).number, colorOf(line)));
    button.setAttribute("aria-label", `Linha ${line.name}, para ${line.destination}`);
    button.setAttribute("aria-pressed", line === trip.chosen);
    button.addEventListener("click", () => choose(line));
    return button;
  }));
}

/** Show the buttons to choose where to get on. */
export function showPlaces() {
  $("elsewhere").hidden = !isTrip() || trip.choosing || !boardingPlaces().length;
  $("back").hidden = !isTrip() || !trip.choosing;
  if (isTrip()) $("all").hidden = !trip.place || trip.choosing;
}

/** List the places to get on and show them closer on the map. */
export function offerBoarding() {
  trip.choosing = true;
  const items = boardingPlaces().map(({ option, walk }, i) => ({
    icon: placeMark(i),
    title: stopName(option),
    details: [`${distance(walk)} a pé · ${count(option.lines)}`],
    warnings: warningsOf(option),
    choose: () => choosePlace(option),
  }));
  closeLine();
  say(items, "De onde você quer embarcar?");
  $("day").textContent = `Paradas a até ${distance(boardingRadius())} da origem, em linha reta. Toque em uma, aqui ou no mapa.`;
  showPlaces();
  fitTrip();
  drawTrip();
  $("list").querySelector("button").focus({ preventScroll: true });
}

/** Go back from the places to the lines. */
export function closeBoarding() {
  showAnswer();
  $("elsewhere").focus({ preventScroll: true });
}

/** Show only the lines that stop near a place to get on, or every line again. */
export function choosePlace(option) {
  trip.place = option;
  showAnswer();
  $(option ? "all" : "elsewhere").focus({ preventScroll: true }); // the button just pressed is gone
}

/** Show the lines found, with the first one chosen. */
export function showAnswer() {
  trip.choosing = false;
  const { walk_limit_m: limit, unchecked_lines: unchecked } = trip.answer;
  const found = shownLines();
  const radius = trip.answer.boarding_radius_m;
  const groups = groupsOf(found);
  listed = groups.flatMap(({ lines }) => lines);
  trip.chosen = listed[0] ?? null;
  const items = groups.flatMap(({ title, lines }) => lines.map((line) => ({
    ...describeLine(line, bandText(line, found), Boolean(radius)),
    group: title,
    color: colorOf(line),
    choose: () => choose(line),
  })));
  let status = "Não encontramos linha direta entre esses pontos nesse horário.";
  if (trip.place) {
    status = `Embarque a até 400 m da parada ${stopName(trip.place)}: ${count(found)}`;
  } else if (found.length && limit) {
    status = found.length === 1 ? "1 linha direta" : `${found.length} linhas diretas`;
  } else if (radius) {
    const places = found.length === 1
      ? "1 local de embarque"
      : `${found.length} locais de embarque, para você escolher na lista ou no mapa`;
    status = `Nenhuma linha a até 1 km. No círculo de ${distance(radius)} em volta da origem, mostramos ${places}. ${explain(found, limit)}`;
  } else if (found.length) {
    const walk = Math.max(found[0].board.walk_m, found[0].alight.walk_m);
    status = `Nenhuma linha a até 1 km. A de menor caminhada exige ${distance(walk)} a pé em uma das pontas. ${explain(found, limit)}`;
  }
  $("order").textContent = explain(found, limit) || `${trip.answer.order}.`;
  if (boardingPlaces().length) {
    $("order").textContent += " Para comparar a partir de outra parada, use “Embarcar em outro lugar”.";
  }
  const passes = unchecked.length === 1 ? "Também passa" : "Também passam";
  const extra = unchecked.length
    ? `${passes} perto dos dois pontos, mas não conferimos paradas, sentido nem horário: ${unchecked.join(", ")}.`
    : "";
  closeLine();
  say(items, status, extra);
  showPlaces();
  pressChosen();
  drawTrip();
  fitTrip();
  // On a phone the trip would hide the list, so it waits for a tap.
  if (WIDE.matches && isTrip() && trip.chosen) openLine();
}

export function pressChosen() {
  if (isTrip() && trip.chosen && !trip.choosing) {
    press($("list").querySelectorAll("button")[listed.indexOf(trip.chosen)]);
  }
}

export function dropAnswer(status = "") {
  trip.version.search++;
  trip.answer = trip.chosen = trip.place = null;
  trip.choosing = false;
  closeLine();
  showPlaces();
  say([], status);
}
