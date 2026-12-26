# RotaRio
Rewrite of Rota Rio, originally a group project. Safer public transit routes in Rio de Janeiro.

## Data

`published/` holds small, public files that are ready to use. To download the boundaries again and rebuild them:

```bash
uv run python -m rotario.boundaries
```

| Data | Source | License | Changes |
|---|---|---|---|
| Municipality boundary | [Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio)](https://www.arcgis.com/home/item.html?id=3cd6efde472441aaa6c1ad25075190e1) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outline simplified |
| Neighborhood boundaries | [Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio)](https://www.arcgis.com/home/item.html?id=dc94b29fc3594a5bb4d297bee0c9a3f2) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Outlines simplified |

Download dates are in `published/sources.json`.
