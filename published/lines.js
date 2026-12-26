const TYPES = { regular: "", brt: "BRT", frescao: "Executivo" };

/** Return the name shown to people: number, type and kind of service, in words. */
export function lineName({ number, type, service }) {
  return [number, TYPES[type], service].filter(Boolean).join(" · ");
}

/** Join the paths that share a name, sorted by number. */
export function groupLines(features) {
  const groups = new Map();
  for (const path of features) {
    const name = lineName(path.properties);
    groups.set(name, [...(groups.get(name) ?? []), path]);
  }
  return [...groups]
    .map(([name, paths]) => ({ name, number: paths[0].properties.number, paths }))
    .sort((a, b) => a.name.localeCompare(b.name, "pt-BR", { numeric: true }));
}

/** Return the lines whose number starts with the text; "6" also finds "006". */
export function findLines(lines, text) {
  const start = text.trim();
  return lines.filter(
    ({ number }) =>
      number.startsWith(start) || number.replace(/^0+/, "").startsWith(start),
  );
}
