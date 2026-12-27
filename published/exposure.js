const BANDS = {
  1: "Exposição registrada: a menor desta lista, ou parecida.",
  2: "Exposição registrada: até 2 vezes a menor desta lista.",
  3: "Exposição registrada: mais de 2 vezes a menor desta lista.",
};

const LONG_WALK = " Compare com cuidado: a caminhada é longa e medida em linha reta, sem contar morros e muros.";

const isTie = (lines) =>
  lines.length > 1 && lines.every(({ band, lowest }) => band === 1 && !lowest);

/** Say what the order of the lines means. Without a walk limit, the walks are long. */
export function explain(lines, limit) {
  if (lines.length === 1) return "Não há outra linha para comparar a exposição registrada.";
  if (!lines.some(({ band }) => band)) {
    return limit ? "" : "A exposição registrada não foi comparada, porque a caminhada é longa.";
  }
  const [first, second] = lines;
  let text = "";
  if (first.lowest && second.shortest) {
    text = "Primeiro, a de menor exposição registrada; depois, a de menor percurso. As outras seguem por faixa de exposição, contando a caminhada. As faixas só comparam as linhas desta lista.";
  } else if (first.lowest) {
    text = "Primeiro, as de menor exposição registrada, contando a caminhada. As faixas só comparam as linhas desta lista.";
  } else if (isTie(lines)) {
    text = `Todas têm exposição registrada parecida: a ordem é a ${limit ? "do menor percurso" : "da menor caminhada"}.`;
  }
  return limit ? text : text + LONG_WALK;
}

/** Say the band of a line, only when the lines of the list are in different ones. */
export function bandText({ band }, lines) {
  if (!lines.some((line) => line.band)) return "";
  if (!band) return "Exposição registrada não calculada para esta linha.";
  return lines.some(({ lowest }) => lowest) ? BANDS[band] : "";
}

/** Name the lines that stand out, or say why none has the lowest recorded exposure. */
export function highlights(lines, nameOf = ({ name }) => `linha ${name}`) {
  if (!lines.length) return [];
  const lowest = lines.find((line) => line.lowest);
  const shortest = lines.find((line) => line.shortest);
  if (lowest && lowest === shortest) {
    return [{ text: `Menor exposição registrada e menor percurso: ${nameOf(lowest)}`, line: lowest }];
  }
  const compared = lines.filter(({ band }) => band);
  let first = { text: "Exposição registrada: sem comparação" };
  if (lowest) first = { text: `Menor exposição registrada: ${nameOf(lowest)}`, line: lowest };
  else if (lines.length === 1) first.text = "Só uma opção: não há com o que comparar a exposição";
  else if (isTie(lines)) first.text = "Exposição registrada: parecida em todas";
  else if (compared.length > 1) first.text = "Exposição registrada: parecida nas que foram comparadas";
  return [
    first,
    ...(shortest ? [{ text: `Menor percurso: ${nameOf(shortest)}`, line: shortest }] : []),
  ];
}

/** Put the shortest trip right after the line with the lowest exposure, if there is one. */
export function highlightsFirst(lines) {
  const place = ({ lowest, shortest }) => (lowest ? 0 : shortest ? 1 : 2);
  if (!lines.some(({ lowest }) => lowest)) return lines;
  return [...lines].sort((a, b) => place(a) - place(b));
}
