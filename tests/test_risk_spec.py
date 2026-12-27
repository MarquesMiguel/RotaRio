"""Independent tests of recorded exposure, written from the spec without seeing the code.

Expected values are the approved cases (1 to 16) or sums done by hand. Tests marked
"Extra" go beyond the approved cases. All records and city shapes are invented and lie
in open sea.
"""

import json
from math import hypot

import h3
import pandas as pd
import pytest
from pyproj import Transformer
from shapely import Point, box

from rotario.published import METRIC_CRS
from rotario.risk import city_cells, exposure, load, select, simple_count

TO_METRES = Transformer.from_crs(4326, METRIC_CRS, always_xy=True)
TO_DEGREES = Transformer.from_crs(METRIC_CRS, 4326, always_xy=True)

HOME = h3.latlng_to_cell(-24.5, -43.5, 9)
NEXT = h3.grid_ring(HOME, 1)[0]
FAR = h3.grid_ring(HOME, 20)[0]
OTHER_FAR = h3.grid_ring(HOME, 20)[60]  # also over 6 rings from FAR

AS_OF = pd.Timestamp("2024-01-01")
RECENT = AS_OF - pd.Timedelta(days=1)


def centre(cell):
    lat, lon = h3.cell_to_latlng(cell)
    return TO_METRES.transform(lon, lat)


EAST, NORTH = centre(HOME)
CITY = box(EAST, NORTH, EAST + 10_000, NORTH + 10_000)


def raw(*rows):
    """Records as load() returns them, from (x, y, time). Metres from the city's corner.

    They are numbered 1, 2, 3... in the order given.
    """
    records = []
    for number, (x, y, time) in enumerate(rows, start=1):
        lon, lat = TO_DEGREES.transform(EAST + x, NORTH + y)
        records.append((number, pd.Timestamp(time), lat, lon))
    return pd.DataFrame(records, columns=["number", "time", "lat", "lon"])


def at(minutes):
    return pd.Timestamp("2020-05-10 12:00") + pd.Timedelta(minutes=minutes)


def kept(*rows):
    """Numbers of the records that select() keeps."""
    return sorted(select(raw(*rows), CITY)["number"])


def selected(*rows):
    """Records as select() returns them, from (cell, time, in_city)."""
    records = [
        (number, time, *h3.cell_to_latlng(cell), in_city, cell)
        for number, (cell, time, in_city) in enumerate(rows, start=1)
    ]
    columns = ["number", "time", "lat", "lon", "in_city", "cell"]
    return pd.DataFrame(records, columns=columns)


def shares(records, cells, as_of=AS_OF):
    """Exposure as a plain list, after checking what must hold in every case."""
    result = exposure(records, cells, as_of)
    assert list(result.index) == cells
    assert result.sum() == pytest.approx(1)
    return list(result)


def near(*values):
    return pytest.approx(list(values), abs=1e-5)


# Loading


def test_case_5_clock_time_is_kept_as_written(tmp_path):
    # A 3-hour shift would move the record to 2017 and drop it.
    lon, lat = TO_DEGREES.transform(EAST + 5000, NORTH + 5000)
    record = {
        "documentNumber": 71,
        "date": "2018-01-01T01:00:00.000Z",
        "latitude": str(lat),
        "longitude": str(lon),
        "unused": "x",
    }
    path = tmp_path / "records.json"
    path.write_text(json.dumps([record]), encoding="utf-8")

    records = load(path)
    assert list(records.columns) == ["number", "time", "lat", "lon"]
    [row] = records.itertuples()
    assert (row.number, row.lat, row.lon) == (71, lat, lon)
    assert row.time == pd.Timestamp("2018-01-01 01:00")
    assert row.time.tzinfo is None
    assert list(select(records, CITY)["number"]) == [71]


# Selection


@pytest.mark.parametrize(("minutes", "expected"), [(60, [1]), (61, [1, 2])])
def test_case_1_repeat_within_one_hour(minutes, expected):
    assert kept((5000, 5000, at(0)), (5000, 5000, at(minutes))) == expected


@pytest.mark.parametrize(("metres", "count"), [(0.9, 1), (1.1, 2)])
def test_case_2_repeat_within_one_metre(metres, count):
    assert len(kept((5000, 5000, at(0)), (5000 + metres, 5000, at(0)))) == count


