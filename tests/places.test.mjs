// Checks on how the page reads the answers of the address services and Rio's clock.
// The answers are real ones for public places, recorded on 2026-12-26 and shortened.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  cityPlaces, describeDay, expand, namedPlaces, photonPlaces, rioNow,
} from "../published/places.js";

const candidate = (address, Addr_type, StAddr, Nbrhd, y, x) => ({
  address,
  location: { x, y },
  attributes: { Addr_type, StAddr, Nbrhd },
});
const CONDE = candidate(
  "Rua Conde de Bonfim", "StreetName", "Rua Conde de Bonfim", "Tijuca", -22.93183, -43.23955,
);
const SAO_JOSE = [
  candidate("Rua São José", "StreetName", "Rua São José", "Catumbi", -22.92139, -43.20027),
  candidate("Rua São Jose", "StreetName", "Rua São Jose", "Centro", -22.90499, -43.17503),
];

test("the same address given twice is one place, with its neighborhood", () => {
  const places = cityPlaces("Rua Conde de Bonfim, 100", [
    candidate("100 Rua Conde de Bonfim, 20520053", "PointAddress",
      "100 Rua Conde de Bonfim", "", -22.92471, -43.22472),
    candidate("100 Rua Conde de Bonfim", "StreetAddress",
      "100 Rua Conde de Bonfim", "Tijuca", -22.92471, -43.22454),
    CONDE,
  ]);
  assert.deepEqual(places, [{
    name: "Rua Conde de Bonfim, 100", area: "Tijuca", lat: -22.92471, lon: -43.22472, note: "",
  }]);
});

test("the city's service gets the street type in full", () => {
  // It finds nothing for "Av." and finds the building for "Avenida".
  assert.equal(expand("Av. Rio Branco, 156"), "Avenida Rio Branco, 156");
  assert.equal(expand("r conde de bonfim 100"), "Rua conde de bonfim 100");
  assert.equal(expand("Avenida Rio Branco, 156"), "Avenida Rio Branco, 156");
});

test("streets with the same name are all listed, with their neighborhoods", () => {
  const places = cityPlaces("Rua São José", SAO_JOSE);
  assert.deepEqual(places.map(({ area }) => area), ["Catumbi", "Centro"]);
  assert.ok(places.every(({ note }) => !note));
});

test("a street without the number asked for carries a note", () => {
  const [place] = cityPlaces("Rua Conde de Bonfim, 99999", [CONDE]);
  assert.equal(place.name, "Rua Conde de Bonfim");
  assert.match(place.note, /número/);
});

test("a number inside the street's own name is not the number asked for", () => {
  // Invented street: number 1 is not the 12 of "Rua 12".
  const street = candidate("Rua 12", "StreetName", "Rua 12", "Centro", -22.9, -43.2);
  assert.match(cityPlaces("Rua 12, 1", [street])[0].note, /número/);
  assert.equal(cityPlaces("Rua 12", [street])[0].note, "");
});

test("an estimated position carries a note, even when it is the only answer", () => {
  // Fiocruz is at Avenida Brasil, 4365, in Manguinhos (fiocruz.br). The service has that
  // building, but also estimates the same number in Realengo, about 20 km away.
  const [building, estimate] = cityPlaces("Avenida Brasil, 4365", [
    candidate("4365 Avenida Brasil, 21040360", "PointAddress",
      "4365 Avenida Brasil", "", -22.87588, -43.243),
    candidate("4365 Avenida Brasil", "StreetAddress",
      "4365 Avenida Brasil", "Manguinhos", -22.87506, -43.24354),
    candidate("4365 Avenida Brasil", "StreetAddress",
      "4365 Avenida Brasil", "Realengo", -22.86305, -43.44192),
  ]);
  assert.deepEqual([building.area, building.note], ["Manguinhos", ""]);
  assert.equal(estimate.area, "Realengo");
  assert.match(estimate.note, /estimad/);
});

test("places in other cities are left out", () => {
  const feature = (properties, lon, lat) => ({ properties, geometry: { coordinates: [lon, lat] } });
  const places = photonPlaces([
    feature({ name: "Copacabana", city: "Rio de Janeiro", osm_value: "suburb" },
      -43.1842997, -22.971974),
    feature({ name: "Copacabana", city: "Duque de Caxias", district: "Doutor Laureano" },
      -43.2978413, -22.7599812),
  ]);
  assert.deepEqual(places.map(({ lat, lon }) => [lat, lon]), [[-22.971974, -43.1842997]]);
});

