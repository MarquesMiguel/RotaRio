"""Independent tests of the line comparison, written from the spec without the code.

Expected values are the approved cases or sums done by hand, in an invented city.
"""

from math import hypot

import h3
import pandas as pd
import pytest
from pyproj import Transformer

from rotario.compare import compare
from rotario.published import METRIC_CRS

TO_DEGREES = Transformer.from_crs(METRIC_CRS, 4326, always_xy=True)
TO_METRES = Transformer.from_crs(4326, METRIC_CRS, always_xy=True)


def centre(cell):
    lat, lon = h3.cell_to_latlng(cell)
    return TO_METRES.transform(lon, lat)


# Three hexagons in a row. Their borders are halfway between the centres, about 172 m
# from each one.
HOME = h3.latlng_to_cell(-22.9, -43.4, 9)
NEXT = h3.grid_ring(HOME, 1)[0]
(X, Y), (NEXT_X, NEXT_Y) = centre(HOME), centre(NEXT)
GAP = hypot(NEXT_X - X, NEXT_Y - Y)
EAST, NORTH = (NEXT_X - X) / GAP, (NEXT_Y - Y) / GAP


def at(along, across=0):
    """Point in degrees, in metres from the centre of HOME on the way to NEXT."""
    x = X + along * EAST - across * NORTH
    y = Y + along * NORTH + across * EAST
    lon, lat = TO_DEGREES.transform(x, y)
    return lat, lon


BEYOND = h3.latlng_to_cell(*at(2 * GAP), 9)
FAR = h3.grid_ring(HOME, 20)[:3]

# Six hexagons, so the average share is 1/6. Values: 3 + 1 + 4 x 0.5 = 6, average 1.
VALUES = {HOME: 3, NEXT: 1, BEYOND: 0.5} | dict.fromkeys(FAR, 0.5)
SHARES = pd.Series(VALUES) / 6
# With equal shares every value is 1, so the total of a line without a walk is its km.
EQUAL = pd.Series(1 / 6, index=list(VALUES))


def line(name, *route):
    (board_lat, board_lon), (alight_lat, alight_lon) = route[0], route[-1]
    return {
        "name": name,
        "route": [list(point) for point in route],
        "board_at": {"lat": board_lat, "lon": board_lon},
        "alight_at": {"lat": alight_lat, "lon": alight_lon},
    }


def without_walk(*route):
    [found] = compare([line("100", *route)], route[0], route[-1], SHARES)
    return found


def loops(**kilometres):
    """Compare lines that go out and come back to the same point, without a walk."""
    lines = [line(name, at(0), at(500 * km), at(0)) for name, km in kilometres.items()]
    return compare(lines, at(0), at(0), EQUAL)


def summary(result):
    return [(item["name"], item["band"], item["lowest"]) for item in result]


def inside(value):
    return pytest.approx(value, rel=0.002)


def across_a_border(value):
    return pytest.approx(value, rel=0.02)


# Exposure of one line


def test_case_1_value_times_km():
    found = without_walk(at(-100), at(100))
    assert found["exposure"] == inside(0.6)  # 0.2 km x 3
    assert found["per_km"] == inside(3)


def test_case_2_each_half_uses_its_own_hexagon():
    # With 350 m: 0.175 x 3 + 0.175 x 1 = 0.7, so 2 per km. The real distance is GAP.
    found = without_walk(at(0), at(GAP))
    assert found["exposure"] == across_a_border(2 * GAP / 1000)
    assert found["per_km"] == across_a_border(2)


def test_case_3_passing_again_counts_again():
    found = without_walk(at(0), at(100), at(0))
    assert found["exposure"] == inside(0.6)  # (0.1 + 0.1) km x 3


