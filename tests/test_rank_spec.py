"""Tests of `rank` written from its spec and approved cases, without seeing the code.

Points are in meters from HOME, the center of a resolution 9 hexagon. The person
leaves from HOME and comes back to it, so a line that goes out and back from there
has no walk. When every hexagon has the same value, its relative value is 1 and the
total exposure of such a line is simply its length in km.
"""

import copy

import h3
import pandas as pd
import pytest
from pyproj import Transformer

from rotario.compare import rank

TO_METERS = Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)
TO_DEGREES = Transformer.from_crs("EPSG:31983", "EPSG:4326", always_xy=True)

HOME_CELL = h3.latlng_to_cell(-22.9, -43.4, 9)
NEXT_CELL = h3.grid_ring(HOME_CELL, 1)[0]


def meters(cell):
    lat, lon = h3.cell_to_latlng(cell)
    return TO_METERS.transform(lon, lat)


HOME_X, HOME_Y = meters(HOME_CELL)


def at(x, y):
    """(lat, lon) of a point x meters east and y meters north of HOME."""
    lon, lat = TO_DEGREES.transform(HOME_X + x, HOME_Y + y)
    return lat, lon


HOME = at(0, 0)
UNIFORM = pd.Series({HOME_CELL: 7.0, NEXT_CELL: 7.0})


def line(name, *points):
    """A line through the points, from the first to the last one."""
    route = [list(at(*point)) for point in points]
    board, alight = (route[0], route[-1]) if route else (HOME, HOME)
    return {
        "name": name,
        "route": route,
        "board_at": {"lat": board[0], "lon": board[1]},
        "alight_at": {"lat": alight[0], "lon": alight[1]},
    }


def loop(name, km):
    """A line of this length that goes out from HOME and back, with no walk."""
    return line(name, (0, 0), (km * 500, 0), (0, 0))


def no_route(name):
    return line(name)


def far_option(name, walk_m, bus_m, side=(1, 0), crosses_water=False):
    """An option of the far search: the same walk at both ends, in a straight line."""
    x, y = side
    turn = walk_m + bus_m / 2
    stop = (x * walk_m, y * walk_m)
    return line(name, stop, (x * turn, y * turn), stop) | {
        "bus_m": bus_m,
        "board": {"walk_m": walk_m},
        "alight": {"walk_m": walk_m},
        "crosses_water": crosses_water,
    }


def answer(*lines, places=(), walk_limit_m=1000):
    return {
        "walk_limit_m": walk_limit_m,
        "lines": list(lines),
        "boarding_places": list(places),
    }


def summary(lines):
    return [(x["name"], x["band"], x["lowest"], x["shortest"]) for x in lines]


def ranked(*lines, shares=UNIFORM, destination=HOME, **options):
    result = rank(answer(*lines, **options), HOME, destination, shares)
    return summary(result["lines"])


# Each line of the results: name, band, lowest, shortest.
@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        pytest.param(
            [loop("X", 3.0), loop("Y", 1.0)],
            [("Y", 1, True, False), ("X", 3, False, True)],
            id="case 1: the lowest is not the shortest",
        ),
        pytest.param(
            [loop("X", 1.0), loop("Y", 3.0)],
            [("X", 1, True, True), ("Y", 3, False, False)],
            id="case 2: the lowest is also the shortest",
        ),
        pytest.param(
            [loop("X", 1.2), loop("Y", 1.0)],
            [("X", 1, False, True), ("Y", 1, False, False)],
            id="case 3: same band keeps the search order",
        ),
        pytest.param(
            [loop("X", 1.0)],
            [("X", 1, False, True)],
            id="case 4: one line",
        ),
        pytest.param(
            [loop("A", 1.0), no_route("V"), loop("B", 3.0)],
            [("A", 1, True, True), ("B", 3, False, False), ("V", None, False, False)],
            id="case 5: a line without a route goes to the end",
        ),
        pytest.param(
            [loop("A", 1.0), no_route("V")],
            [("A", 1, False, True), ("V", None, False, False)],
            id="case 6: only one line has a route",
        ),
        pytest.param(
            [no_route("V"), no_route("A")],
            [("V", None, False, True), ("A", None, False, False)],
            id="case 7: no line has a route",
        ),
        # From the band limits in the spec: 1.5 times the lowest is band 2.
        pytest.param(
            [loop("X", 3.0), loop("Y", 1.5), loop("Z", 1.0)],
            [("Z", 1, True, False), ("Y", 2, False, False), ("X", 3, False, True)],
            id="the three bands",
        ),
    ],
)
def test_bands_order_and_marks(lines, expected):
    assert ranked(*lines) == expected


