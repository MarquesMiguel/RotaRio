# RotaRio: technical notes

How the page, the search and the comparison work, with the data, the measurements and the known limits of each part. For a short introduction, see the [README](../README.md).

1. [Map](#map), with [places and addresses](#places-and-addresses)
2. [Direct line search](#direct-line-search)
3. [Publishing](#publishing)
4. [Data](#data) and [recorded shootings](#recorded-shootings)
5. [Data check: which records count](#data-check-which-records-count)
6. [Recorded exposure by hexagon](#recorded-exposure-by-hexagon) and [of a trip](#recorded-exposure-of-a-trip)
7. [Bus lines: what changed since June 2026](#bus-lines-what-changed-since-june-2026), with [service hours](#service-hours)

## What was left out of the original

RotaRio is a rewrite of [Rota Rio](https://github.com/tchelonsius/RotaRio), a group project.

Two parts of the original were left out because its results did not use them:

| Part of the original | Why it is not here |
|---|---|
| Analysis of the crime data of ISP, the state's public security institute | It was in a separate notebook, and the risk index did not use it |
| Model for the GraphHopper route planner | The app wrote the file every time it started, but nothing read it. This project compares existing bus lines, so it does not need a route planner |

## Map

`published/index.html` is a page with two tabs. Its script is in the `.js` files next to it, and starts in `page.js`. "Trajeto" lists the direct lines between two places, and "Linhas" shows the bus lines on a map: regular, BRT and executive. To open it, start the API, which also serves the page:

```bash
uv run uvicorn rotario.api:app --host 127.0.0.1 --port 8001
```

Then go to <http://127.0.0.1:8001>. In "Trajeto", the day and time start as now, in Rio, and the day can be up to 30 days ahead: the page says which hours it uses. The origin is a neighborhood, a bus stop, an address, the current location (if the person allows it) or a point on the map; the destination is the same, without the current location. The first tap on the map marks the origin and the second one the destination; with both marked, the page asks which one to change. In "Linhas", type a line number or tap a street. The page needs an internet connection: it loads [Leaflet](https://leafletjs.com) from unpkg and the background map from [OpenStreetMap](https://www.openstreetmap.org/copyright), so both services see the visitor's IP address.

The page is only for the city of Rio, so the map opens on it, with an outline, and fades what is outside. A tap or a location outside gets a message at once. The limit is `municipality.geojson`, the same file the API uses (161 KB, or about 39 KB compressed). If it does not load, there is no outline, and the API still refuses places outside the city.

On a computer, the panels float over the map. On a phone, the map fills the screen and the form and the answer are in a drawer at the bottom. It follows the finger, a button opens and closes it, and it gets out of the way after the first tap on the map.

After a search, the form closes and "Alterar" opens it again, filled in. The map shows every line found, each only from where the person gets on to where they get off. The list has the lines that stand out first and then the others by band of [recorded exposure](#recorded-exposure-of-a-trip), under a title for each band. The line with the lowest one is green, comes first and is already chosen. The shortest trip comes second, in yellow. When the exposure of all the lines is alike, or there is nothing to compare, the title of the list says so, no line is green, and only the shortest trip stands out. Green does not mean that a trip is safe: it only marks the lowest recorded exposure of that list. The other colors only tell the lines apart. None is red or orange, which would look like a traffic light. They repeat when there are many lines, and lines on the same street cover each other.

Choosing a line brings its trip to the front, shows the rest of its path faintly and opens a diagram: the trip as a straight line with the stops on the way. The route leaves the map and straightens into the diagram in 1.5 seconds. Choosing another line stops the animation, and it does not run for people who ask their system for less motion. The diagram names the stops that fit, and a button lists all of them. On a phone it is vertical and takes the place of the list in the drawer.

A circle marks 1 km around the origin. When there are other places to get on in it, up to 5, "Embarcar em outro lugar" brings the map closer and shows each one with its name and walk. On a phone, letters link the places on the map to their names in the list. Choosing one, on the map or in the list, shows only the lines that stop near it, with the walk and the trip from there, compared only with each other. When no line is within 1 km, the map shows a circle of 2.5 km around the origin with up to 5 places to get on, to choose from, compared in the same way and with a warning that the walk is long.

A short notice, always on the page, says that the site is not official and that the recorded exposure does not indicate safety. "Ler o aviso" opens the full text. The menu has the same text, the sources and their dates, the privacy text, the text about the project and the credits. The map does not show the exposure of each part of the city: it was tried in bands of color behind the lines and removed, to keep the attention on the lines found.

The blue and yellow come from the original Rota Rio. The logo is new: a bus line with a stop at each end that draws the Sugarloaf. The letters are [Outfit](https://github.com/Outfitio/Outfit-Fonts), kept in `published/font/` with its license, so no other service sees the visitor.

The code that names and finds the lines, finds places by name and reads the answers of the address services, is tested with Node (22.7 or later):

```bash
node --test tests/*.test.mjs
```

Some tests open the page in a browser. Download it once, with `uv run playwright install --only-shell chromium` (about 300 MB). They also need the internet, to load Leaflet, the map library.

### Places and addresses

| Step | Where it looks | What leaves the browser |
|---|---|---|
| 1 | The names of the 167 neighborhoods and of the bus stops, in `names.json`, a file of the site | Nothing |
| 2, only if no name matches, the text is a street type with a number, or the person presses "Procurar como endereço" | [Address search of the city government](https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Geocode/Geocode_composto_SIURB/GeocodeServer) (Instituto Pereira Passos, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) | The typed address, in the body of the request |
| 3, only if the second finds nothing and the person presses a button | [Photon](https://photon.komoot.io/), with [OpenStreetMap](https://www.openstreetmap.org/copyright) data | The typed text, **in the URL**, because it takes no other form. The button says that the text goes to another service |

**Names.** The text has to be at the start of a word of the name, in any mix of accents and capitals, with at least 3 letters. The page shows up to 8 places, in this order: neighborhoods with exactly that name, stops with exactly that name, other neighborhoods, other stops. It always asks the person to confirm and shows the neighborhood of each stop, because a stop can have the name of a place far away: the only one called "Praça Quinze de Novembro" is in Marechal Hermes, not in Centro. If the file does not load, every text goes on to step 2.

**One point for each name.** A neighborhood is the point of its most central stop: the one with the shortest distances to the others. The page says that the point is approximate and how far the neighborhood's stops are from it, which goes from 200 m to 11.2 km (Jacarepaguá). Gericinó, Grumari, Ingleses and Paquetá have no stops in the data, so they get a point inside their limits, and the page says so. Stops with the same name in the same neighborhood are one place too; 68 of them join stops more than 1 km apart, and the page says that as well.

**Addresses.** The browser calls both services directly, so a typed address never reaches this project's API; only the coordinates do, in the body of the request. Nothing is stored.

The page uses the answer of the city's service by itself only when there is one match with nothing to confirm. It asks the person to choose when there are several, when the street exists but the number was not found (the point is then the middle of the street), and when the position is only estimated from the numbering of the street.

Known limits:

- `lines.geojson` has 3.9 MB, or about 0.6 MB compressed. The published site sends it compressed. The search does not wait for it. The page was tried on one real phone, but not on a slow network.
- `names.json` has 227 KB, or about 76 KB compressed. The page downloads it when it opens.
- "Praça XV" and "Novo Rio" are not found by name: no neighborhood or stop is called that. The bus station is found as "Rodoviária do Rio". Many stops have the name of a street or a building, so other known places can be missing too.
- The city's service finds streets and numbers, not places such as "Maracanã" or names with abbreviations. The page only writes the street type in full ("Av." becomes "Avenida"). No usage limits or availability guarantee were found for it.
- A street typed without a number becomes a point near its middle, which can be more than 1 km from the place the person has in mind. The page shows the point on the map but does not warn about it.
- Estimated positions can be far off: for Avenida Brasil, 4365, in Manguinhos, the service also gives a point in Realengo, about 20 km away.
- Photon's public server is meant for [occasional use](https://github.com/komoot/photon), with no guarantee of availability.
- On a phone, the browser only gives the location to a page served over HTTPS, so a local copy opened from a phone cannot use it.
- The list of holidays in `src/rotario/days.py` ends in 2027. Rio had not published its 2027 calendar when it was made, so the dates are those of the holidays that have Sunday service in the June GTFS, moved to 2027. Days declared later, such as an optional holiday, have to be added by hand.
- Four pairs of codes have the same name in words, such as SPA483 and SPB483 ("483 · Parcial"). The map shows each pair as one line with all its paths, so 501 codes become 497 names.

## Direct line search

An API (FastAPI), used by the "Trajeto" tab, that takes two points, a date and a time and returns the bus lines that go directly from one to the other. To run it:

```bash
uv run uvicorn rotario.api:app --host 127.0.0.1 --port 8001
```

In another terminal, ask for the lines from Praça Saens Peña, in Tijuca, to Largo da Carioca, in Centro:

```bash
curl http://127.0.0.1:8001/search --json '{"origin": {"lat": -22.92452, "lon": -43.23257}, "destination": {"lat": -22.90741, "lon": -43.17834}, "date": "2026-12-29", "time": "10:00"}'
```

How it chooses:

| Topic | Rule |
|---|---|
| Lines | 443: those whose path is the same since June, or changed but still has all their June stops, without the four that left SMTR's operating plan (see [below](#bus-lines-what-changed-since-june-2026)) |
| Walk | Every line up to 1 km away in a straight line, at each end, so that they can be compared. `long_walk` is `true` when either walk is over 400 m |
| Other places to get on | `boarding_places` has up to 5 places within 1 km of the origin, for the person to choose when the suggested stop is out of reach. Each has the best remaining stop and the other remaining ones up to 400 m from it, so a stop is in one place only. It lists every line that stops there, each at its best stop. Main stops are more than 400 m apart. It is empty when there is only one place |
| No line within 1 km | `walk_limit_m` is `null`, and `lines` has up to 5 places to get on instead, up to 2.5 km from the origin (`boarding_radius_m`), of lines that stop up to 2.5 km from the destination. They are more than 400 m apart, and each has the line with the shortest walk. Recorded exposure is compared between these places when there are two or more. The ones with a walk across water are left out of it. `also` names the other lines between the same two stops |
| Walks across water | A place whose straight walk goes more than 20 m outside Rio and the neighboring cities comes after the others, with `crosses_water` set to `true` |
| Nothing within 2.5 km either | The one line with the shortest walk, however long it is, with `boarding_radius_m` set to `null` |
| Day | Weekday, Saturday or Sunday. Holidays have the hours of a Sunday, as in the GTFS. Optional holidays ("ponto facultativo") have the hours of a weekday, and `day` in the response says so: SMTR has a separate table for them, but whether it is used on those days was not confirmed |
| After midnight | The buses of the night before count too: on a Sunday at 0:30, the search uses the end of Saturday's service and the start of Sunday's |
| Time | The time must be within the hours when buses leave the first stop. The response has these hours, and says when the time is in their first or last hour. When a line serves fewer stops at certain times, the hours are those of the two stops chosen |
| Isolated departures (899, 899 · Variante, 766 · Parcial) | Shown from one hour before |
| Where to get on and off | The pair of stops with the smallest 4 × meters on foot + meters by bus. In the June data, buses average 20 km/h, about 4 times walking speed |
| Stops | Each line has the name, walk and coordinates (`board_at`, `alight_at`) of the two stops. `middle_stops` has the name of each stop between them, in order, and its distance by bus from the first one (`bus_m`) |
| Route | `route` is the part of the line's current path between the two stops. When the bus passes a stop more than once, the pass that best fits the distance by bus counts |
| Order | By `band` of [recorded exposure](#recorded-exposure-of-a-trip), from 1 (lowest) to 3, and then by the same sum, smallest first. `lowest` marks the line with the lowest recorded exposure, and `shortest` the one with the smallest sum. The values themselves are not in the response. The page then moves the shortest trip to the second place. With no line within 1 km, the shortest walk comes first inside each band, `shortest` marks the smallest sum among the places shown, and `band` is `null` for places across water or when there are fewer than two to compare |
| Lines outside the search | Listed in `unchecked_lines` when their current path passes up to 1 km from both points. Their stops, direction and hours were not checked |

On a weekday at 10:00 this returns 16 lines, starting with 415, 217 and 422, in band 1. Line 229 comes next: it is the shortest trip, but is in band 2. Only these four have stops up to 400 m away at both ends. The list is empty when no line helps, such as when walking straight there is shorter than walking to and from the stops.

The location goes in the body of the request, not in the address, and is not stored or logged.

Known limits:

- A straight line ignores hills, highways, walls and lagoons, so the real walk is longer, and the stop may be out of reach. Only walks across the sea or a channel are noticed. The first list of lines within 1 km does not check them: only the other places to get on do. Going around a cove counts as crossing it.
- In 4 of 10 searches with no line within 1 km, the long walk is only at the destination, and in 2 of 10 it is at both ends (same notebook). The places to choose from are only the ones to get on.
- With more than 5 places within 1 km, the farthest options are not shown. In 95% of 905 random searches with two lines or more, the 5 places had every line ([comparison check](../notebooks/comparison_check.ipynb), section 7). The first list always has them all.
- The hours are those of the first stop. Late in the day a line may be left out while its last bus is still on the way, and early in the day it may be shown before the first bus arrives. The end of the hours is not the last departure: line 229 has hours until 21:00, but its last bus leaves at 20:00.
- Circular lines end at their last stop: a trip that continues into the next lap is not found.
- Points outside the city are refused, even close to a stop in Rio. The official outline ends at the shore, so a pier such as Marina da Glória can count as outside.
- With nothing within 2.5 km, the walk can be many kilometers: 10.5 km from Terminal Alvorada to Ilha do Governador.
- It does not cover transfers or waiting time.
- Detours for closed streets are not known. The December plan lists 25 lines of the search with a detour for leisure areas, and others for street markets and events such as New Year's Eve, without saying on which days. The page only warns about the leisure areas, on Sundays and holidays.
- These numbers were measured by hand on 2026-12-26 and 27, and the code is not in this repository. On a computer, the API uses about 190 MB of memory, or about 290 MB at most with 40 searches at the same time. One search takes under 0.2 seconds. When the same computer is limited to 10% of a processor, the share of the free server, 14 searches took 0.95 seconds (median), and the slowest took 3 seconds, with about 0.4 to 1.2 seconds for the recorded exposure in the two examples measured. On the server, one search took 0.8 seconds before the exposure was added. Its memory use was not recorded.

## Publishing

The site runs on the free plan of [Render](https://render.com/docs/free), described in `render.yaml`:

| Service | What it does |
|---|---|
| `rotario` | Static site with the files in `published/`. It is always up, and passes `/search` and `/health` on to the API, so the browser only sees one address |
| `rotario-api` | The API. It sleeps after 15 minutes without use. Render says that it takes about a minute to wake up; it took 22 seconds in the one test made. The page wakes it on opening. When a search takes over 3 seconds, the page says that it may be unavailable, points to the "Linhas" tab and keeps trying for up to 60 seconds |

**To publish for the first time:** in the Render dashboard, choose New > Blueprint, connect this repository and pick the branch. No key or password is needed. If Render gives the API another address because the name is taken, change it in `render.yaml`.

**To update:** merge into `main`. If the site was created from another branch, first change the branch to `main` in the Render dashboard. Render publishes each commit of the chosen branch once its checks pass on GitHub.

**What is recorded:** the API keeps no access log, so it does not record addresses, coordinates or IP addresses. Start and error messages stay on Render for [7 days](https://render.com/docs/logging). Render itself handles the visitors' IP addresses, under [its own policy](https://render.com/privacy).

Known limits:

- This is a test version: the page asks search engines not to list it.
- There is no limit on use per person: that would need the visitors' IP addresses. The API only refuses new connections when 40 are open, and the page then tries again for up to 60 seconds. The free plan includes [5 GB of traffic a month](https://render.com/docs/outbound-bandwidth). Without a payment card in the account, going over it stops the site until the next month, at no cost.
- The API has 512 MB of memory and 10% of a processor, so many searches at the same time wait in line.

## Data

`published/` holds small, public files that are ready to use, all of them on the site. `model/` holds public files that are not on the site: `exposure.csv`, which only the API reads, and `neighborhoods.geojson`, used to make `names.json`. To download the sources again and rebuild them:

```bash
uv run python -m rotario.boundaries
uv run python -m rotario.lines
uv run python -m rotario.names  # after either of the two above
uv run python -m rotario.risk  # needs the shootings, see below
```

| Data | Source | License | Changes |
|---|---|---|---|
| Municipality boundary | [Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio)](https://www.arcgis.com/home/item.html?id=3cd6efde472441aaa6c1ad25075190e1) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outline simplified |
| Neighborhood boundaries (`neighborhoods.geojson`), and their names and one point each (`names.json`) | [Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio)](https://www.arcgis.com/home/item.html?id=dc94b29fc3594a5bb4d297bee0c9a3f2) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outlines simplified |
| Bus paths (`lines.geojson`) | [SMTR, bus itineraries](https://www.arcgis.com/home/item.html?id=1bf2032a693746a68b70c2a3b2544859) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outlines simplified; service type and status added |
| Bus stops (`stops.csv`), and their names and one point each (`names.json`) | [SMTR, bus stops](https://www.arcgis.com/home/item.html?id=fd07613c9a1c45299389c0f7cff8e2a0) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Only stops in `line_stops.csv`; the ones missing from this layer come from the GTFS. In `names.json`, without the BRS numbers, "Ponto Final" and what follows "::" |
| Stop order and distances, service hours and change report (`line_stops.csv`, `line_hours.csv`, `divergence.csv`) | [SMTR, GTFS](https://www.arcgis.com/home/item.html?id=b577e4c4c0924888823b630bbdb2c6fd) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Compared with the bus paths; hours corrected with the plans below |
| Departures by time of day (used in `line_hours.csv`) | [SMTR, operating plans](https://transportes.prefeitura.rio/linhas-de-onibus/) | None stated in the plans | Only the corrected hours are published, not the plans |
| Recorded exposure (`exposure.csv`) | [Instituto Fogo Cruzado](https://fogocruzado.org.br/), through its [API](https://api.fogocruzado.org.br/docs) | Free to use, citing the source ([terms](https://api.fogocruzado.org.br/sign-up)) | Added up by hexagon and rounded, with no counts, dates or places of the records |

SMTR is Rio's Municipal Department of Transport. The dates of each download and of the source data are in `published/sources.json`. The neighborhoods have only the date of the download: the source does not give one for the data. Its page was last changed on 2023-12-06, but the data already has Ingleses, a neighborhood created in September 2026.

## Recorded shootings

Source: [Instituto Fogo Cruzado](https://fogocruzado.org.br/), through its [API](https://api.fogocruzado.org.br/docs). Access is free and requires an account. The [terms](https://api.fogocruzado.org.br/sign-up), read again on 2026-12-27, only ask users to cite the source, and the site of the API says that its content is free to use. They name no license and say nothing about maps made from the data. The institute's main site refused automated access, so it was not checked for other terms. The records are not in this repository: they have the place of each shooting, so they stay in `data/`, which git ignores.

To download them, put your login in a `.env` file at the root of the project, which git also ignores:

```
FOGOCRUZADO_EMAIL=''
FOGOCRUZADO_PASSWORD=''
```

```bash
uv run --env-file .env python -m rotario.shootings
```

It takes about four minutes and saves every record in the state of Rio de Janeiro since July 2016. Each file is named after the API's last update: repeating the download gives the same file, and newer data goes to a new one. If a record is missing or the data changes midway, it stops and saves nothing. Of the victims, only the number in each situation (dead or wounded) is saved.

The download of 2026-12-25 has 47,461 records, the same total the API reports, and 29,228 of them are in the city of Rio. Compared with figures published by Fogo Cruzado:

| Records | API | Published |
|---|---|---|
| Greater Rio, 2025 | 2,321 (whole state) | [2,315](https://wikifavelas.com.br/index.php/Instituto_Fogo_Cruzado_-_Relat%C3%B3rio_Anual_de_2025) |
| Greater Rio, first half of 2026 | 978 (whole state) | [976](https://www.cnnbrasil.com.br/nacional/brasil/participacao-policial-em-tiroteios-bate-recorde-no-1-semestre-de-2026/) |
| City of Rio, 2025 | 1,569 | [1,567](https://fogocruzado.org.br/relatorios/rio-de-janeiro-tem-menor-numero-de-tiroteios-e-maior-letalidade-policial-em-10-anos-de-monitoramento/) |
| City of Rio, 1 January to 14 July 2025 | 876 | [898](https://almapreta.com.br/sessao/cotidiano/rio-teve-apenas-8-dias-sem-tiroteios-em-2025-37-ocorreram-em-acoes-policiais/) |

Known limits:

- A record is not the same as an occurrence. Coverage is uneven, so more records can mean more reporting, not only more shootings.
- The reason is "Não identificado" in 59% of the city's records, from 71% in 2018 to 28% in 2026.
- Times are marked as UTC, but the documentation says they are in Brasília time. The totals above read them as Brasília time; reading them as UTC changes the 2025 total by only 4 records, so this does not settle the question.
- The 1,567 comes from a search excerpt of Fogo Cruzado's report. The page itself refused automated access, so the number was not checked there.
- Fogo Cruzado may correct or remove records, which could explain the small differences above. This was not confirmed.

## Data check: which records count

[`notebooks/data_check.ipynb`](../notebooks/data_check.ipynb) checks the shootings data and explains which records count, how large the hexagons are and how much each record should weigh. It shows only totals, with no points or names of places.

| Topic | Decision | Why |
|---|---|---|
| Hexagon | H3 level 9, about 200 m on each side | The 5% of hexagons with the most records in three years had 61.4% of the next year's records, against 46.5% with 531 m sides. With 76 m the gain is small (63.6%) |
| Period | From 2018 | 14% of the 2016 records and 19% of the 2017 ones are at exactly 00:00, a sign that the time was not filled in |
| Repeats | Same point (up to 1 m) and up to 1 hour after the previous record: counted once | 245 records, 0.8% of the city's |
| Kinds of record | All, with the same weight | The reason is unknown in 59% of the records, and this share changes a lot from year to year |
| City limits | Records up to 1 km outside enter the calculation only | Without them, the edges of the city would seem to have less exposure |

This leaves 23,835 records in the city and 476 around it.

The notebook also tests a candidate model, now in [`src/rotario/risk.py`](#recorded-exposure-by-hexagon): the weight of a record halves every 2 years, and 30% of it spreads to the hexagons around. The model and the criteria were fixed before the test on 2026, and the weights did not use that year. The data checks did include it. The candidate met all the criteria:

| Test on 2026 | Simple count | Candidate |
|---|---|---|
| Records in the 5% of hexagons with the highest weight (higher is better) | 52.1% | 56.8% |
| Records in a different band of hexagons than predicted (lower is better) | 20.2% | 4.3% |

The first row shows whether the model finds the right places. The second only shows whether its totals by band are realistic: an even spread over the city would also get a low number there.

A pattern by time of day for each area adds a small gain. This shows that the model predicts where shootings are recorded, not the risk to a passenger.

Known limits:

- 37% of the records are at points used 10 times or more, probably a reference for a whole community or street. A 200 m hexagon can look more exact than the data is. Without these points, the 61.4% falls to 47.3% and the 46.5% to 36.5%.
- 63% of the hexagons with records have 3 or fewer, so a simple count is not reliable there.
- Some repeats remain: wider limits would also merge different shootings.
- The size and the weights were chosen with data from 2022 to 2025. 2026 has now been used once as a test, so a changed model can only be tested again with later data.
- The candidate was no better than the simple count at predicting the distribution of 2025 (10.3% against 10.2%), and 2026 was harder to predict than the years before.

With the shootings downloaded, run it again with:

```bash
uv run --group eda jupyter nbconvert --to notebook --execute --inplace notebooks/data_check.ipynb
```

The notebook opens the file of 2026-12-25, which its text describes. With a newer download, change `FILE` in the first cell and review the text. It also saves a map in `data/`, for local use only.

## Recorded exposure by hexagon

`src/rotario/risk.py` applies the decisions above. It gives two results for each hexagon of the city:

| Result | What it is |
|---|---|
| `simple_count` | Number of records in the city since 2018, with repeats counted once |
| `exposure` | Share of the city's recorded exposure, from the model tested in the notebook. The shares add up to 1 |

- Only the share has a meaning. It is not the chance of being shot.
- The reference date is the date of the data. It only decides which records enter: a later date lowers every weight alike, so the shares stay the same.
- The city has 11,141 hexagons: the ones centered in it, plus the ones on its edge with records in the city.
- The pattern by time of day is not included, because its gain was small.

Only the exposure is public, in a file in `model/` made by `uv run python -m rotario.risk`:

| File | Content | Used by |
|---|---|---|
| `exposure.csv` | Each hexagon and its exposure, as times the city's average | The API, to compare the lines of a search |

The command reads the file of 2026-12-25. With a newer download, change `FILE` in `src/rotario/risk.py` first.

**Rounding:** the values have one decimal place, and 0.1 is the lowest. The formula is public, so an exact value would give away the day of a record alone in its hexagon, as in 1,064 of them. With this rounding, the day worked out is typically 91 days off. Whether a hexagon has records can still be worked out.

The cost was measured in 905 random searches with two lines or more, on a weekday at 10:00 ([comparison check](../notebooks/comparison_check.ipynb), section 6):

| Rounding | Searches with a line in another band | Another line marked as the lowest | Typical error in the day |
|---|---|---|---|
| Two significant digits | 1.3% | 0.6% | 20 days |
| **One decimal place** | **2.8%** | **1.2%** | **91 days** |
| One significant digit | 11.9% | 3.9% | 196 days |

**Where the file is:** in this repository, so that anyone can run the project, but not on the site. With it, someone could list places by recorded exposure, which this project avoids, because more records can mean more reporting and such a list would stigmatize them. Keeping it off the site makes this less likely, not impossible: the file is still public here and in the history of the repository.

**Check against the notebook:** without the 1 km around the city, the code uses the same records and gives the same results on 2026 as the table above.

**The 1 km around the city** was not part of the test on 2026. A hexagon outside the city takes part only if it has records. It shares weight with its neighbors like any other and is then removed. The effect on the city's hexagons, with the data of 2026-12-25 ([comparison check](../notebooks/comparison_check.ipynb), section 8):

| Effect | Hexagons |
|---|---|
| Change of up to 1% | 97% |
| Rise of over 10% | 133 |
| More than doubled | 25, of which 6 end above the city's average |
| Fall of over 5% | 1 |

This corrects the edge of the city, but does not improve the prediction: from 2022 to 2025, the results with and without it are almost the same.

The tests with invented records run anywhere. `tests/test_risk_notebook.py` needs the file of 2026-12-25, so it is skipped on GitHub and must be run on a computer that has it.

Known limits, besides the ones of the data check:

- Some bus lines cross hexagons on the edge of the city that are not in the list: 159 of the 501 codes, in 0.9% of the length of the paths. They have no value of their own: [a trip](#recorded-exposure-of-a-trip) uses the lowest value in the city there.
- The points around the city come from the same source, but whether its coverage is the same there was not checked.

## Recorded exposure of a trip

`src/rotario/compare.py` adds up the recorded exposure of each line found by the search and puts the lines in bands. The API does this for the list of lines and, separately, for each other place to get on. It uses the rounded values of `exposure.csv`, and saves nothing.

| Topic | Rule |
|---|---|
| Bus | Only the part between the two stops: km in each hexagon × its exposure, where 1 is the city's average. Passing the same place again counts again |
| Walk | Also counts, in a straight line at each end, with weight 4, as in the search |
| Per km | Of the bus part only. It does not change the order, and neither the API nor the site shows it |
| Hexagons without a value | The lowest value in the city |
| Bands | Compared with the lowest total of the same list: up to 1.25 times, up to 2 times, and above |
| Order | By band. Lines in the same band count as tied and stay in the order of the search |
| Lowest recorded exposure | The first line in this order. When all the lines are in one band, or there is only one line, none is marked |
| Line without a route | Not calculated: it goes last, without a band. None was in this case in 3,000 random searches |

The numbers below come from [`notebooks/comparison_check.ipynb`](../notebooks/comparison_check.ipynb), which uses the same code as the site. It draws 3,000 trips between stops 3 to 25 km apart, on a weekday at 10:00, and compares the 905 searches that found two lines or more.

**Does it tell the lines apart?** In a little over half of the searches:

| Result | Searches |
|---|---|
| Lines in more than one band | 56% |
| The same, for trips of 3 to 8 km | 72% |
| The same, for trips of 15 to 25 km | 37% |
| The line with the lowest recorded exposure is not the shortest trip | 10% |

In that last group, the line marked typically has 30% less recorded exposure and 216 m more walking than the shortest trip (medians).

**Why 1.25:** the records were drawn again at random 30 times. The order of two lines changed in 20% of the cases when they were up to 5% apart, and in 2 to 3% when they were 20 to 30% apart. Counting all the pairs over 25% apart, it changed in 0.6%. The changes fall gradually, so 1.25 is a reasonable limit, not an exact one.

**Choices made by hand:** the walk has weight 4 because walking is about 4 times slower than the bus, which assumes that exposure grows with time. The second limit, 2, is a round number. The data does not prove either. With other choices, the searches would change this much:

| Choice | A line in another band | Another line takes the place of the one marked |
|---|---|---|
| Walk with weight 2, not 4 | 23% | 3% |
| Walk with weight 8 | 31% | 4% |
| First limit at 1.15, not 1.25 | 30% | 5% |
| First limit at 1.5 | 35% | 4% |
| Second limit at 1.75 or 3, not 2 | 14% or 16% | 0% |

The first limit also decides how often a line is marked: in 69% of the searches with 1.15, and in 38% with 1.5.

**Time of day** stays out: with the notebook's pattern for five parts of the day, none of the 25,245 pairs of lines changed sides clearly (by more than 25% both ways).

Known limits:

- With no line within 1 km, the comparison is less reliable: the walks are long and measured in a straight line, without hills or walls. One place stands out in about half of 919 random searches of this kind, and the total walk to and from it is about 2 km (median).
- The bands compare the lines of one list. One place to get on is not compared with another. The lowest of a list can still be high for the city, and the same band in two lists does not mean the same exposure.
- Lines just above and just below a limit are in different bands even when they are almost equal. In 3% of the cases where the two highlighted lines differ, the difference is 10% or less.
- Random stops are not the trips people make, so the percentages above may be different in real use.
- Drawing the records again does not measure uneven coverage: places with fewer reports still seem to have less exposure.
- The walk is a straight line, which is not the real way on foot.

## Bus lines: what changed since June 2026

GTFS is the standard format for public transport data. Rio's file has the order of the stops, but dates from 2026-06-10. SMTR's layers have the current paths (edited on 2026-12-14), but not the order of the stops. The project uses both: the map shows the current paths, and the search covers the lines whose June stops still fit them.

| June codes | Count |
|---|---|
| Same path (17 have a new code) | 423 |
| Path changed (6 also have a new code) | 58 |
| Not in the current layer | 12 |
| Not compared: no weekday trips | 1 |
| **Total** | **494** |

The 423 and the 24 changed lines described below are candidates for the search. Four of these 447 are left out for now, because they are not in [the operating plan](#service-hours).

The current layer has 501 codes, 19 of them with no match in June. A path counts as changed when more than 200 m of it lies over 50 m away from the other path, or when a direction was added or removed. SMTR swapped the two direction ids of a few lines, such as 696; the June data is adjusted to match.

Of the 58 lines with a changed path, 24 can be in the search, such as 302, 639 and 665. In every direction, all their June stops are up to 50 m from the current path, which passes them in the same order. Their distances are measured on the current path. The other 34, the 19 new lines and the one not compared are only on the map.

**The stops of the 34 and the 19 could not be worked out from their paths.** A method was tried on lines with known stops, with the limits set before it was written ([stop order check](../notebooks/stop_order_check.ipynb)). On the 152 lines used to tune it, it failed 5 of the 8 measures: 5.9% of the simulated searches sent the person to a stop where the line does not call (the limit was 1%), and only 22% of the lines it answered came out fully usable (the limit was 90%). Lines on the same street often use different stops, and the path does not show which. The final test, on 219 other lines, was not run, so they can still test another method.

Codes with letters are kinds of service, not separate lines. The files give the line number and the kind of service in Portuguese:

| Letters | Service | Meaning |
|---|---|---|
| SN | Noturno | Runs at night |
| SV, SVA, SVB | Variante | Part of the path is different |
| SP, SPA, SPB | Parcial | Covers only part of the path |
| SR | Rápido | Skips some stops |
| LECD | Em teste | Experimental line; its digits are not a line number |
| ESP | Direto | Between Galeão and Terminal Gentileza, run by the BRT company; SMTR lists it as executive. No official meaning found |

SN, SV, SP and SR are defined in [Resolução SMTR 3529/2022](https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2022/06/RESOLUC%CC%A7A%CC%83O-SMTR-No-3529-DE-13-DE-JUNHO-DE-2022.pdf) and LECD in [3756/2024](https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2024/07/RESOLUCAO-SMTR-No-3.756-DE-11-DE-JULHO-DE-2024.pdf).

### Service hours

The June GTFS has the hours to the minute, but some changed. SMTR's operating plans, in PDF, are newer and say how many buses leave in each time band: every hour from 21:00 to 6:00, and every 3 hours from 6:00 to 21:00. The project uses the plan of 2026-12-18 and, for the lines of the new Sistema Rio, the one of 2026-08-30:

| Band in the plan | Hours used |
|---|---|
| No departures | The line does not run in it |
| Departures, and June also had hours in it | The minutes from June |
| Departures, but June had no hours in it | The whole band |

Gaps of up to 60 minutes are joined. On weekdays, this changed the hours of 159 of the 383 lines of the search that are in the plans by an hour or more ([current stops](../notebooks/current_stops.ipynb), section 1). For example, 302 now runs until 1:00 instead of 21:49, and 634 no longer runs overnight.

The hours are kept apart for weekdays (`U`), Saturdays (`S`) and Sundays (`D`):

| | Weekday | Saturday | Sunday |
|---|---|---|---|
| Lines of the search with service | 443 | 380 | 349 |

- The plan of 2026-12-18 has four tables for each group of companies, without titles. Their order was confirmed in two ways: the plan of 2026-08-30 has the same tables with titles (weekday, Saturday, Sunday, optional holiday), and in all four groups the departures of each of the first three are closest to those of that day in the June GTFS. Four other tables, for 472, 474, SV474, 483 and SV483, have no title and are not used.
- As in the GTFS, a day of service can end after midnight, and its hours go on past 24:00: 25:00 is 1:00 of the next day. The bands of the plan before 6:00 can be the start or the end of the day. June decides, except that after a gap in the night the day has started; where June had no hours, they are the start when there are buses in every band from there to the morning, and the end otherwise.
- 2335 and 2338 take other streets, with other stops, on Sundays. LECD126 only runs on weekends and is not in the search.
- 60 lines of the search are never in these plans and keep the June hours: BRT, executive lines, 67 and 68.
- 635, 663, SP485 and SP635 were in the plan of 2026-12-05 but not in this one, so they are out of the search. They all serve Fundão, so they may only be suspended for the university holidays. No source was found for this.
- To use a newer plan, change `PLANS` in `src/rotario/plans.py` and rebuild the data. If the format of the plan changes, the rebuild stops with an error.

Known limits:

- "Same path" means the two sources agree, not that someone checked it on the street. The press reported changes to SN355 and 857 in July 2026 that do not appear in the current layer.
- A code missing from the current layer may still run: the layer only covers the latest operating plan.
- Some "new" lines may be old ones under another code, such as 498 and LECD152. Only matches found in SMTR's data or in a cited source are used. Two of them, 826 (now LECD157) and 856 (now LECD156), rest on SMTR's data alone: no other source was found to confirm them.
- Stops created after June are not in the search. This includes the ones on the new parts of the 24 changed lines: 807 and 809 now go farther than their last June stop, 809 by about 4 km. Three stops missing from the current layer were kept because the bus still passes by them (`in_current_layer` is `False`).
- Distances in `line_stops.csv` (`meters`) are counted from the first stop. They are the planned ones from June or, for the 24 changed lines, measured on the current path. In the stop lists of the unchanged lines, this measure was typically 36 m off the planned distance, and at most 572 m when each list is measured on its own drawing ([current stops](../notebooks/current_stops.ipynb), section 2). Line 809 passes the stop Aterrado do Leme twice, 2.6 km apart, and only the second time counts.
- Service hours show when buses leave the first stop. Some lines serve fewer stops at certain times, such as BRT lines overnight: `pattern` links each window to its list of stops. Where June had no hours, they can be up to 1 hour off, or up to 3 hours between 6:00 and 21:00. They are the planned hours, not proof that the buses ran. They tell whether a line is running at a given time, not how long the wait is: on weekdays, 45 lines have planned intervals of over an hour at some point.
