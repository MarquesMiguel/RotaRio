"""Recorded exposure by hexagon: which records count and how much each one weighs.

The rules and weights were chosen and tested in notebooks/data_check.ipynb. A record is
not the same as an occurrence, and the result is not the chance of being shot.

With the shootings downloaded, update the files of the site with:
uv run python -m rotario.risk
"""

import json
from collections import defaultdict
from datetime import date
from itertools import count
from math import exp

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
from shapely.geometry import shape

from rotario.published import METRIC_CRS, PUBLISHED, RAW, save_sources

LEVEL = 9  # H3 hexagons, about 200 m on each side
START = "2018-01-01"  # before it, many records have no real time
MARGIN_M = 1000
SAME_POINT_M = 1
REPEAT_S = 3600

# Frozen before the test on 2026. If they change, only data from 2027 can test them.
HALF_LIFE_DAYS = 2 * 365.25
SPREAD = 0.3
RING_PULL = [exp(-(ring**2) / 2 / 2**2) for ring in range(7)]
EVEN = 0.02

FILE = RAW / "shootings-2026-12-25T232045.json"
# With exact values, the date of a record alone in its hexagon could be worked out.
LOWEST = 0.1
MAP_LIMITS = [1, 3]  # times the city's average


def load(path):
    """Read the number, time and point of each record in the file of shootings."""
    raw = pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))
    return pd.DataFrame(
        {
            "number": raw["documentNumber"],
            # Marked as UTC, but the API says they are in Brasília time: no shift.
            "time": pd.to_datetime(raw["date"], utc=True).dt.tz_localize(None),
            "lat": raw["latitude"].astype(float),
            "lon": raw["longitude"].astype(float),
        }
    )


def is_repeat(points, times):
    """Mark records at the same point as an earlier one, up to an hour after it.

    The records must be in order of time.
    """
    x, y = points.x.values, points.y.values
    seconds = times.values.astype("datetime64[s]").astype(int)
    repeat = np.zeros(len(points), bool)
    for lag in count(1):
        close_in_time = seconds[lag:] - seconds[:-lag] <= REPEAT_S
        if not close_in_time.any():
            return repeat
        distance = np.hypot(x[lag:] - x[:-lag], y[lag:] - y[:-lag])
        repeat[lag:] |= close_in_time & (distance <= SAME_POINT_M)


def select(records, boundary):
    """Keep the records that count, and mark their hexagon and if they are in the city.

    The ones up to 1 km outside only enter the exposure, never the totals or the map.
    """
    points = gpd.points_from_xy(records["lon"], records["lat"], crs=4326)
    records = gpd.GeoDataFrame(records, geometry=points).to_crs(METRIC_CRS)
    records = records[records.dwithin(boundary, MARGIN_M)]
    records = records.sort_values(["time", "number"])
    # Repeats go first, so a repeat of a 2017 record does not count in 2018.
    records = records[~is_repeat(records.geometry, records["time"])]
    records = records[records["time"] >= START]
    cells = [
        h3.latlng_to_cell(lat, lon, LEVEL)
        for lat, lon in zip(records["lat"], records["lon"])
    ]
    in_city = records.within(boundary)
    return pd.DataFrame(records.drop(columns="geometry")).assign(
        in_city=in_city, cell=cells
    )


def city_cells(records, boundary):
    """Hexagons centered in the city, plus the ones on the edge with records in it."""
    [city] = gpd.GeoSeries([boundary], crs=METRIC_CRS).to_crs(4326)
    centered = h3.h3shape_to_cells(h3.geo_to_h3shape(city), LEVEL)
    return sorted({*centered, *records.loc[records["in_city"], "cell"]})


def simple_count(records, cells):
    """Number of records of the city in each hexagon."""
    counts = records.loc[records["in_city"], "cell"].value_counts()
    return counts.reindex(cells, fill_value=0)


def exposure(records, cells, as_of):
    """Share of the city's recorded exposure in each hexagon, from records before a date.

    Only the share has a meaning. A later date lowers every weight alike, so it changes
    nothing by itself: the date only decides which records enter.
    """
    records = records[records["time"] < as_of]
    days = (as_of - records["time"]) / pd.Timedelta(days=1)
    weights = (0.5 ** (days / HALF_LIFE_DAYS)).groupby(records["cell"]).sum()

    # Hexagons around the city take part only if they have records. With all of them,
    # the coast would lose weight to the sea.
    grid = {*cells, *weights.index}
    total = defaultdict(float)
    for cell, weight in weights.items():
        pulls = {
            other: pull
            for ring, pull in enumerate(RING_PULL)
            for other in h3.grid_ring(cell, ring)
            if other in grid
        }
        total[cell] += (1 - SPREAD) * weight
        shared = SPREAD * weight / sum(pulls.values())
        for other, pull in pulls.items():
            total[other] += shared * pull

    city = pd.Series(total).reindex(cells, fill_value=0)
    return (1 - EVEN) * city / city.sum() + EVEN / len(cells)


def times_average(shares):
    """Return the exposure as times the city's average, rounded to be public."""
    return (shares / shares.mean()).round(1).clip(lower=LOWEST)


def map_bands(values, counts):
    """Return the band, 1 to 3, of each hexagon with a color on the map.

    The ones left out have no records and are below the city's average.
    """
    bands = 1 + sum((values >= limit).astype(int) for limit in MAP_LIMITS)
    return bands[(bands > 1) | (counts > 0)]


def main():
    boundary = gpd.read_file(PUBLISHED / "municipality.geojson").to_crs(METRIC_CRS)
    boundary = boundary.union_all()
    updated = pd.to_datetime(
        FILE.stem.removeprefix("shootings-"), format="%Y-%m-%dT%H%M%S"
    )
    records = select(load(FILE), boundary)
    cells = city_cells(records, boundary)
    values = times_average(exposure(records, cells, updated))
    values.rename_axis("cell").rename("exposure").to_csv(PUBLISHED / "exposure.csv")

    # One outline for each band: the map does not tell the hexagons apart.
    bands = map_bands(values, simple_count(records, cells))
    groups = bands.groupby(bands).groups
    outlines = [shape(h3.cells_to_h3shape(list(group))) for group in groups.values()]
    layer = gpd.GeoDataFrame({"band": list(groups)}, geometry=outlines, crs=4326)
    layer.to_file(PUBLISHED / "exposure.geojson", COORDINATE_PRECISION=5)

    entry = {
        "name": "API Fogo Cruzado",
        "url": "https://api.fogocruzado.org.br/",
        "credit": "Instituto Fogo Cruzado",
        "license": "uso livre, com citação da fonte",
        "license_url": "https://api.fogocruzado.org.br/sign-up",
        "retrieved": date.fromtimestamp(FILE.stat().st_mtime).isoformat(),
        "changes": "Registros desde 2018 somados por hexágono, com peso maior para os "
        "recentes e parte do peso para os vizinhos; valores arredondados",
        "data_date": updated.date().isoformat(),
    }
    save_sources({"exposure.csv": entry, "exposure.geojson": entry})


if __name__ == "__main__":
    main()
