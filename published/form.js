/** The form of a trip: the addresses, the day and the time, and the search they start. */

import { dropAnswer, showAnswer } from "./answer.js";
import { $, distance, element } from "./dom.js";
import { highlightsFirst } from "./exposure.js";
import { HINT, say } from "./list.js";
import { drawTrip, fitTrip, lines, map } from "./map.js";
import {
  askCity, askPhoton, isTooShort, loadNames, namedPlaces, rioNow,
} from "./places.js";
import { askLines } from "./search.js";
import { trip } from "./trip.js";

const ROUGH_LOCATION_M = 400; // same as the limit for a short walk in the search
const SLOW_SEARCH_MS = 3_000; // warn early, so that nobody plans around an answer that may not come
const DAYS_AHEAD = 30; // the hours change often: do not promise them for a distant day
const SIDES = {
  origin: { name: "a origem", pick: "Sair daqui" },
  destination: { name: "o destino", pick: "Chegar aqui" },
};

let names; // the promise of the names of the neighborhoods and stops
let timeChanged = false;
let dateChanged = false;

function setPlace(side, place) {
  trip.version[side]++;
  trip.places[side] = place;
  $(side).value = [place.name, place.area].filter(Boolean).join(", ");
  drawTrip();
}

function refreshTime() {
  const { time, date } = rioNow();
  if (!timeChanged || !$("time").value) $("time").value = time;
  const last = new Date(`${date}T00:00Z`);
  last.setUTCDate(last.getUTCDate() + DAYS_AHEAD);
  $("date").min = date;
  $("date").max = last.toISOString().slice(0, 10);
  // The page may have been open since a day that is over, and an empty date is before any.
  if (!dateChanged || $("date").value < date) $("date").value = date;
}

function offerPlaces(side, found, status, others = []) {
  const items = found.map((place) => ({
    title: place.name,
    details: [place.area].filter(Boolean),
    warnings: [place.note].filter(Boolean),
    choose: () => {
      setPlace(side, place);
      $("go").focus(); // the button just pressed leaves the page
      searchTrip();
    },
  }));
  say([...items, ...others], status);
}

/** Offer to send the typed text to a service. */
function offerService(side, text, ask, title, details) {
  const choose = async () => {
    const current = ++trip.version.search;
    $("go").focus();
    const isCurrent = () => current === trip.version.search;
    if (await locateText(side, text, ask, isCurrent)) searchTrip();
  };
  return { title, details: [details], choose };
}

/** Offer the neighborhoods and stops with the typed name. Return true if the search has to stop. */
async function offerNames(side, text, isCurrent) {
  const { name } = SIDES[side];
  say([], `Procurando ${name}…`);
  const { places, more } = namedPlaces(text, await names);
  if (!isCurrent()) return true;
  if (!places.length) return false;
  const hint = more ? " Há mais resultados: escreva mais do nome." : "";
  const address = offerService(
    side, text, askCity, "Procurar como endereço",
    "O texto digitado será enviado ao buscador da prefeitura.",
  );
  offerPlaces(side, places, `Confirme ${name}: escolha um lugar.${hint}`, [address]);
  return true;
}

/** Find the point of a typed address. Return false if the person has to do something. */
async function locateText(side, text, ask, isCurrent) {
  const { name } = SIDES[side];
  say([], `Procurando ${name}…`);
  let found;
  try {
    found = await ask(text);
  } catch (error) {
    console.error(error);
    if (isCurrent()) {
      say([], "A busca de endereços não respondeu. Tente de novo ou toque no mapa.");
    }
    return false;
  }
  if (!isCurrent()) return false;
  if (found.length === 1 && !found[0].note && ask === askCity) {
    setPlace(side, found[0]);
    return true;
  }
  if (found.length) {
    offerPlaces(side, found, `Confirme ${name}: escolha um lugar ou escreva também o bairro.`);
  } else if (ask === askCity) {
    const photon = offerService(
      side, text, askPhoton, "Procurar no Photon",
      "O texto digitado será enviado a esse serviço externo, que usa dados do OpenStreetMap.",
    );
    say([photon], `O buscador da prefeitura não achou ${name}. Escreva sem abreviações, com “Rua” ou “Avenida”, toque no mapa ou procure em outro serviço.`);
  } else {
    say([], `O Photon também não achou ${name} na cidade. Confira o texto ou toque no mapa.`);
  }
  return false;
}

