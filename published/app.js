/** Puts the page together: the two tabs, the map and the list of all the lines. */

import {
  backToList, choose, choosePlace, closeBoarding, closeLine, offerBoarding, openLine, pressChosen,
  showPlaces,
} from "./answer.js";
import { shortCredit, showCredits } from "./credits.js";
import { startDialogs } from "./dialogs.js";
import { $, count } from "./dom.js";
import { raise, startDrawer } from "./drawer.js";
import { offerPoint, startForm } from "./form.js";
import { destinations, findLines } from "./lines.js";
import { nameParts, press, showItems, showMessage } from "./list.js";
import {
  addCity, addPaths, clearTrip, drawLine, drawNetwork, drawTrip, fitCity, fitTrip, lines, linesNear, map,
  onPick, WIDE,
} from "./map.js";
import { ROUTE_COLORS, isTrip, trip } from "./trip.js";

const DOUBLE_TAP_MS = 300; // a second tap before this is to zoom, and marks nothing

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
  const items = found.map((line) => {
    const { number, kind } = nameParts(line.name);
    return {
      plate: number,
      color: ROUTE_COLORS[0],
      title: destinations(line.paths),
      kind,
      choose: (button) => select(line, button),
    };
  });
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
  raise();
  showList(found, `${count(found)} perto do toque. Escolha uma ou aproxime o mapa.`);
}

function showTab(toTrip) {
  document.body.classList.toggle("trip", toTrip);
  $("show-trip").setAttribute("aria-pressed", toTrip);
  $("show-lines").setAttribute("aria-pressed", !toTrip);
  $("by-number").hidden = toTrip;
  raise();
  map.closePopup();
  showPlaces();
  if (toTrip) {
    showMessage();
    pressChosen();
    drawTrip();
    fitTrip();
    if (WIDE.matches && trip.chosen && !trip.choosing) openLine({ moves: false });
  } else {
    closeLine();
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
  startDialogs();
  startDrawer();
  load("municipality.geojson").then(addCity).catch(console.error); // the API checks the limit too
  const sources = await load("sources.json");
  showCredits(sources);
  map.attributionControl.addAttribution(shortCredit("Linhas: SMTR", sources["lines.geojson"]));

  onPick({ line: choose, place: choosePlace });
  let taps = []; // the ones that may still be the start of a double tap
  map.on("click", ({ latlng, layerPoint, originalEvent }) => {
    if (!isTrip()) return listNear(layerPoint);
    if (originalEvent.detail > 1) return;
    taps.push(setTimeout(() => {
      if (isTrip()) offerPoint(latlng.wrap());
    }, DOUBLE_TAP_MS));
  });
  map.on("dblclick", () => {
    taps.forEach(clearTimeout);
    taps = [];
  });
  $("show-trip").addEventListener("click", () => showTab(true));
  $("show-lines").addEventListener("click", () => showTab(false));
  $("number").addEventListener("input", () => {
    showAll();
    search();
  });
  $("elsewhere").addEventListener("click", offerBoarding);
  $("back").addEventListener("click", closeBoarding);
  $("all").addEventListener("click", () => {
    if (isTrip()) return choosePlace(null);
    $("number").value = "";
    showAll();
    search();
    fitCity();
    $("number").focus();
  });
  $("diagram").addEventListener("click", ({ target }) => {
    if (target.matches(".close-line")) backToList();
  });
  startForm();
  showTab(true);
  fitCity();
  showPaths(paths);
}
