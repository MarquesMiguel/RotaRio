/** The panel: the message, the list of buttons and the legend. */

import { $, day, distance, element, stopName, stroke } from "./dom.js";
import { describeDay } from "./places.js";
import { isTrip, trip } from "./trip.js";

export const HINT = "Digite um bairro, uma parada ou um endereço, ou toque no mapa.";

let message = [[], HINT]; // what showItems shows in the tab "Trajeto"

/** Describe a line of the search as an item of the list, named after the line or the stop. */
export function describeLine(line, bandText, isBoardingOption) {
  const stop = (end) => `${stopName(end)}, ${distance(end.walk_m)} a pé em linha reta`;
  const { start, end } = line.departures;
  let hours = `Saídas do ponto inicial: ${start} às ${end}.`;
  if (start === end) hours = `Saída única do ponto inicial: ${start}.`;
  if (start === "00:00" && end === "24:00") hours = "Saídas do ponto inicial: o dia todo.";
  const name = `${line.name} → ${line.destination}`;
  return {
    title: isBoardingOption ? stopName(line.board) : name,
    className: line.lowest ? "lowest" : "",
    badges: [
      line.lowest && { text: "Menor exposição registrada", className: "badge lowest" },
      line.shortest && { text: "Menor percurso", className: "badge" },
    ].filter(Boolean),
    details: [
      bandText,
      isBoardingOption && `Linha ${name}`,
      `Embarque: ${stop(line.board)}`,
      `Desembarque: ${stop(line.alight)}`,
      `${distance(line.bus_m)} de ônibus. ${hours}`,
      line.also?.length && `Também nestas paradas: ${line.also.join(", ")}.`,
    ].filter(Boolean),
    warnings: [
      line.crosses_water && "O caminho a pé em linha reta cruza a água: confira se dá para chegar.",
      line.long_walk && "Caminhada de mais de 400 m.",
      line.near_start && "Primeira hora: o horário é aproximado e o ônibus pode ainda não ter chegado à parada.",
      line.near_end && "Última hora: confira se o ônibus ainda vai passar.",
    ].filter(Boolean),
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

/** Show a message and a list of buttons: {title, className, color, badges, details, warnings, choose}. */
export function showItems(items, status, extra = "") {
  $("status").textContent = status;
  $("extra").textContent = extra;
  const hours = isTrip() && trip.answer?.day;
  $("day").textContent = hours ? describeDay(hours, day(trip.answer.date)) : "";
  $("list").replaceChildren(
    ...items.map(({ title, className = "", color, badges = [], details = [], warnings = [], choose }) => {
      const button = element("button", "", { type: "button", className });
      button.setAttribute("aria-pressed", false);
      if (color) button.append(stroke(color, 5));
      button.append(element("strong", title));
      for (const { text, className } of badges) button.append(" ", element("span", text, { className }));
      button.append(
        ...details.map((text) => element("small", text)),
        ...warnings.map((text) => element("small", text, { className: "warning" })),
      );
      button.addEventListener("click", () => choose(button));
      const item = element("li");
      item.append(button);
      return item;
    }),
  );
  $("list").scrollTop = 0;
}

export function say(items, status, extra) {
  message = [items, status, extra];
  if (!isTrip()) return;
  showItems(...message);
  // On a phone the message is below the form. The hint shows while typing: no scrolling.
  if (status !== HINT) $("status").scrollIntoView({ block: items.length ? "start" : "nearest" });
}

/** Show the last message of the tab "Trajeto" again. */
export const showMessage = () => showItems(...message);