async function searchTrip() {
  dropAnswer();
  drawTrip();
  refreshTime();
  if (trip.places.origin) trip.version.origin++; // a location still on its way would erase the results
  const current = trip.version.search;
  const isCurrent = () => current === trip.version.search;
  for (const [side, { name }] of Object.entries(SIDES)) {
    if (trip.places[side]) continue;
    const text = $(side).value.trim();
    if (!text) {
      say([], `Falta ${name}. ${HINT}`);
      $(side).focus({ preventScroll: true });
      return;
    }
    if (isTooShort(text)) {
      say([], `Para achar ${name}, escreva pelo menos 3 letras.`);
      $(side).focus({ preventScroll: true });
      return;
    }
    if (await offerNames(side, text, isCurrent)) return;
    if (!(await locateText(side, text, askCity, isCurrent))) return;
  }

  say([], "Buscando linhas…");
  const slow = setTimeout(() => {
    if (isCurrent()) {
      say([], "A busca ainda não respondeu e pode estar indisponível. Vamos continuar tentando por até 1 minuto. Se tiver pressa, veja as linhas na aba “Linhas”.");
    }
  }, SLOW_SEARCH_MS);
  const point = ({ lat, lon }) => ({ lat, lon });
  const date = $("date").value;
  let result;
  try {
    const query = {
      origin: point(trip.places.origin),
      destination: point(trip.places.destination),
      date,
      time: $("time").value,
    };
    result = await askLines(query, isCurrent);
  } catch (error) {
    console.error(error);
    if (isCurrent()) {
      const rest = lines.length ? " O mapa das linhas continua funcionando." : "";
      say([], `A busca de linhas não respondeu. Tente de novo.${rest}`);
    }
    return;
  } finally {
    clearTimeout(slow);
  }
  if (!isCurrent()) return;
  if (result.detail) return say([], result.detail);
  trip.answer = { ...result, date, lines: highlightsFirst(result.lines) };
  trip.chosen = trip.answer.lines[0] ?? null;
  showAnswer();
  drawTrip();
  fitTrip();
}

function useLocation() {
  const failed = "Não foi possível usar sua localização. Digite um endereço ou toque no mapa.";
  dropAnswer("Buscando sua localização…");
  drawTrip();
  const current = ++trip.version.origin;
  const isCurrent = () => current === trip.version.origin;
  navigator.geolocation.getCurrentPosition(
    ({ coords: { latitude: lat, longitude: lon, accuracy } }) => {
      if (!isCurrent()) return;
      dropAnswer(
        accuracy > ROUGH_LOCATION_M
          ? `Localização aproximada: pode errar em até ${distance(Math.round(accuracy))}.`
          : "Localização encontrada.",
      );
      setPlace("origin", { lat, lon, name: "Minha localização" });
      fitTrip();
    },
    () => {
      if (isCurrent()) dropAnswer(failed);
    },
    { enableHighAccuracy: true, timeout: 15_000, maximumAge: 60_000 },
  );
}

/** Offer a point of the map as the origin or the destination. */
export function offerPoint({ lat, lng: lon }) {
  const buttons = Object.entries(SIDES).map(([side, { pick }]) => {
    const button = element("button", pick, { type: "button" });
    button.addEventListener("click", () => {
      map.closePopup();
      dropAnswer();
      setPlace(side, { lat, lon, name: "Ponto no mapa" });
    });
    return button;
  });
  const box = element("div");
  box.append(...buttons);
  L.popup().setLatLng([lat, lon]).setContent(box).openOn(map);
}

export function startForm() {
  $("trip").addEventListener("submit", (event) => {
    event.preventDefault();
    searchTrip();
  });
  $("locate").addEventListener("click", useLocation);
  for (const side of Object.keys(SIDES)) {
    $(side).addEventListener("input", () => {
      const wasDrawn = trip.places[side] || trip.answer;
      trip.version[side]++;
      trip.places[side] = null;
      dropAnswer();
      if (wasDrawn) drawTrip();
    });
  }
  $("time").addEventListener("input", () => {
    timeChanged = Boolean($("time").value);
    dropAnswer();
    drawTrip();
  });
  $("date").addEventListener("input", () => {
    dateChanged = Boolean($("date").value);
    dropAnswer();
    drawTrip();
  });

  names = loadNames().catch((error) => {
    console.error(error);
    return { neighborhoods: [], stops: [] }; // every text goes to the city's service
  });
  refreshTime();
  $("go").disabled = false;
}
