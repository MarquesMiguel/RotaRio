/** The panel: the message, the list of buttons and the legend. */

import { $, day, distance, element, plate, stopName, stroke } from "./dom.js";
import { raise } from "./drawer.js";
import { describeDay } from "./places.js";
import { isTrip, trip } from "./trip.js";

export const HINT = "Digite um bairro, uma parada ou um endereço, ou toque no mapa.";

let message = [[], ""]; // what showItems shows in the tab "Trajeto"

/** Split a name such as "435 · Em teste". A few lines have no number, only words. */
export function nameParts(name) {
  const [number, ...kind] = name.split(" · ");
  return { number, kind: kind.join(", ") };
}

export function hoursText({ departures: { start, end } }) {
  if (start === end) return `Saída única do ponto inicial: ${start}`;
  if (start === "00:00" && end === "24:00") return "Saídas do ponto inicial: o dia todo";
  return `Saídas do ponto inicial: ${start} às ${end}`;
}

export const warningsOf = (line) => [
  line.crosses_water && "O caminho a pé em linha reta cruza a água: confira se dá para chegar.",
  line.long_walk && "Caminhada de mais de 400 m.",
  line.near_start && "Primeira hora: o horário é aproximado e o ônibus pode ainda não ter chegado à parada.",
  line.near_end && "Última hora: confira se o ônibus ainda vai passar.",
].filter(Boolean);

/** Describe a line of the search as an item of the list, named after the line or the stop. */
export function describeLine(line, bandText, isBoardingOption) {
  const { number, kind } = nameParts(line.name);
  const name = `para ${line.destination}`;
  const marks = [
    line.lowest && "menor exposição registrada",
    line.shortest && "menor percurso",
  ].filter(Boolean).join(" e ");
  return {
    plate: number,
    title: isBoardingOption ? stopName(line.board) : name,
    kind,
    mark: marks && marks[0].toUpperCase() + marks.slice(1),
    details: [
      isBoardingOption && `Linha ${number}, ${name}`,
      // The other lines are under the title of their band.
      line.shortest && !line.lowest && bandText,
      `${distance(line.bus_m)} de ônibus, ${distance(line.board.walk_m + line.alight.walk_m)} a pé`,
    ].filter(Boolean),
    warnings: warningsOf(line),
  };
}

export function showLegend(items) {
  $("legend").replaceChildren(
    ...items.map(({ label, color, weight }) => {
      const item = element("span");
      item.append(stroke(color, Math.max(weight, 3)), label);
      return item;
    }),
  );
}

/** Mark one button of the list as chosen, or none. */
export function press(button) {
  $("list").querySelector("[aria-pressed=true]")?.setAttribute("aria-pressed", false);
  button?.setAttribute("aria-pressed", true);
}

/**
 * Show a message and a list of buttons:
 * {group, icon, plate, color, title, kind, mark, details, warnings, choose}.
 * Without them, the panel closes: there is only the form.
 */
export function showItems(items, status, extra = "") {
  document.body.classList.toggle("quiet", !status && !items.length);
  $("status").textContent = status;
  $("extra").textContent = extra;
  const hours = isTrip() && !trip.choosing && trip.answer?.day;
  $("day").textContent = hours ? describeDay(hours, day(trip.answer.date)) : "";
  $("how").hidden = !hours || !trip.answer.lines.length;
  let last = "";
  $("list").replaceChildren(
    ...items.flatMap(({ group = "", icon, plate: number, color, title, kind, mark, details = [], warnings = [], choose }) => {
      const button = element("button", "", { type: "button" });
      button.setAttribute("aria-pressed", false);
      if (icon) button.append(icon);
      if (number) button.append(plate(number, color));
      const texts = element("span", "", { className: "texts" });
      texts.append(element("strong", title));
      if (kind) texts.append(` (${kind})`);
      texts.append(
        ...(mark ? [element("em", mark)] : []),
        ...details.map((text) => element("small", text)),
        ...warnings.map((text) => element("small", text, { className: "warning" })),
      );
      button.append(texts);
      button.addEventListener("click", () => choose(button));
      const item = element("li");
      item.append(button);
      const heading = group !== last && element("li", group, { className: "group" });
      last = group;
      return heading ? [heading, item] : [item];
    }),
  );
  $("panel").scrollTop = 0;
}

export function say(items, status, extra) {
  message = [items, status, extra];
  if (!isTrip()) return;
  showItems(...message);
  if (!status) return; // while typing
  raise();
  $("status").scrollIntoView({ block: "nearest" }); // on a phone it is below the form
}

/** Show the last message of the tab "Trajeto" again. */
export const showMessage = () => showItems(...message);
