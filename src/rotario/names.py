"""Make the small file that lets the page find neighborhoods and bus stops by name.

After updating the neighborhoods (rotario.boundaries) or the stops (rotario.lines), run:
uv run python -m rotario.names
"""

import json
import math
import re
import unicodedata

import geopandas as gpd
import numpy as np
import pandas as pd

from rotario.published import METRIC_CRS, MODEL, PUBLISHED

FAR_APART_M = 1000  # same as the limit for a walk in the search


def shorten(name):
    """Leave out what is not the place: "BRS 1,2: Central" and "Central :: Linha 1"."""
    name = re.sub(
        r"^(BRS[^:]*|Ponto (Final|Regulador)\s*):+", "", name, flags=re.IGNORECASE
    )
    return name.split(" :: ")[0].strip()


def plain(name):
    """Write a name without accents and capitals."""
    letters = unicodedata.normalize("NFD", name.lower())
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def distances(points):
    """Measure every point of a group to every other, in meters."""
    xy = np.column_stack([points.x, points.y])
    return np.linalg.norm(xy[:, None] - xy, axis=2)


def round_up(meters):
    """Round up to 100 m, because the page says "até"."""
    return math.ceil(meters / 100) * 100


def degrees(point):
    [point] = gpd.GeoSeries([point], crs=METRIC_CRS).to_crs(4326)
    return [round(point.y, 5), round(point.x, 5)]


def build(neighborhoods, stops):
    """Give one point to each neighborhood, and to each stop name in a neighborhood.

    The point is the most central stop: the one with the shortest distances to the others.
    """
    areas = neighborhoods[["name", "geometry"]].to_crs(METRIC_CRS)
    order = areas["name"].map(plain).argsort()
    areas = areas.iloc[order].reset_index(drop=True)
    points = gpd.GeoDataFrame(
        {"stop": stops["name"].map(shorten)},
        geometry=gpd.points_from_xy(stops["lon"], stops["lat"], crs=4326),
    ).to_crs(METRIC_CRS)
    # The nearest one, because the outlines are simplified. On a border, any of the two.
    points = points.sjoin_nearest(areas).rename(columns={"index_right": "area"})
    points = points[~points.index.duplicated()]

    places = []
    for number, area in areas.iterrows():
        inside = points[points["area"] == number].geometry
        if inside.empty:
            point, farthest = area.geometry.representative_point(), None
        else:
            apart = distances(inside)
            center = apart.sum(axis=0).argmin()
            point, farthest = inside.iloc[center], round_up(apart[center].max())
        places.append([area["name"], *degrees(point), farthest])

    named = []
    for (_, number), group in points.groupby([points["stop"].map(plain), "area"]):
        apart = distances(group.geometry)
        center = group.iloc[apart.sum(axis=0).argmin()]
        place = [center["stop"], number, *degrees(center.geometry)]
        if apart.max() > FAR_APART_M:
            place.append(round_up(apart.max()))
        named.append(place)
    return {"neighborhoods": places, "stops": named}


def main():
    names = build(
        gpd.read_file(MODEL / "neighborhoods.geojson"),
        pd.read_csv(PUBLISHED / "stops.csv"),
    )
    text = json.dumps(names, ensure_ascii=False, separators=(",", ":"))
    (PUBLISHED / "names.json").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
