import { $, day, element } from "./dom.js";

function credit(label, source) {
  const text = element("span", `${label}: `);
  text.append(
    element("a", source.credit, { href: source.url }),
    ", ",
    element("a", source.license, { href: source.license_url }),
    `. ${dates(source)} ${source.changes}.`,
  );
  return text.outerHTML;
}

/** The map is small on a phone: the full credits open with a button. */
export const shortCredit = (label, { url, license, license_url, data_date }) =>
  `<a href="${url}">${label}</a> (<a href="${license_url}">${license}</a>), dados de ${day(data_date)}`;

const dates = ({ data_date: date, retrieved }) =>
  date
    ? `Dados de ${day(date)}, baixados em ${day(retrieved)}.`
    : `Dados baixados em ${day(retrieved)}; a fonte não informa a data deles.`;

export function showCredits(sources) {
  const plans = sources["line_hours.csv"].plans.map((plan) => day(plan.data_date)).join(" e ");
  const city = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Geocode/Geocode_composto_SIURB/GeocodeServer";
  const paragraphs = [
    credit("Tiroteios registrados", sources["exposure.csv"]),
    credit("Bairros", sources["neighborhoods.geojson"]),
    credit("Linhas", sources["lines.geojson"]),
    credit("Paradas", sources["stops.csv"]),
    credit("Ordem das paradas", sources["line_stops.csv"]),
    credit("Horários", sources["line_hours.csv"]),
    credit("Linhas que mudaram desde junho", sources["divergence.csv"]),
    credit("Limite da cidade", sources["municipality.geojson"]),
    `Planos operacionais de ${plans}.`,
    `Endereços: <a href="${city}">Instituto Pereira Passos, Prefeitura da Cidade do Rio de Janeiro</a>,
      <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, consultados na hora.
      Se você pedir, também <a href="https://photon.komoot.io/">Photon</a>, com dados do
      <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>.`,
  ];
  $("credits").innerHTML = paragraphs.map((text) => `<p>${text}</p>`).join("");
}