def test_case_3_chain_of_repeats_counts_once():
    assert kept(*[(5000, 5000, at(m)) for m in (0, 50, 100)]) == [1]


def test_extra_repeats_do_not_depend_on_input_order():
    # Point P at 0, 50 and 100 min. Point Q at 30 and 200 min, in between P's records.
    p, q = (5000, 5000), (7000, 7000)
    rows = [(*p, at(100)), (*q, at(200)), (*p, at(0)), (*q, at(30)), (*p, at(50))]
    assert kept(*rows) == [2, 3, 4]


def test_case_4_records_start_in_2018():
    rows = (2000, 2000, "2017-12-31 23:59"), (8000, 8000, "2018-01-01 00:00")
    assert kept(*rows) == [2]


def test_case_6_repeat_of_a_2017_record_is_dropped():
    rows = (5000, 5000, "2017-12-31 23:50"), (5000, 5000, "2018-01-01 00:10")
    assert kept(*rows) == []


def test_case_7_margin_is_1000_metres():
    rows = (100, 5000, at(0)), (-900, 5000, at(0)), (-1100, 5000, at(0))
    records = raw(*rows)
    result = select(records, CITY).set_index("number")
    assert result["in_city"].to_dict() == {1: True, 2: False}
    # Extra: the hexagon is the level 9 one of the record's point.
    for number, lat, lon in (
        records[["number", "lat", "lon"]].iloc[:2].itertuples(False)
    ):
        assert result.loc[number, "cell"] == h3.latlng_to_cell(lat, lon, 9)


# Hexagons of the city


def test_case_8_edge_hexagon_needs_a_record_inside_the_city():
    # Round city with a 500 m radius. Centres are at 0 m (HOME), about 350 m (ring 1)
    # and about 600 m or more (ring 2), so ring 2 only touches the city
    # with its near side.
    city = Point(EAST, NORTH).buffer(500)

    def toward(cell, metres):
        x, y = centre(cell)
        length = hypot(x - EAST, y - NORTH)
        return (x - EAST) * metres / length, (y - NORTH) * metres / length

    ring = h3.grid_ring(HOME, 2)
    closest = sorted(
        ring, key=lambda c: hypot(centre(c)[0] - EAST, centre(c)[1] - NORTH)
    )
    with_record, only_margin = closest[:2]
    rows = [
        (*toward(with_record, 480), at(0)),
        (*toward(only_margin, 540), at(0)),
        (0, 0, at(0)),
    ]
    records = select(raw(*rows), city)
    # The setup is as described: which hexagon and which side of the limit.
    found = records.set_index("cell")["in_city"].to_dict()
    assert found == {with_record: True, only_margin: False, HOME: True}

    expected = sorted([*h3.grid_disk(HOME, 1), with_record])
    assert city_cells(records, city) == expected


# Simple count


def test_case_9_count_leaves_the_margin_out_and_shows_zero():
    records = selected((HOME, at(0), True), (HOME, at(0), True), (NEXT, at(0), False))
    result = simple_count(records, [FAR, HOME])
    assert list(result.index) == [FAR, HOME]
    assert list(result) == [0, 2]


def test_extra_count_ignores_margin_record_in_a_listed_hexagon():
    records = selected((NEXT, at(0), True), (NEXT, at(0), False), (HOME, at(0), True))
    assert list(simple_count(records, [NEXT, HOME])) == [1, 1]


# Exposure


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        # 2 years: weights 1 and 1/2. 0.98 x 2/3 + 0.01 and 0.98 x 1/3 + 0.01.
        (730.5, near(0.66333, 0.33667)),
        # 4 years: weights 1 and 1/4. 0.98 x 4/5 + 0.01 and 0.98 x 1/5 + 0.01.
        (1461, near(0.794, 0.206)),
    ],
)
def test_cases_10_11_and_15_weight_halves_every_two_years(days, expected):
    older = RECENT - pd.Timedelta(days=days)
    records = selected((HOME, RECENT, True), (FAR, older, True))
    assert shares(records, [HOME, FAR]) == expected
    # Case 15: one more year of age for all changes nothing.
    assert shares(records, [HOME, FAR], AS_OF + pd.Timedelta(days=365.25)) == expected


