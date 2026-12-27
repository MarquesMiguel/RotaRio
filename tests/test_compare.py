"""Checks on the recorded exposure of a trip, with invented places and values.

Expected values are the approved cases, worked out by hand.
"""

import h3
import pandas as pd
import pytest
from pyproj import Transformer

from rotario.compare import compare, rank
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


EMPTY = None  # a line whose route is empty


def answer(**totals):
    """An answer of the search where the total of each line is its length in km."""
    lines = []
    for name, km in totals.items():
        item, start, end = line(name, (0, 0), (500 * (km or 1), 0), (0, 0))
        lines.append(item | {"route": item["route"] if km else []})
    return {"walk_limit_m": 1000, "lines": lines, "boarding_places": []}, start, end


AVERAGE = pd.Series({cell: 1.0 for cell in OTHERS})


@pytest.mark.parametrize(
    ("totals", "order", "bands", "lowest", "shortest"),
    [
        ({"X": 3.0, "Y": 1.0}, "YX", [1, 3], "Y", "X"),
        ({"X": 1.0, "Y": 3.0}, "XY", [1, 3], "X", "X"),
        ({"X": 1.2, "Y": 1.0}, "XY", [1, 1], "", "X"),
        ({"X": 1.0}, "X", [1], "", "X"),
        ({"A": 1.0, "V": EMPTY, "B": 3.0}, "ABV", [1, 3, None], "A", "A"),
        ({"A": 1.0, "V": EMPTY}, "AV", [1, None], "", "A"),
        ({"V": EMPTY, "W": EMPTY}, "VW", [None, None], "", "V"),
    ],
    ids=[f"case {number}" for number in range(1, 8)],
)
def test_lines_of_a_search(totals, order, bands, lowest, shortest):
    lines = rank(*answer(**totals), AVERAGE)["lines"]
    assert "".join(item["name"] for item in lines) == order
    assert [item["band"] for item in lines] == bands
    assert "".join(item["name"] for item in lines if item["lowest"]) == lowest
    assert "".join(item["name"] for item in lines if item["shortest"]) == shortest


def test_case_8_each_boarding_place_compares_its_own_lines():
    found, *ends = answer(A=1.0, B=3.0)
    a, b = found["lines"]
    found["boarding_places"] = [
        {"stop": "One", "lines": [dict(b), dict(a)]},
        {"stop": "Two", "lines": [dict(b)]},
    ]
    one, two = rank(found, *ends, AVERAGE)["boarding_places"]
    assert [(item["name"], item["band"], item["lowest"]) for item in one["lines"]] == [
        ("A", 1, True),
        ("B", 3, False),
    ]
    assert [(item["band"], item["lowest"]) for item in two["lines"]] == [(1, False)]


def far(*options):
    """An answer with no line within 1 km: (name, km by bus, crosses water) of each one."""
    lines = []
    for name, km, water in options:
        item, start, end = line(name, (0, 0), (500 * km, 0), (0, 0))
        walk = {"board": {"walk_m": 0}, "alight": {"walk_m": 0}}
        lines.append(item | walk | {"bus_m": 1000 * km, "crosses_water": water})
    found = {"walk_limit_m": None, "lines": lines, "boarding_places": []}
    return rank(found, start, end, AVERAGE)["lines"]


def marks(lines):
    return [(x["name"], x["band"], x["lowest"], x["shortest"]) for x in lines]


def test_case_9_options_far_away_are_compared_even_with_the_same_name():
    # The same line at two places: 3.0 / 1.0 = 3, band 3.
    lines = far(("X", 3.0, False), ("X", 1.0, False))
    assert marks(lines) == [("X", 1, True, True), ("X", 3, False, False)]
    assert [item["bus_m"] for item in lines] == [1000, 3000]


def test_case_11_far_away_a_walk_across_water_is_not_compared():
    # W would be the lowest, but nobody can walk there in a straight line.
    lines = far(("X", 3.0, False), ("W", 0.5, True), ("Y", 1.0, False))
    assert marks(lines) == [
        ("Y", 1, True, True),
        ("X", 3, False, False),
        ("W", None, False, False),
    ]


@pytest.mark.parametrize(
    "options", [[("X", 1.0, False)], [("X", 1.0, False), ("W", 3.0, True)]]
)
def test_case_12_far_away_one_option_is_not_compared(options):
    for item in far(*options):
        assert (item["band"], item["lowest"], item["shortest"]) == (None, False, False)
