# RotaRio
Rewrite of Rota Rio, originally a group project. Safer public transit routes in Rio de Janeiro.

## Data

`published/` holds small, public files that are ready to use. To download the sources again and rebuild them:

```bash
uv run python -m rotario.boundaries
uv run python -m rotario.lines
```

| Data | Source | License | Changes |
|---|---|---|---|
| Municipality boundary | [Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio)](https://www.arcgis.com/home/item.html?id=3cd6efde472441aaa6c1ad25075190e1) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outline simplified |
| Neighborhood boundaries | [Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio)](https://www.arcgis.com/home/item.html?id=dc94b29fc3594a5bb4d297bee0c9a3f2) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outlines simplified |
| Bus paths (`lines.geojson`) | [SMTR, bus itineraries](https://www.arcgis.com/home/item.html?id=1bf2032a693746a68b70c2a3b2544859) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outlines simplified; service type and status added |
| Bus stops (`stops.csv`) | [SMTR, bus stops](https://www.arcgis.com/home/item.html?id=fd07613c9a1c45299389c0f7cff8e2a0) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Only stops in `line_stops.csv`; the ones missing from this layer come from the GTFS |
| Stop order, service hours and change report (`line_stops.csv`, `line_hours.csv`, `divergence.csv`) | [SMTR, GTFS](https://www.arcgis.com/home/item.html?id=b577e4c4c0924888823b630bbdb2c6fd) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Weekdays only; compared with the bus paths |

SMTR is Rio's Municipal Department of Transport. The dates of each download and of the source data are in `published/sources.json`.

## Bus lines: what changed since June 2026

GTFS is the standard format for public transport data. Rio's file has the order of the stops, but dates from 2026-06-10. SMTR's layers have the current paths (edited on 2026-12-14), but not the order of the stops. The project uses both: the map shows the current paths, and the search only covers lines whose path is still the same.

| June codes | Count |
|---|---|
| Same path (17 have a new code) | 423 |
| Path changed (6 also have a new code) | 58 |
| Not in the current layer | 12 |
| Not compared: no weekday trips | 1 |
| **Total** | **494** |

The current layer has 501 codes, 19 of them with no match in June. A path counts as changed when more than 200 m of it lies over 50 m away from the other path, or when a direction was added or removed. SMTR swapped the two direction ids of a few lines, such as 696; the June data is adjusted to match.

Codes with letters are kinds of service, not separate lines. The files give the line number and the kind of service in Portuguese:

| Letters | Service | Meaning |
|---|---|---|
| SN | Noturno | Runs at night |
| SV, SVA, SVB | Variante | Part of the path is different |
| SP, SPA, SPB | Parcial | Covers only part of the path |
| SR | Rápido | Skips some stops |
| LECD | Em teste | Experimental line; its digits are not a line number |
| ESP | Direto | BRT between Galeão and Terminal Gentileza; no official meaning found |

SN, SV, SP and SR are defined in [Resolução SMTR 3529/2022](https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2022/06/RESOLUC%CC%A7A%CC%83O-SMTR-No-3529-DE-13-DE-JUNHO-DE-2022.pdf) and LECD in [3756/2024](https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2024/07/RESOLUCAO-SMTR-No-3.756-DE-11-DE-JULHO-DE-2024.pdf).

Known limits:

- "Same path" means the two sources agree, not that someone checked it on the street. The press reported changes to SN355 and 857 in July 2026 that do not appear in the current layer.
- A code missing from the current layer may still run: the layer only covers the latest operating plan.
- Some "new" lines may be old ones under another code, such as 498 and LECD152. Only matches found in SMTR's data or in a cited source are used.
- Stops created after June are not in the search. Three stops missing from the current layer were kept because the bus still passes by them (`in_current_layer` is `False`).
- Service hours are from June, for weekdays, and show when buses leave the first stop. Some lines serve fewer stops at certain times, such as BRT lines overnight: `pattern` links each window to its list of stops. They tell whether a line is running at a given time, not how long the wait is: 45 lines have planned intervals of over an hour at some point.
