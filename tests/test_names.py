"""Checks the points and distances in the names file, on an invented city drawn by hand."""

import geopandas as gpd
import pandas as pd
import pytest
from pyproj import Transformer
from shapely import box

from rotario.names import build
from rotario.published import METRIC_CRS

to_degrees = Transformer.from_crs(METRIC_CRS, 4326, always_xy=True).transform
EAST, NORTH = 680_000, 7_460_000  # a point in Rio, in meters


def stop(name, east):
    lon, lat = to_degrees(EAST + east, NORTH + 1000)
    return {"name": name, "lat": lat, "lon": lon}


def test_points_and_distances_worked_out_by_hand():
    # Two neighborhoods side by side, 5 km wide each. Only the first has stops, on a line.
    squares = [box(EAST, NORTH, EAST + 5000, NORTH + 2000)]
    squares.append(box(EAST + 5000, NORTH, EAST + 10_000, NORTH + 2000))
    areas = gpd.GeoDataFrame({"name": ["Um", "Dois"]}, geometry=squares, crs=METRIC_CRS)
    stops = [
        stop("BRS 1,2: Praça", 1000),
        stop("Ponto Final:: Meio", 2000),
        stop("Ponto Final: Praca :: Linha 1", 4450),
    ]

    names = build(areas.to_crs(4326), pd.DataFrame(stops))

    # "Meio" is the most central stop, and the farthest one is 2,450 m from it.
    [dois, um] = names["neighborhoods"]
    assert um == ["Um", *near(stops[1]), 2500]
    # Without stops, there is no distance to give.
    assert dois[0] == "Dois"
    assert dois[3] is None
    # The two stops of the same name are one place, and are 3,450 m apart.
    [meio, praca] = names["stops"]
    assert meio == ["Meio", 1, *near(stops[1])]
    assert praca == ["Praça", 1, *near(stops[0]), 3500]


def near(place):
    return [pytest.approx(place[side], abs=1e-5) for side in ("lat", "lon")]