test("the time and the date are Rio's, not the device's", () => {
  // Worked out by hand: Rio is 3 hours behind UTC.
  assert.deepEqual(rioNow(new Date("2026-12-27T02:30Z")), { time: "23:30", date: "2026-12-26" });
  assert.deepEqual(rioNow(new Date("2026-12-28T02:59Z")), { time: "23:59", date: "2026-12-27" });
  assert.deepEqual(rioNow(new Date("2026-12-28T03:00Z")), { time: "00:00", date: "2026-12-28" });
});

test("the page says which hours it uses", () => {
  // A holiday has the hours of a Sunday, approved by the maintainer.
  const plain = { hours: "dia útil", holiday: "", optional: false, night_of: "" };
  assert.equal(describeDay(plain, "28/12/2026"), "Usando os horários de dia útil (28/12/2026).");
  assert.match(
    describeDay({ ...plain, hours: "domingo", holiday: "Natal" }, "25/12/2026"),
    /^Usando os horários de domingo: 25\/12\/2026 é feriado \(Natal\)\./,
  );
  assert.match(describeDay({ ...plain, night_of: "domingo" }, "28/12/2026"), /noite anterior.*domingo/);
  assert.match(describeDay({ ...plain, optional: true }, "31/12/2026"), /ponto facultativo/);
});

// Places found by name. The cases were approved by the maintainer on 2026-12-27. The
// expected results come from the city's neighborhood limits and the SMTR bus stop layer.
const NAMES = JSON.parse(readFileSync(new URL("../published/names.json", import.meta.url)));
const found = (text) => namedPlaces(text, NAMES).places;
const inNeighborhood = (name) => `parada no bairro ${name}`;

test("accents and capitals do not matter, and the neighborhood comes first", () => {
  const places = found("Maracanã");
  assert.deepEqual(places.map(({ name, area }) => [name, area]), [
    ["Maracanã", "bairro"],
    ["Maracanã", inNeighborhood("Tijuca")],
    ["Maracanã - Acesso Leste", inNeighborhood("Maracanã")],
    ["Maracanã - Acesso Sul", inNeighborhood("Maracanã")],
  ]);
  assert.match(places[0].note, /^Ponto aproximado do bairro\./);
  assert.deepEqual(found("maracana"), places);
  assert.deepEqual(found("MARACANÃ"), places);
});

test("a street with the name of a neighborhood is not taken for it", () => {
  assert.deepEqual(found("Avenida Maracanã"), []);
});

test("a stop is found with its neighborhood", () => {
  const places = found("uerj");
  assert.deepEqual(places.map(({ name, area }) => [name, area]), [
    ["UERJ", inNeighborhood("Maracanã")],
  ]);
});

test("stops with the same name in different neighborhoods are separate places", () => {
  const areas = found("Santo Antônio").slice(0, 4).map(({ area }) => area);
  assert.deepEqual(
    areas.sort(),
    ["Benfica", "Jacarezinho", "Sepetiba", "Vasco da Gama"].map(inNeighborhood),
  );
});

test("neighborhoods with the same name come before any stop", () => {
  const places = found("Freguesia").slice(0, 2);
  assert.deepEqual(places.map(({ name, area }) => [name, area]), [
    ["Freguesia (Ilha)", "bairro"],
    ["Freguesia (Jacarepaguá)", "bairro"],
  ]);
});

test("a stop far from the well-known place of that name says where it is", () => {
  // The well-known Praça Quinze is in Centro. The only stop with this name is not.
  assert.deepEqual(
    found("Praça Quinze de Novembro").map(({ area }) => area),
    [inNeighborhood("Marechal Hermes")],
  );
});

test("an address with a number is not looked for in the names", () => {
  assert.deepEqual(found("Rua Conde de Bonfim, 100"), []);
});

test("part of a name is enough", () => {
  const [first] = found("maraca");
  assert.deepEqual([first.name, first.area], ["Maracanã", "bairro"]);
});

test("the whole name comes before longer ones", () => {
  const names = found("mare").map(({ name }) => name);
  assert.equal(names[0], "Maré");
  assert.ok(names.indexOf("Marechal Hermes") > 0);
});

test("a text in no name finds nothing", () => {
  assert.deepEqual(found("xyzabc"), []);
});
