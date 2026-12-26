// Checks on how the page reads the answers of the address services and Rio's clock.
// The answers are real ones for public places, recorded on 2026-12-26 and shortened.

import assert from "node:assert/strict";
import { test } from "node:test";

import { cityPlaces, expand, photonPlaces, rioNow } from "../published/places.js";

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

test("the time and the weekend are Rio's, not the device's", () => {
  // Worked out by hand: Rio is 3 hours behind UTC, and 2026-12-25 was a Friday.
  assert.deepEqual(rioNow(new Date("2026-12-27T02:30Z")), { time: "23:30", weekend: "sábado" });
  assert.deepEqual(rioNow(new Date("2026-12-28T02:59Z")), { time: "23:59", weekend: "domingo" });
  assert.deepEqual(rioNow(new Date("2026-12-28T03:00Z")), { time: "00:00", weekend: "" });
});
