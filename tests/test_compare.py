"""Checks on the recorded exposure of a trip, with invented places and values.

Expected values are the approved cases, worked out by hand.
"""

import h3
import pandas as pd
import pytest
from pyproj import Transformer

from rotario.compare import compare
from rotario.published import METRIC_CRS

to_degrees = Transformer.from_crs(METRIC_CRS, 4326, always_xy=True).transform
to_meters = Transformer.from_crs(4326, METRIC_CRS, always_xy=True).transform

A = h3.latlng_to_cell(-22.9, -43.4, 9)
B = h3.grid_ring(A, 1)[0]
OTHERS = h3.grid_ring(A, 20)
# Average share: 1/4. So A is worth 3 times the average, B once, and the lowest is 0.
SHARES = pd.Series({A: 3 / 4, B: 1 / 4, OTHERS[0]: 0, OTHERS[1]: 0})


def center(cell):
    lat, lon = h3.cell_to_latlng(cell)
    return to_meters(lon, lat)


def line(name, *route, start=None, end=None):
    """A line of the search. The places are in meters from the center of A."""
    x, y = center(A)

    def degrees(place):
        lon, lat = to_degrees(x + place[0], y + place[1])
        return lat, lon

    board, alight = degrees(route[0]), degrees(route[-1])
    item = {
        "name": name,
        "route": [list(degrees(place)) for place in route],
        "board_at": dict(zip(("lat", "lon"), board)),
        "alight_at": dict(zip(("lat", "lon"), alight)),
    }
    return item, degrees(start or route[0]), degrees(end or route[-1])


@pytest.mark.parametrize(
    ("route", "walk", "total", "per_km"),
    [
        ([(-100, 0), (100, 0)], {}, 0.6, 3),  # 0.2 x 3
        ([(0, 0), (100, 0), (0, 0)], {}, 0.6, 3),  # (0.1 + 0.1) x 3
        # 0.2 x 3 + 4 x (0.1 + 0.1) x 3, all inside A
        (
            [(-100, 0), (100, 0)],
            {"start": (0, 0), "end": (0, 0)},
            3.0,
            3,
        ),
    ],
    ids=["case 1", "case 3: back to the hexagon", "case 4: walk"],
)
def test_trip_inside_one_hexagon(route, walk, total, per_km):
    [found] = compare(*as_search(line("100", *route, **walk)), SHARES)
    assert found["exposure"] == pytest.approx(total, rel=1e-3)
    assert found["per_km"] == pytest.approx(per_km)


def as_search(trip):
    item, origin, destination = trip
    return [item], origin, destination


def test_case_2_half_in_each_hexagon():
    # The border is halfway between the centers: the average value is (3 + 1) / 2 = 2.
    (ax, ay), (bx, by) = center(A), center(B)
    apart = (bx - ax, by - ay)
    km = (apart[0] ** 2 + apart[1] ** 2) ** 0.5 / 1000
    [found] = compare(*as_search(line("100", (0, 0), apart)), SHARES)
    assert found["exposure"] == pytest.approx(2 * km, rel=0.02)
    assert found["per_km"] == pytest.approx(2, rel=0.02)


def test_case_5_hexagon_without_value_takes_the_lowest():
    # Shares 1/6 and 3/6 of 1/3 on average: the lowest is worth 0.5. Then 0.2 x 0.5.
    shares = pd.Series({OTHERS[0]: 1 / 6, OTHERS[1]: 2 / 6, OTHERS[2]: 3 / 6})
    [found] = compare(*as_search(line("100", (-100, 0), (100, 0))), shares)
    assert found["exposure"] == pytest.approx(0.1, rel=1e-3)


def ranked(**totals):
    """Compare lines where every hexagon is average, so the total is the length in km."""
    shares = pd.Series({cell: 1 / len(OTHERS) for cell in OTHERS})
    lines = []
    for name, km in totals.items():
        # Out and back, so that every line starts and ends at the same place.
        item, start, end = line(name, (0, 0), (500 * km, 0), (0, 0))
        lines.append(item)
    result = compare(lines, start, end, shares)
    order = "".join(item["name"] for item in result)
    lowest = [item["name"] for item in result if item["lowest"]]
    return order, [item["band"] for item in result], lowest


@pytest.mark.parametrize(
    ("totals", "expected"),
    [
        (
            {"A": 1.00, "B": 1.24, "C": 1.26, "D": 1.99, "E": 2.01},
            ("ABCDE", [1, 1, 2, 2, 3], ["A"]),
        ),
        ({"A": 3.0, "B": 1.2, "C": 1.0}, ("BCA", [1, 1, 3], ["B"])),
        ({"A": 1.0, "B": 1.5}, ("AB", [1, 2], ["A"])),
        ({"A": 1.2, "B": 1.0}, ("AB", [1, 1], [])),
        ({"A": 1.0}, ("A", [1], [])),
    ],
    ids=["case 6", "case 7", "case 8", "case 9: tie", "case 10: one line"],
)
def test_order_bands_and_lowest(totals, expected):
    assert ranked(**totals) == expected


def test_case_11_no_lines():
    assert compare([], (-22.9, -43.4), (-22.9, -43.5), SHARES) == []