def test_case_4_walk_counts_4_times_in_the_total_only():
    # Bus: 0.2 x 3 = 0.6. Walk: 4 x (0.1 + 0.1) x 3 = 2.4. The walks go sideways, so
    # that everything stays up to 141 m from the centre of HOME.
    ride = line("100", at(-100), at(100))
    [found] = compare([ride], at(-100, 100), at(100, 100), SHARES)
    assert found["exposure"] == inside(3.0)
    assert found["per_km"] == inside(3)


def test_case_5_hexagon_without_a_share_takes_the_lowest_value():
    found = without_walk(at(4000), at(4200))
    assert found["exposure"] == inside(0.1)  # 0.2 km x 0.5


# Bands, order and the line with the lowest exposure


def test_case_6_bands_are_relative_to_the_lowest_total():
    result = loops(A=1.00, B=1.24, C=1.26, D=1.99, E=2.01)
    totals = [item["exposure"] for item in result]
    assert totals == [inside(km) for km in (1.00, 1.24, 1.26, 1.99, 2.01)]
    assert [item["band"] for item in result] == [1, 1, 2, 2, 3]


@pytest.mark.parametrize(
    ("kilometres", "expected"),
    [
        # Limits of band 1: 1.25 x 1.0 = 1.25. B comes before C, as in the search.
        (
            {"A": 3.0, "B": 1.2, "C": 1.0},
            [("B", 1, True), ("C", 1, False), ("A", 3, False)],
        ),
        ({"A": 1.0, "B": 1.5}, [("A", 1, True), ("B", 2, False)]),
        ({"A": 1.2, "B": 1.0}, [("A", 1, False), ("B", 1, False)]),
        ({"A": 1.0}, [("A", 1, False)]),
    ],
    ids=["case 7", "case 8", "case 9", "case 10"],
)
def test_cases_7_to_10_order_and_lowest(kilometres, expected):
    assert summary(loops(**kilometres)) == expected


def test_case_11_no_lines():
    assert compare([], at(0), at(100), SHARES) == []


# Extra cases: combinations of rules, worked out by hand


def test_walk_through_a_higher_hexagon_changes_the_lowest_line():
    # The origin is in HOME (3), 100 m before the border with NEXT (1). The destination
    # is in NEXT, 300 m after the border.
    # A: walk of 100 m to the border, then 300 m of bus in NEXT.
    #    4 x 0.1 x 3 + 0.3 x 1 = 1.5, and 0.3 / 0.3 = 1 per km.
    # B: bus from the origin, with 200 m back and 200 m forth again in NEXT.
    #    0.1 x 3 + (0.3 + 0.2 + 0.2) x 1 = 1.0, over 0.8 km: 1.25 per km.
    # The search puts A first: 4 x 100 + 300 = 700, against 800. Without the walk (0.3),
    # or with the walk at the value of the bus stretch (0.7), A would be the lowest.
    border = GAP / 2
    origin, destination = at(border - 100), at(border + 300)
    a = line("A", at(border), destination)
    b = line("B", origin, destination, at(border + 100), destination)
    result = compare([a, b], origin, destination, SHARES)
    assert summary(result) == [("B", 1, True), ("A", 2, False)]
    assert [item["exposure"] for item in result] == [
        across_a_border(1.0),
        across_a_border(1.5),
    ]
    assert [item["per_km"] for item in result] == [
        across_a_border(1.25),
        across_a_border(1),
    ]


def test_long_stretch_between_two_points_uses_every_hexagon_on_the_way():
    # Only two points: 100 m in HOME (3), all of NEXT (1), and half of BEYOND (0.5).
    # With 350 m between centres: 0.1 x 3 + 0.35 x 1 + 0.175 x 0.5 = 0.7375.
    found = without_walk(at(GAP / 2 - 100), at(2 * GAP))
    total = 0.3 + (GAP * 1 + GAP / 2 * 0.5) / 1000
    assert found["exposure"] == across_a_border(total)
    assert found["per_km"] == across_a_border(total / (0.1 + 1.5 * GAP / 1000))