def test_case_12_part_of_the_weight_goes_to_the_neighbours():
    # exp(-1/8) = 0.88250, and 1 + 6 x 0.88250 = 6.29498.
    # Centre: 0.7 + 0.3 / 6.29498 = 0.74766. Neighbour: 0.3 x 0.88250 / 6.29498 = 0.04206.
    # Then 0.98 x each + 0.02 / 7.
    cells = [HOME, *h3.grid_ring(HOME, 1)]
    result = shares(selected((HOME, RECENT, True)), cells)
    assert result == near(0.73556, *[0.04407] * 6)


def test_extra_hexagon_with_few_neighbours_keeps_its_total():
    # Same city, record in NEXT: itself, 3 hexagons at ring 1 and 3 at ring 2.
    # exp(-4/8) = 0.60653, and 1 + 3 x 0.88250 + 3 x 0.60653 = 5.46708.
    # Itself: 0.7 + 0.3 / 5.46708 = 0.75487, and 0.98 x 0.75487 + 0.02 / 7 = 0.74263.
    # Ring 1: 0.3 x 0.88250 / 5.46708 = 0.04843, which gives 0.05031.
    # Ring 2: 0.3 x 0.60653 / 5.46708 = 0.03328, which gives 0.03547.
    cells = sorted(h3.grid_disk(HOME, 1), key=lambda c: h3.grid_distance(NEXT, c))
    result = shares(selected((NEXT, RECENT, True)), cells)
    assert result == near(0.74263, *[0.05031] * 3, *[0.03547] * 3)


def test_case_13_empty_hexagons_get_a_small_equal_share():
    # 0.98 + 0.02 / 3 and 0.02 / 3.
    result = shares(selected((HOME, RECENT, True)), [FAR, HOME, OTHER_FAR])
    assert result == near(0.00667, 0.98667, 0.00667)


@pytest.mark.parametrize(
    ("ring", "expected"),
    [
        # exp(-36/8) = 0.01111. 0.3 x 0.01111 / 1.01111 = 0.00330.
        # 0.98 x 0.00330 + 0.01 = 0.01323, and the rest stays.
        (6, near(0.98677, 0.01323)),
        # Out of reach: 0.98 + 0.01 and 0.01.
        (7, near(0.99, 0.01)),
    ],
)
def test_extra_sharing_stops_after_the_sixth_ring(ring, expected):
    cells = [HOME, h3.grid_ring(HOME, ring)[0]]
    assert shares(selected((HOME, RECENT, True)), cells) == expected


def test_case_14_margin_records_reach_the_edge_of_the_city():
    # HOME is A, FAR is B and NEXT is outside. Between A and NEXT, 1.88250 in total:
    # each passes 0.3 x 0.88250 / 1.88250 = 0.14064 to the other and keeps 0.85936.
    # A: 0.85936 + 2 x 0.14064 = 1.14064. B: 1. Shares 0.53285 and 0.46715.
    # Then 0.98 x each + 0.01.
    records = selected(
        (HOME, RECENT, True),
        (FAR, RECENT, True),
        (NEXT, RECENT, False),
        (NEXT, RECENT, False),
    )
    assert shares(records, [HOME, FAR]) == near(0.53219, 0.46781)
    assert shares(records[records["in_city"]], [HOME, FAR]) == near(0.5, 0.5)


def test_extra_margin_record_in_a_listed_hexagon_counts_in_exposure():
    # Unlike in the simple count. Without it: 0.98 + 0.01 and 0.01.
    records = selected((FAR, RECENT, False), (HOME, RECENT, True))
    assert shares(records, [HOME, FAR]) == near(0.5, 0.5)
    assert shares(records[records["in_city"]], [HOME, FAR]) == near(0.99, 0.01)


@pytest.mark.parametrize("delay", ["0s", "1D"])  # "0s", exactly at as_of, is extra
def test_case_16_only_records_before_as_of_enter(delay):
    late = AS_OF + pd.Timedelta(delay)
    records = selected((HOME, RECENT, True), (FAR, late, True))
    assert shares(records, [HOME, FAR]) == near(0.99, 0.01)


def test_extra_late_margin_record_does_not_enter_the_grid():
    # If NEXT joined the grid, HOME would lose 0.14064 of its weight to it.
    late = AS_OF + pd.Timedelta(days=1)
    rows = (HOME, RECENT, True), (FAR, RECENT, True), (NEXT, late, False)
    assert shares(selected(*rows), [HOME, FAR]) == near(0.5, 0.5)
