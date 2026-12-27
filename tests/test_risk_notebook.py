"""Compares src/ with notebooks/data_check.ipynb on the real records.

The records never go to git, so this only runs where the file of 2026-12-25 exists.
The expected numbers are the ones written in the notebook, which has its own code.
Records around the city are left out of the 2026 test, as they were there.
"""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest

from rotario.published import METRIC_CRS, PUBLISHED, RAW
from rotario.risk import city_cells, exposure, load, select, simple_count

FILE = RAW / "shootings-2026-12-25T232045.json"
pytestmark = pytest.mark.skipif(not FILE.exists(), reason="needs the local records")

TEST_START = pd.Timestamp("2026-01-01")


@pytest.fixture(scope="module")
def everything():
    return load(FILE)


@pytest.fixture(scope="module")
def boundary():
    city = gpd.read_file(PUBLISHED / "municipality.geojson")
    return city.to_crs(METRIC_CRS).union_all()


@pytest.fixture(scope="module")
def kept(everything, boundary):
    return select(everything, boundary)


def test_number_of_records(everything, kept):
    assert len(everything) == 47_461  # also the total of the API
    assert kept["in_city"].sum() == 23_835
    assert (~kept["in_city"]).sum() == 476


def share_in_top_5_percent(values, actual):
    """Hexagons with the same value are taken together: their order means nothing."""
    table = pd.DataFrame({"value": values.round(9), "actual": actual})
    groups = table.groupby("value")["actual"].agg(["size", "sum"])[::-1].cumsum()
    top = 0.05 * len(table)
    found = np.interp(top, [0, *groups["size"]], [0, *groups["sum"]])
    return 100 * found / actual.sum()


def percent_off(shares, actual):
    """Share of the records in a different band of hexagons than predicted."""
    order = np.argsort(-shares.values, kind="stable")
    limits = [int(part * len(order)) for part in (0.01, 0.05, 0.1, 0.25)]
    real = actual / actual.sum()
    bands = np.split(order, limits)
    return 50 * sum(abs((shares - real).iloc[band].sum()) for band in bands)


def quality(shares, actual):
    """Average log of how much more likely than an even spread each place was."""
    return np.average(np.log(shares * len(shares)), weights=actual)


def test_results_on_2026(kept, boundary):
    city = kept[kept["in_city"]]
    cells = city_cells(kept, boundary)
    before = simple_count(city[city["time"] < TEST_START], cells)
    actual = simple_count(city[city["time"] >= TEST_START], cells)
    # The notebook also gives the simple count 2% shared equally.
    count = 0.98 * before / before.sum() + 0.02 / len(cells)
    model = exposure(city, cells, TEST_START)

    results = [
        (share_in_top_5_percent(s, actual), percent_off(s, actual), quality(s, actual))
        for s in (count, model)
    ]
    expected = [(52.10, 20.19, 1.20), (56.78, 4.26, 1.59)]
    for result, numbers in zip(results, expected, strict=True):
        assert result == pytest.approx(numbers, abs=0.01)
