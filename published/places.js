import { distance } from "./dom.js";

const CITY_URL =
  "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Geocode/Geocode_composto_SIURB/GeocodeServer/findAddressCandidates";
const PHOTON_URL = "https://photon.komoot.io/api/";
const RIO_BOX = "-43.80,-23.09,-43.09,-22.74";
const TIMEOUT_MS = 15_000;
const SAME_PLACE_M = 150;
const MIN_LETTERS = 3;
const MAX_NAMED = 8;

// The city's service finds nothing for a shortened street type.
const STREET_TYPES = new Map([
  ["al", "Alameda"],
  ["av", "Avenida"],
  ["est", "Estrada"],
  ["estr", "Estrada"],
  ["lgo", "Largo"],
  ["pc", "Praça"],
  ["pç", "Praça"],
  ["pca", "Praça"],
  ["pça", "Praça"],
  ["r", "Rua"],
  ["trav", "Travessa"],
  ["tv", "Travessa"],
]);

/** Write the street type in full: "Av. Rio Branco" becomes "Avenida Rio Branco". */
export function expand(text) {
  return text
    .trim()
    .replace(/^(\p{L}+)\.?\s+/u, (start, word) => {
      const type = STREET_TYPES.get(word.toLowerCase());
      return type ? `${type} ` : start;
    });
}

/** Write a text in small letters, without accents and punctuation, to compare names. */
const plain = (text) =>
  text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

const PLAIN_TYPES = new Set([...STREET_TYPES.values()].map(plain));
const isAddress = (text) => PLAIN_TYPES.has(plain(expand(text)).split(" ")[0]) && /\d/.test(text);

/** Tell whether a text is too short to look for: it would be in hundreds of names. */
export const isTooShort = (text) => plain(text).length < MIN_LETTERS && !isAddress(text);

function neighborhoodNote(farthest) {
  const stops = farthest
    ? `Há paradas do bairro a até ${distance(farthest)} daqui.`
    : "Não há paradas deste bairro nos nossos dados.";
  return `Ponto aproximado do bairro. ${stops} Se souber, digite o endereço.`;
}

/**
 * Look for neighborhoods and bus stops by name in `names`, the file made by
 * rotario.names. The text does not leave the browser. `more` tells if some were left out.
 */
