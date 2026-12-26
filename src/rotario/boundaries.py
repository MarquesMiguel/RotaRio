"""Download Rio's official boundaries and publish light versions.

Run with: uv run python -m rotario.boundaries
"""

from urllib.request import urlopen

import geopandas as gpd

from rotario.published import METRIC_CRS, PUBLISHED, RAW, save_sources, source

SERVICE = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Cartografia/Limites_administrativos/MapServer"
QUERY = "query?where=1%3D1&outFields=*&outSR=4326&f=geojson"
CREDIT = "Prefeitura da Cidade do Rio de Janeiro (IPP/Data.Rio)"
CHANGES = "Contornos simplificados"
TOLERANCE_M = 5


def download(layer_id, filename):
    with urlopen(f"{SERVICE}/{layer_id}/{QUERY}", timeout=120) as response:
        content = response.read()
    path = RAW / filename
    path.write_bytes(content)
    return gpd.read_file(path).to_crs(METRIC_CRS)


def publish(layer, filename):
    layer.to_crs(4326).to_file(PUBLISHED / filename, COORDINATE_PRECISION=6)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    PUBLISHED.mkdir(exist_ok=True)

    municipality = download(0, "municipality.geojson")
    neighborhoods = download(4, "neighborhoods.geojson")

    municipality = municipality.rename(columns={"mun": "name"})[["name", "geometry"]]
    municipality.geometry = municipality.simplify(TOLERANCE_M)

    neighborhoods = neighborhoods.rename(columns={"nome": "name", "codbairro": "code"})
    neighborhoods = neighborhoods[["code", "name", "geometry"]].sort_values("code")
    # Simplifies shared borders together, so no gaps open between neighbors.
    neighborhoods.geometry = neighborhoods.simplify_coverage(TOLERANCE_M)

    publish(municipality, "municipality.geojson")
    publish(neighborhoods, "neighborhoods.geojson")

    save_sources(
        {
            "municipality.geojson": source(
                "Limite do Município do Rio de Janeiro",
                "3cd6efde472441aaa6c1ad25075190e1",
                CREDIT,
                CHANGES,
            ),
            "neighborhoods.geojson": source(
                "Limite de Bairros",
                "dc94b29fc3594a5bb4d297bee0c9a3f2",
                CREDIT,
                CHANGES,
            ),
        }
    )


if __name__ == "__main__":
    main()
