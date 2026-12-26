const CITY_URL =
  "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Geocode/Geocode_composto_SIURB/GeocodeServer/findAddressCandidates";
const PHOTON_URL = "https://photon.komoot.io/api/";
const RIO_BOX = "-43.80,-23.09,-43.09,-22.74";
const TIMEOUT_MS = 15_000;
const SAME_PLACE_M = 150;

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
  weekday: "short",
  hour: "2-digit",
  minute: "2-digit",
});

/** Return the time in Rio, like "23:30", and the name of the day if it is a weekend. */
export function rioNow(date = new Date()) {
  const parts = RIO_CLOCK.formatToParts(date).map(({ type, value }) => [type, value]);
  const { hour, minute, weekday } = Object.fromEntries(parts);
  return {
    time: `${hour}:${minute}`,
    weekend: { Sat: "sábado", Sun: "domingo" }[weekday] ?? "",
  };
}
