/** Puts the page together: the two tabs, the map and the list of all the lines. */

import { choose, choosePlace, pressChosen, showPlaces } from "./answer.js";
import { shortCredit, showCredits } from "./credits.js";
import { $, count } from "./dom.js";
import { offerPoint, startForm } from "./form.js";
import { destinations, findLines } from "./lines.js";
import { press, showItems, showMessage } from "./list.js";
import {
  addPaths, clearTrip, drawLine, drawNetwork, drawTrip, fitNetwork, fitTrip, lines, linesNear, map,
  onPick, showMarked,
} from "./map.js";
import { isTrip, trip } from "./trip.js";

let notReady = "Carregando as linhas…"; // why the tab "Linhas" has no lines, or ""

async function load(file) {
  const response = await fetch(file);
  if (!response.ok) throw new Error(`${file}: ${response.status}`);
  return response.json();
}

function showAll() {
  drawNetwork();
  $("all").hidden = true;
  press(null);
}

function select(line, button) {
  drawLine(line);
  $("all").hidden = false;
  press(button);
}

function showList(found, status) {
  const items = found.map((line) => ({
    title: line.name,
    details: [destinations(line.paths)],
    choose: (button) => select(line, button),
  }));
  showItems(items, status);
}

function search() {
  if (notReady) return showItems([], notReady);
  const found = findLines(lines, $("number").value);
  showList(
    found,
    found.length
      ? `${count(found)}. Escolha uma ou toque em uma rua.`
      : "Nenhuma linha com esse número.",
  );
}

function listNear(layerPoint) {
  const found = linesNear(layerPoint);
  if (!found.length) return;
  $("number").value = "";
  showAll();
  showList(found, `${count(found)} perto do toque. Escolha uma ou aproxime o mapa.`);
}

function showTab(toTrip) {
  $("panel").classList.toggle("trip", toTrip);
  $("show-trip").setAttribute("aria-pressed", toTrip);
  $("show-lines").setAttribute("aria-pressed", !toTrip);
  for (const id of ["trip", "credits"]) $(id).hidden = !toTrip;
  $("by-number").hidden = toTrip;
  map.closePopup();
  showPlaces();
  if (toTrip) {
    showMessage();
    pressChosen();
    drawTrip();
    fitTrip();
  } else {
    showMarked();
    clearTrip();
    showAll();
    search();
  }
}

/** Show the paths of the lines once they arrive. The search does not wait for them. */
async function showPaths(download) {
  try {
    addPaths(await download);
    notReady = "";
    $("number").disabled = false;
  } catch (error) {
    console.error(error);
    notReady = "Não foi possível carregar o mapa das linhas. Recarregue a página.";
  }
  if (isTrip()) return drawTrip();
  showAll();
  search();
}

export async function start() {
  const paths = load("lines.geojson");
  paths.catch(() => {}); // showPaths explains it
  const sources = await load("sources.json");
  showCredits(sources);
  map.attributionControl.addAttribution(shortCredit("Linhas: SMTR", sources["lines.geojson"]));

  onPick({ line: choose, place: choosePlace });
  map.on("click", ({ latlng, layerPoint }) => {
    if (isTrip()) offerPoint(latlng.wrap());
    else listNear(layerPoint);
  });
  $("show-trip").addEventListener("click", () => showTab(true));
  $("show-lines").addEventListener("click", () => showTab(false));
  $("number").addEventListener("input", () => {
    showAll();
    search();
  });
  $("place").addEventListener("change", ({ target }) => {
    choosePlace(trip.answer.boarding_places[target.selectedIndex - 1] ?? null);
  });
  $("all").addEventListener("click", () => {
    if (isTrip()) return choosePlace(null);
    $("number").value = "";
    showAll();
    search();
    fitNetwork();
    $("number").focus();
  });
  startForm();
  showTab(true);
  showPaths(paths);
}
