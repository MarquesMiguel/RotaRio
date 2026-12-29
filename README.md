<div align="center">

<img src="published/icon.svg" alt="" width="88">

# RotaRio

**Compares Rio de Janeiro's direct bus lines by recorded exposure to shootings.**

[Open the site](https://rotario.onrender.com) (in Portuguese) · [How it works](#how-the-comparison-works) · [Run it](#run-it-on-your-computer) · [Como colaborar](CONTRIBUTING.md)

<img src="docs/images/search-desktop.webp" alt="Search from Maracanã to Copacabana: five direct lines on the map, the list of lines by band of recorded exposure, and a diagram of line 435 with its stops" width="900">

</div>

You say where you are and where you are going in the city of Rio. RotaRio finds the bus lines that take you there without a transfer, at the day and time you choose. It shows where to get on and off and compares the trips by the shootings recorded along the way.

This is a test version, and it is not official: it has no link with the city government, the bus companies or Fogo Cruzado, the source of the records. The site may take up to a minute to answer the first search.

<div align="center">
<img src="docs/images/list-phone.webp" alt="On a phone: the map and the list of five direct lines" width="300">
&nbsp;&nbsp;
<img src="docs/images/line-phone.webp" alt="On a phone: line 435 as a diagram, with the stops on the way" width="300">
</div>

## What it does not say

- **It does not show a safe route**, and it does not give anyone's chance of being shot. Green only marks the lowest recorded exposure of that list.
- **The lowest of a list can still be high for the city.** Lines are compared only with the others in the same search.
- **A record is not the same as an occurrence.** Coverage is uneven, so more records can mean more reporting, not only more shootings.
- **It is not a ranking of places.** The site does not show the exposure of each part of the city, so as not to stigmatize favelas or any other neighborhood.

## How the comparison works

1. **Find the lines.** The search takes the direct lines that stop up to 1 km from both places and run at that time. If there are none, it offers places to get on up to 2.5 km away.
2. **Measure the city.** Rio is divided into hexagons about 200 m on each side. Each one gets a share of the shootings recorded since 2018. Recent records weigh more, and part of the weight goes to the hexagons around.
3. **Add up the trip.** Only the part between your two stops counts: the distance in each hexagon times its recorded exposure. The walk counts too, with weight 4, because walking is about 4 times slower than the bus.
4. **Compare in bands.** Lines up to 1.25 times the lowest of the list count as tied with it. The next band goes up to 2 times, and the last one is above that.

The rules, the measurements and the choices made by hand are in the [technical notes](docs/TECHNICAL.md#recorded-exposure-of-a-trip).

## Results

| Question | Answer |
|---|---|
| Does it tell the lines apart? | In 56% of the searches the lines are in more than one band. In the other 44%, the comparison does not separate them, and the page says so |
| Is the shortest trip also the one with the lowest recorded exposure? | When one line stands out, usually yes. In 10% of all the searches it is another line, typically with 30% less recorded exposure and 216 m more walking (medians) |
| Does the model find where shootings are recorded? | Tested on 2026: the 5% of hexagons with the highest weight had 56.8% of the records, against 52.1% with a simple count |

The first two come from 905 random searches that found two lines or more ([comparison check](notebooks/comparison_check.ipynb)). They use random stops, not the trips people make. The third is about places, not about the risk to a passenger ([data check](notebooks/data_check.ipynb)).

## Main limits

- **Direct lines only:** no transfers, waiting time or live position of the buses.
- **Not every line:** 443 of the 501 line codes on the map are in the search. The order of the stops comes from a file of June 2026, and most of the other lines are new, changed their path since then or are not in the current operating plan. The page names the ones that pass near both places.
- **Planned hours:** they do not prove that the bus ran.
- **Walks in a straight line:** hills, highways and walls make the real walk longer, or a stop impossible to reach.
- **Not tested yet:** Safari and screen readers.

Each part of the [technical notes](docs/TECHNICAL.md) has its full list of limits.

## Run it on your computer

You need [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/), which installs the right Python. No account or password is needed: the data the site uses is already here.

```bash
git clone https://github.com/MarquesMiguel/RotaRio.git
cd RotaRio
uv sync
uv run uvicorn rotario.api:app --host 127.0.0.1 --port 8001
```

Then open <http://127.0.0.1:8001>. The page needs the internet: it loads the map library, Leaflet, and the background map from other services.

It is a FastAPI app and a page in plain JavaScript with Leaflet, with no build step:

| Folder | What is in it |
|---|---|
| `src/rotario/` | Data download, search, exposure model and API |
| `published/` | The page and the public data it uses |
| `model/` | Recorded exposure by hexagon and neighborhood outlines, which are not on the site |
| `notebooks/` | Data checks and measurements |
| `tests/` | Tests in Python, JavaScript and the browser |
| `docs/` | Technical notes |

## Help

You do not need to code: checking a stop on the street or trying the site on your phone already helps. The guide is in Portuguese: [como colaborar com o RotaRio](CONTRIBUTING.md).

## Data

| Data | Source | Date | License |
|---|---|---|---|
| Recorded shootings | [Instituto Fogo Cruzado](https://fogocruzado.org.br/), through its [API](https://api.fogocruzado.org.br/docs) | 2026-12-25 | Free to use, citing the source ([terms](https://api.fogocruzado.org.br/sign-up)) |
| Bus paths and stops | SMTR, Rio's transport department: [paths](https://www.arcgis.com/home/item.html?id=1bf2032a693746a68b70c2a3b2544859) and [stops](https://www.arcgis.com/home/item.html?id=fd07613c9a1c45299389c0f7cff8e2a0) | 2026-12-14 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Order of the stops and service hours | SMTR: [GTFS](https://www.arcgis.com/home/item.html?id=b577e4c4c0924888823b630bbdb2c6fd) | 2026-06-10 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Newer service hours | SMTR: [operating plans](https://transportes.prefeitura.rio/linhas-de-onibus/) | 2026-12-18 and 2026-08-30 | None stated in the plans |
| City and neighborhood outlines | Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio): [city](https://www.arcgis.com/home/item.html?id=3cd6efde472441aaa6c1ad25075190e1) and [neighborhoods](https://www.arcgis.com/home/item.html?id=dc94b29fc3594a5bb4d297bee0c9a3f2) | Downloaded on 2026-12-25 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

The data was simplified, corrected or added up: see [what changed in each file](docs/TECHNICAL.md#data). The place of each shooting and anything about victims are not in this repository.

The background map, also in the pictures above, is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The bus lines in them are from SMTR (CC BY 4.0).

## Credits and license

RotaRio was rewritten from scratch by Miguel Marques in December 2026.

The idea was born in the original [Rota Rio](https://github.com/tchelonsius/RotaRio), made as a group in a hackathon by Miguel Marques, Nicolas Brayan, Lucas Mesquita and Marcelo Rieke Borges. Dividing the city into hexagons and giving more weight to recent records come from that project.

The code is under the [MIT license](LICENSE). The data keeps the licenses in the table above, and the font, [Outfit](https://github.com/Outfitio/Outfit-Fonts), has [its own](published/font/OFL.txt).
