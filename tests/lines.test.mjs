// Checks on how the map page names and finds lines, using the published file.
// Run with: node --test tests/lines.test.mjs

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { findLines, groupLines, lineName, tripPaths } from "../published/lines.js";

const file = new URL("../published/lines.geojson", import.meta.url);
const { features } = JSON.parse(readFileSync(file, "utf8"));
const lines = groupLines(features);
const search = (text) => findLines(lines, text).map((line) => line.name);

for (const [code, expected] of [
  // Resolução SMTR 3529/2022 (SN) and 3756/2024 (LECD).
  ["SN355", "355 · Noturno"],
  ["LECD152", "Em teste"],
  ["485", "485"],
  // Confirmed by the maintainer, who knows the line.
  ["90", "90 · BRT"],
  // SMTR's layer calls both "frescao", the local word for executive buses.
  ["2343", "2343 · Executivo"],
  ["ESP01", "Executivo · Direto"],
]) {
  test(`${code} is shown as "${expected}"`, () => {
    const path = features.find((feature) => feature.properties.code === code);
    assert.equal(lineName(path.properties), expected);
  });
}

test("codes with the same name in words are one line with all their paths", () => {
  // Decided by the maintainer: SPA483 and SPB483 differ only in letters we do not show.
  const { paths } = lines.find((line) => line.name === "483 · Parcial");
  const codes = paths.map((path) => path.properties.code);
  assert.deepEqual(codes.sort(), ["SPA483", "SPB483"]);
});

test("a number finds all its services", () => {
  // Read by hand in SMTR's layer.
  assert.deepEqual(search("355"), ["355", "355 · Noturno"]);
});

test("the exact number comes before longer ones", () => {
  assert.deepEqual(search("90").slice(0, 3), ["90 · BRT", "900", "905"]);
});

test("leading zeros are optional", () => {
  assert.ok(search("6").includes("006"));
});

test("an unknown number finds nothing", () => {
  assert.deepEqual(search("0000"), []);
});

test("a trip shows only the paths in its direction", () => {
  // Read by hand in SMTR's layer: 229 goes to Castelo one way and to Usina the other.
  const line = lines.find((line) => line.name === "229");
  const headsigns = tripPaths(line, "Castelo").map((path) => path.properties.destination);
  assert.deepEqual(headsigns, ["Castelo"]);
});