def test_each_boarding_place_compares_only_its_own_lines():
    # Case 8. B is in band 3 next to A, and in band 1 when it is alone.
    places = [
        {"stop": "P", "lines": [loop("B", 3.0), loop("A", 1.0)]},
        {"stop": "Q", "lines": [loop("B", 3.0)]},
    ]
    result = rank(answer(places=places), HOME, HOME, UNIFORM)

    first, second = result["boarding_places"]
    assert (first["stop"], second["stop"]) == ("P", "Q")
    assert summary(first["lines"]) == [("A", 1, True, False), ("B", 3, False, False)]
    assert summary(second["lines"]) == [("B", 1, False, False)]


# Far options (walk_limit_m None). With the same value everywhere, the exposure in km
# is also the length that decides the shortest: 4 x both walks + bus.


def test_far_options_are_compared_even_with_repeated_names():
    # X at one stop: 4 x 2.4 + 30 = 39.6, and 39.6 / 14 = 2.8, band 3.
    # Y: 4 x 3.0 + 2 = 14, the lowest and the shortest, although X walks less.
    # X at another stop: 4 x 4.0 + 6 = 22, and 22 / 14 = 1.6, band 2.
    options = [
        far_option("X", 1200, 30_000),
        far_option("Y", 1500, 2000),
        far_option("X", 2000, 6000),
    ]
    result = rank(answer(*options, walk_limit_m=None), HOME, HOME, UNIFORM)

    assert summary(result["lines"]) == [
        ("Y", 1, True, True),
        ("X", 2, False, False),
        ("X", 3, False, False),
    ]
    assert [x["bus_m"] for x in result["lines"]] == [2000, 6000, 30_000]


def test_the_shortest_far_option_is_neither_the_first_nor_the_lowest():
    # Values 19 and 1, mean 10: relative 1.9 in NEXT_CELL and 0.1 everywhere else.
    # First: 4 x 4.0 + 8 = 24 km, all in low hexagons: 2.4.
    # Calm: 4 x 3.0 + 3 = 15 km, all in low hexagons: 1.5, the lowest.
    # Quick: 4 x 2.4 + 4 = 13.6 km, the shortest (without the 4 it would be Calm:
    # 6.0 against 6.4). Each walk crosses about 0.35 km of NEXT_CELL:
    # 4 x 2 x (0.35 x 1.9 + 0.85 x 0.1) + 4 x 0.1 = 6.4.
    # First / Calm = 1.6, band 2. Quick / Calm = 4.3, band 3.
    shares = pd.Series({NEXT_CELL: 19.0, HOME_CELL: 1.0})
    next_x, next_y = meters(NEXT_CELL)
    x, y = next_x - HOME_X, next_y - HOME_Y
    distance = (x**2 + y**2) ** 0.5
    to_next = (x / distance, y / distance)
    away = (-x / distance, -y / distance)
    options = [
        far_option("first", 2000, 8000, side=away),
        far_option("calm", 1500, 3000, side=away),
        far_option("quick", 1200, 4000, side=to_next),
    ]

    assert ranked(*options, shares=shares, walk_limit_m=None) == [
        ("calm", 1, True, False),
        ("first", 2, False, False),
        ("quick", 3, False, True),
    ]


def test_far_options_across_water_are_left_out_of_the_comparison():
    # Both W would be the lowest and the shortest: 4 x 2.4 + 1 = 10.6.
    # X: 39.6 and Y: 14, as above, so X is in band 3.
    options = [
        far_option("W1", 1200, 1000, crosses_water=True),
        far_option("X", 1200, 30_000),
        far_option("W2", 1200, 1000, crosses_water=True),
        far_option("Y", 1500, 2000),
    ]

    assert ranked(*options, walk_limit_m=None) == [
        ("Y", 1, True, True),
        ("X", 3, False, False),
        ("W1", None, False, False),
        ("W2", None, False, False),
    ]


def test_one_far_option_alone_is_not_compared():
    water = far_option("W", 1200, 1000, crosses_water=True)
    dry = far_option("Y", 1500, 2000)

    assert ranked(dry, walk_limit_m=None) == [("Y", None, False, False)]
    assert ranked(water, dry, walk_limit_m=None) == [
        ("W", None, False, False),
        ("Y", None, False, False),
    ]


