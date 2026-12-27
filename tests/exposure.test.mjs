// Checks on what the page says about the recorded exposure of the lines.
// The texts and the cases were approved by the maintainer.
// Run with: node --test tests/exposure.test.mjs

import assert from "node:assert/strict";
import { test } from "node:test";

import { bandText, explain, groupsOf, highlights, highlightsFirst } from "../published/exposure.js";

const LIMIT = 1000;
const line = (band, lowest = false) => ({ band, lowest });
const NOT_CALCULATED = "Exposição registrada não calculada para esta linha.";

for (const [name, lines, limit, expected] of [
  ["different", [line(1, true), line(3)], LIMIT,
    "Primeiro, as de menor exposição registrada, contando a caminhada. As faixas só comparam as linhas desta lista."],
  ["tied", [line(1), line(1)], LIMIT,
    "Todas têm exposição registrada parecida: a ordem é a do menor percurso."],
  ["a single line", [line(1)], LIMIT, "Não há outra linha para comparar a exposição registrada."],
  ["far away", [line(null), line(null)], null,
    "A exposição registrada não foi comparada, porque a caminhada é longa."],
  // Saying that all are alike would be false: one of them was not calculated.
  ["not all calculated", [line(1), line(null)], LIMIT, ""],
]) {
  test(`explains lines that are ${name}`, () => assert.equal(explain(lines, limit), expected));
}

test("each line says its band when they are different", () => {
  const lines = [line(1, true), line(2), line(3), line(null)];
  assert.deepEqual(lines.map((item) => bandText(item, lines)), [
    "Exposição registrada: a menor desta lista, ou parecida.",
    "Exposição registrada: até 2 vezes a menor desta lista.",
    "Exposição registrada: mais de 2 vezes a menor desta lista.",
    NOT_CALCULATED,
  ]);
});

test("tied lines, and lines far away, do not repeat a band", () => {
  const tied = [line(1), line(1)];
  assert.equal(bandText(tied[0], tied), "");
  const far = [line(null), line(null)];
  assert.equal(bandText(far[0], far), "");
});

test("a line that was not calculated says so even without a comparison", () => {
  const lines = [line(1), line(null)];
  assert.deepEqual(lines.map((item) => bandText(item, lines)), ["", NOT_CALCULATED]);
});

test("names the lines that stand out", () => {
  const named = (name, band, lowest, shortest) => ({ name, band, lowest, shortest });
  const texts = (...lines) => highlights(lines).map(({ text }) => text);
  assert.deepEqual(texts(named("415", 1, true, false), named("229", 2, false, true)), [
    "Menor exposição registrada: linha 415",
    "Menor percurso: linha 229",
  ]);
  assert.deepEqual(texts(named("229", 1, true, true), named("415", 2, false, false)), [
    "Menor exposição registrada e menor percurso: linha 229",
  ]);
  assert.deepEqual(texts(named("639", 1, false, true), named("685", 1, false, false)), [
    "Exposição registrada: parecida em todas",
    "Menor percurso: linha 639",
  ]);
  assert.deepEqual(texts(named("786", 1, false, true)), [
    "Só uma opção: não há com o que comparar a exposição",
    "Menor percurso: linha 786",
  ]);
  assert.deepEqual(texts(named("908", null, false, false)), [
    "Só uma opção: não há com o que comparar a exposição",
  ]);
  assert.deepEqual(texts(named("917", null, false, false), named("926", null, false, false)), [
    "Exposição registrada: sem comparação",
  ]);
  assert.deepEqual(texts(), []);
});

test("a comparison with long walks comes with a warning", () => {
  const warning = " Compare com cuidado: a caminhada é longa e medida em linha reta, sem contar morros e muros.";
  const different = [line(1, true), line(3)];
  assert.equal(explain(different, null), explain(different, LIMIT) + warning);
  assert.equal(
    explain([line(1), line(1)], null),
    "Todas têm exposição registrada parecida: a ordem é a da menor caminhada." + warning,
  );
  assert.equal(explain([line(null)], null), "Não há outra linha para comparar a exposição registrada.");
});

test("the lowest exposure comes first and the shortest trip second", () => {
  const named = (name, band, lowest, shortest) => ({ name, band, lowest, shortest });
  const order = (...lines) => highlightsFirst(lines).map(({ name }) => name).join(" ");
  const [a, b, c] = [named("415", 1, true, false), named("217", 1, false, false), named("229", 2, false, true)];
  assert.equal(order(a, b, c), "415 229 217");
  assert.equal(order(named("229", 1, true, true), b), "229 217");
  assert.equal(order(named("639", 1, false, true), b), "639 217"); // tied
  assert.equal(order(b, named("917", null, false, false)), "217 917"); // not compared
  assert.equal(
    explain([a, c, b], LIMIT),
    "Primeiro, a de menor exposição registrada; depois, a de menor percurso. As outras seguem por faixa de exposição, contando a caminhada. As faixas só comparam as linhas desta lista.",
  );
});

test("the list has the highlights first and then a group for each band", () => {
  const named = (name, band, lowest, shortest) => ({ name, band, lowest, shortest });
  const groups = (...lines) =>
    groupsOf(lines).map(({ title, lines }) => `${title}|${lines.map(({ name }) => name).join(" ")}`);
  const [none, a, b, c] = [
    named("917", null, false, false), named("415", 1, true, false),
    named("217", 1, false, false), named("229", 2, false, true),
  ];
  assert.deepEqual(groups(a, b, c, named("422", 3, false, false), none), [
    "|415 229",
    "Exposição registrada: a menor desta lista, ou parecida|217",
    "Exposição registrada: mais de 2 vezes a menor desta lista|422",
    "Exposição registrada não calculada|917",
  ]);
  // Tied, or without a comparison: no line has the lowest one.
  assert.deepEqual(groups(named("639", 1, false, true), b), [
    "Exposição registrada: parecida em todas|639 217",
  ]);
  assert.deepEqual(groups(named("639", 1, false, true), b, none), [
    "Exposição registrada: parecida nas que foram comparadas|639 217",
    "Exposição registrada não calculada|917",
  ]);
  assert.deepEqual(groups(none, named("926", null, false, false)), [
    "Exposição registrada: sem comparação|917 926",
  ]);
  assert.deepEqual(groups(), []);
});