export function namedPlaces(text, { neighborhoods, stops }) {
  if (isAddress(text)) return { places: [], more: false };
  const words = plain(expand(text));
  const matches = ([name]) => ` ${plain(name)}`.includes(` ${words}`);
  // "Freguesia (Ilha)" is a neighborhood called Freguesia.
  const isWhole = ({ name }) => [name, name.replace(/ \(.*/, "")].map(plain).includes(words);

  const areas = neighborhoods.filter(matches).map(([name, lat, lon, farthest]) => ({
    name, area: "bairro", lat, lon, note: neighborhoodNote(farthest),
  }));
  const named = stops.filter(matches).map(([name, area, lat, lon, apart]) => ({
    name,
    area: `parada no bairro ${neighborhoods[area][0]}`,
    lat,
    lon,
    note: apart
      ? `As paradas com este nome no bairro ficam a até ${distance(apart)} umas das outras.`
      : "",
  }));
  const isPart = (place) => !isWhole(place);
  const places = [
    ...areas.filter(isWhole), ...named.filter(isWhole), ...areas.filter(isPart), ...named.filter(isPart),
  ];
  return { places: places.slice(0, MAX_NAMED), more: places.length > MAX_NAMED };
}

function meters(a, b) {
  const degree = 111_320;
  const east = (a.lon - b.lon) * Math.cos((a.lat * Math.PI) / 180);
  return Math.hypot(a.lat - b.lat, east) * degree;
}

/**
 * Turn the answer of the city's service into places. A place with a note needs to be
 * confirmed by the person, even when it is the only one.
 */
export function cityPlaces(text, candidates) {
  const isStreet = ({ attributes }) => attributes.Addr_type === "StreetName";
  const streets = candidates.filter(isStreet);
  const numbered = candidates.filter((candidate) => !isStreet(candidate));
  // Buildings come first, so an estimate next to one only adds the neighborhood to it.
  const isBuilding = ({ attributes }) => attributes.Addr_type === "PointAddress";
  numbered.sort((a, b) => isBuilding(b) - isBuilding(a));

  const places = [];
  for (const candidate of numbered.length ? numbered : streets) {
    const { StAddr, Nbrhd } = candidate.attributes;
    const place = {
      name: StAddr.replace(/^(\d\S*) (.+)$/, "$2, $1"),
      area: Nbrhd,
      lat: candidate.location.y,
      lon: candidate.location.x,
      note: "",
    };
    const same = places.find((other) => meters(place, other) <= SAME_PLACE_M);
    if (same) {
      same.area ||= place.area;
      continue;
    }
    const numbers = (words) => words.match(/\d+/g) ?? [];
    const missing = numbers(text).some((number) => !numbers(place.name).includes(number));
    if (isStreet(candidate) && missing) {
      place.note = "Não achamos esse número. Este ponto é o meio da rua.";
    } else if (!isStreet(candidate) && !isBuilding(candidate)) {
      place.note = "Ponto estimado pela numeração da rua. Confira o bairro.";
    }
    places.push(place);
  }
  if (streets.length === 1) {
    for (const place of places) place.area ||= streets[0].attributes.Nbrhd;
  }
  return places;
}

/** Turn the answer of Photon into places in the city, without repeating a description. */
export function photonPlaces(features) {
  const places = new Map();
  for (const { properties, geometry } of features) {
    const { name, street, housenumber, district, city, osm_value } = properties;
    if (city !== "Rio de Janeiro") continue;
    const address = [street, housenumber].filter(Boolean).join(", ");
    const area = osm_value === "suburb" ? "bairro" : district;
    const place = {
      name: name ?? address,
      area: [name && address, area].filter(Boolean).join(", "),
      lat: geometry.coordinates[1],
      lon: geometry.coordinates[0],
      note: "",
    };
    const key = `${place.name}|${place.area}`;
    if (!places.has(key)) places.set(key, place);
  }
  return [...places.values()];
}

async function ask(url, options) {
  const response = await fetch(url, { signal: AbortSignal.timeout(TIMEOUT_MS), ...options });
  if (!response.ok) throw new Error(`${new URL(url).host}: ${response.status}`);
  return response.json();
}

/** Download the names of the neighborhoods and stops, which are next to this script. */
export const loadNames = () => ask(new URL("names.json", import.meta.url));

/** Look for an address in the city's service. The address goes in the body, not the URL. */
export async function askCity(text) {
  const body = new URLSearchParams({
    SingleLine: expand(text),
    outFields: "Addr_type,StAddr,Nbrhd",
    outSR: 4326,
    maxLocations: 50,
    f: "json",
  });
  const { candidates } = await ask(CITY_URL, { method: "POST", body });
  // This service reports its errors with status 200.
  if (!candidates) throw new Error("The address service returned an error.");
  return cityPlaces(text, candidates);
}

/** Look for a place in Photon, which only takes the text in the URL: ask the person first. */
export async function askPhoton(text) {
  const query = new URLSearchParams({ q: text, limit: 10, bbox: RIO_BOX });
  const { features } = await ask(`${PHOTON_URL}?${query}`);
  return photonPlaces(features);
}

const RIO_CLOCK = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/Sao_Paulo",
  hourCycle: "h23",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

/** Return the time and the date in Rio, like "23:30" and "2026-12-26". */
export function rioNow(date = new Date()) {
  const parts = RIO_CLOCK.formatToParts(date).map(({ type, value }) => [type, value]);
  const { year, month, day, hour, minute } = Object.fromEntries(parts);
  return { time: `${hour}:${minute}`, date: `${year}-${month}-${day}` };
}

/** Say which hours a search used. `day` comes from the API and `date` is like "27/12/2026". */
export function describeDay({ hours, holiday, optional, night_of: night }, date) {
  return [
    holiday
      ? `Usando os horários de ${hours}: ${date} é feriado (${holiday}).`
      : `Usando os horários de ${hours} (${date}).`,
    night && `Antes das 6h, contam também os ônibus da noite anterior, com horários de ${night}.`,
    optional && "É ponto facultativo: algumas linhas podem ter outro horário.",
    hours === "domingo" && "Ruas fechadas para lazer podem desviar algumas linhas.",
  ].filter(Boolean).join(" ");
}