def test_crossing_water_changes_nothing_when_lines_are_near():
    # Same as case 1.
    x = loop("X", 3.0) | {"crosses_water": False}
    y = loop("Y", 1.0) | {"crosses_water": True}

    assert ranked(x, y) == [("Y", 1, True, False), ("X", 3, False, True)]


def test_other_keys_survive_and_exposure_values_stay_out():
    # Case 10.
    x = loop("X", 3.0) | {"trip_km": 3.0}
    y = loop("Y", 1.0) | {"trip_km": 1.0}
    place = {"stop": "P", "walk_m": 1200, "lines": [x, y]}
    search = answer(x, y, places=[place]) | {"feed_date": "2026-01-01"}

    result = rank(copy.deepcopy(search), HOME, HOME, UNIFORM)

    assert result["feed_date"] == "2026-01-01"
    assert result["walk_limit_m"] == 1000
    assert result["boarding_places"][0]["stop"] == "P"
    assert result["boarding_places"][0]["walk_m"] == 1200
    for lines in (result["lines"], result["boarding_places"][0]["lines"]):
        assert [found["name"] for found in lines] == ["Y", "X"]
        for found, original in zip(lines, (y, x), strict=True):
            assert {key: found[key] for key in original} == original
            assert not {"exposure", "per_km"} & set(found)


def test_a_short_line_through_a_high_hexagon_ends_after_a_long_one():
    # Values 19 and 1, mean 10: relative 1.9 in NEXT_CELL and 0.1 everywhere else.
    # Short: HOME to the center of NEXT_CELL and back, twice. Centers are about
    # 0.35 km apart, so 1.4 km, half in each hexagon: 0.7 x 1.9 + 0.7 x 0.1 = 1.4.
    # Long: 3.0 km out and back to the other side: 3.0 x 0.1 = 0.3.
    # 1.4 / 0.3 = 4.7, band 3.
    shares = pd.Series({NEXT_CELL: 19.0, HOME_CELL: 1.0})
    next_x, next_y = meters(NEXT_CELL)
    x, y = next_x - HOME_X, next_y - HOME_Y
    scale = 1500 / (x**2 + y**2) ** 0.5
    short = line("short", (0, 0), (x, y), (0, 0), (x, y), (0, 0))
    long = line("long", (0, 0), (-x * scale, -y * scale), (0, 0))

    assert ranked(short, long, shares=shares) == [
        ("long", 1, True, False),
        ("short", 3, False, True),
    ]


def test_a_hexagon_without_a_value_takes_the_lowest_one():
    # Values 19 and 1, mean 10: relative 0.1 in HOME_CELL and in absent hexagons.
    # Inside: 1.0 km in HOME_CELL (100 m out and back, 5 times): 0.1.
    # Outside: 1.0 km, 0.5 km out and back, mostly in absent hexagons: also 0.1.
    # With 0 for absent hexagons, "inside" would be about 3 times "outside". With
    # the mean, "outside" would be about 7 times "inside".
    shares = pd.Series({NEXT_CELL: 19.0, HOME_CELL: 1.0})
    next_x, next_y = meters(NEXT_CELL)
    x, y = HOME_X - next_x, HOME_Y - next_y
    scale = 500 / (x**2 + y**2) ** 0.5
    inside = line("inside", *[(0, 0), (100, 0)] * 5, (0, 0))
    outside = line("outside", (0, 0), (x * scale, y * scale), (0, 0))

    assert ranked(inside, outside, shares=shares) == [
        ("inside", 1, False, True),
        ("outside", 1, False, False),
    ]


def test_long_walks_move_a_line_down():
    # The destination is 2 km east of HOME.
    # Far: 2.0 km of bus, with a walk of 0.5 km at each end: 2.0 + 4 x 1.0 = 6.0.
    # Near: 2.4 km of bus (goes 0.2 km past the destination and back), no walk: 2.4.
    # 6.0 / 2.4 = 2.5, band 3. With only one of the walks it would be 1.7, band 2.
    far = line("far", (0, 500), (2000, 500))
    near = line("near", (0, 0), (2200, 0), (2000, 0))

    assert ranked(far, near, destination=at(2000, 0)) == [
        ("near", 1, True, False),
        ("far", 3, False, True),
    ]
