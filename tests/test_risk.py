"""Checks on the recorded exposure, with an invented city and invented records.

Expected values are the project's written rules or arithmetic done by hand.
"""

import json

import h3
import pandas as pd
import pytest
from pyproj import Transformer
from shapely import Point, box

from rotario.published import METRIC_CRS
from rotario.risk import city_cells, exposure, load, select, simple_count

to_degrees = Transformer.from_crs(METRIC_CRS, 4326, always_xy=True).transform
to_meters = Transformer.from_crs(4326, METRIC_CRS, always_xy=True).transform

# A square of 6 km, in meters.
WEST, SOUTH, EAST, NORTH = 660_000, 7_460_000, 666_000, 7_466_000
CITY = box(WEST, SOUTH, EAST, NORTH)
MIDDLE = (663_000, 7_463_000)
FAR = (661_000, 7_461_000)

NOW = pd.Timestamp("2026-01-01")
YESTERDAY = NOW - pd.Timedelta(days=1)


def records(*places_and_times):
    """Records as `load` returns them, from ((x, y) in meters, time) pairs."""
    rows = []
    for number, ((x, y), time) in enumerate(places_and_times):
        lon, lat = to_degrees(x, y)
        rows.append((number, pd.Timestamp(time), lat, lon))
    return pd.DataFrame(rows, columns=["number", "time", "lat", "lon"])


def selected(*places_and_times):
    return select(records(*places_and_times), CITY)


@pytest.mark.parametrize(("second", "kept"), [("11:00", 1), ("11:01", 2)])
def test_same_point_counts_once_within_an_hour(second, kept):
    found = selected((MIDDLE, "2020-05-01 10:00"), (MIDDLE, f"2020-05-01 {second}"))
    assert len(found) == kept


@pytest.mark.parametrize(("meters", "kept"), [(0.9, 1), (1.1, 2)])
def test_same_point_means_up_to_1_m(meters, kept):
    beside = (MIDDLE[0] + meters, MIDDLE[1])
    found = selected((MIDDLE, "2020-05-01 10:00"), (beside, "2020-05-01 10:00"))
    assert len(found) == kept


def test_each_repeat_is_compared_with_the_one_before_it():
    times = ["2020-05-01 10:00", "2020-05-01 10:50", "2020-05-01 11:40"]
    found = selected(*[(MIDDLE, time) for time in times])
    assert list(found["time"]) == [pd.Timestamp(times[0])]


def test_records_count_from_2018():
    found = selected((MIDDLE, "2017-12-31 23:59"), (FAR, "2018-01-01 00:00"))
    assert list(found["time"]) == [pd.Timestamp("2018-01-01")]


def test_a_repeat_of_a_2017_record_does_not_count():
    assert selected((MIDDLE, "2017-12-31 23:50"), (MIDDLE, "2018-01-01 00:10")).empty


def test_times_are_read_as_written(tmp_path):
    lon, lat = to_degrees(*MIDDLE)
    item = {
        "documentNumber": 7,
        "date": "2018-01-01T01:00:00.000Z",
        "latitude": str(lat),
        "longitude": str(lon),
    }
    path = tmp_path / "shootings.json"
    path.write_text(json.dumps([item]), encoding="utf-8")
    [time] = select(load(path), CITY)["time"]
    assert time == pd.Timestamp("2018-01-01 01:00")


def test_only_records_up_to_1_km_outside_enter():
    near, beyond = (EAST + 900, MIDDLE[1]), (EAST + 1100, MIDDLE[1])
    found = selected(
        (MIDDLE, "2020-05-01"), (near, "2020-05-02"), (beyond, "2020-05-03")
    )
    assert list(found["in_city"]) == [True, False]


def edge_places():
    """A hexagon centered outside the city, with a point of it on each side."""
    for y in range(SOUTH + 1000, NORTH - 1000, 50):
        inside, outside = (EAST - 5, y), (EAST + 5, y)
        cells = {
            h3.latlng_to_cell(lat, lon, 9)
            for lon, lat in (to_degrees(*inside), to_degrees(*outside))
        }
        if len(cells) == 1:
            [cell] = cells
            lat, lon = h3.cell_to_latlng(cell)
            if not CITY.contains(Point(to_meters(lon, lat))):
                return cell, inside, outside
    raise AssertionError("No such hexagon: change the invented city")


def test_edge_hexagon_needs_a_record_in_the_city():
    cell, inside, outside = edge_places()

    def cells(place):
        found = selected((place, "2020-05-01"))
        return city_cells(found, CITY)

    assert cell in cells(inside)
    assert cell not in cells(outside)
    assert cell not in cells(MIDDLE)


def test_simple_count_leaves_the_surroundings_out():
    outside = (EAST + 500, MIDDLE[1])
    found = selected(
        (MIDDLE, "2020-05-01"), (MIDDLE, "2020-05-02"), (outside, "2020-05-03")
    )
    counts = simple_count(found, city_cells(found, CITY))
    assert counts.sum() == 2
    lon, lat = to_degrees(*MIDDLE)
    assert counts[h3.latlng_to_cell(lat, lon, 9)] == 2
    lon, lat = to_degrees(*FAR)
    assert counts[h3.latlng_to_cell(lat, lon, 9)] == 0


# Hexagons 20 rings apart, too far to share weight. A and its neighbor do share.
A = h3.latlng_to_cell(-22.9, -43.4, 9)
B, C = h3.grid_ring(A, 20)[0], h3.grid_ring(A, 20)[60]
NEXT_TO_A = h3.grid_ring(A, 1)[0]


def weighed(*cells_and_times):
    return pd.DataFrame(cells_and_times, columns=["cell", "time"])


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (730.5, [0.98 * 2 / 3 + 0.01, 0.98 * 1 / 3 + 0.01]),  # weights 1 and 0.5
        (1461, [0.98 * 4 / 5 + 0.01, 0.98 * 1 / 5 + 0.01]),  # weights 1 and 0.25
    ],
    ids=["2 years", "4 years"],
)
def test_weight_halves_every_2_years(days, expected):
    earlier = YESTERDAY - pd.Timedelta(days=days)
    shares = exposure(weighed((A, YESTERDAY), (B, earlier)), [A, B], NOW)
    assert list(shares) == pytest.approx(expected)


def test_part_of_the_weight_spreads_and_the_total_is_kept():
    # The neighbors pull exp(-1/8) = 0.8825 each, against 1: 6.2950 in all.
    # Center: 0.7 + 0.3 / 6.2950 = 0.7477. Each neighbor: 0.3 * 0.8825 / 6.2950 = 0.0421.
    # Then 98% of that, plus 2% shared by the 7 hexagons.
    cells = [A, *h3.grid_ring(A, 1)]
    shares = exposure(weighed((A, YESTERDAY)), cells, NOW)
    assert shares[A] == pytest.approx(0.73556, abs=1e-5)
    assert list(shares.drop(A)) == pytest.approx([0.04407] * 6, abs=1e-5)
    assert shares.sum() == pytest.approx(1)


def test_hexagons_without_records_share_2_percent():
    shares = exposure(weighed((A, YESTERDAY)), [A, B, C], NOW)
    assert list(shares) == pytest.approx([0.98 + 0.02 / 3, 0.02 / 3, 0.02 / 3])


def test_records_around_the_city_raise_the_edge_but_do_not_appear():
    # Between A and its neighbor, each keeps 0.7 + 0.3 / 1.8825 = 0.8594 of its weight
    # and gives 0.1406 to the other. A ends with 0.8594 + 2 * 0.1406 = 1.1406; B has 1.
    # Shares: 0.98 * 1.1406 / 2.1406 + 0.01 = 0.5322, and 0.4678.
    city = weighed((A, YESTERDAY), (B, YESTERDAY))
    around = weighed((NEXT_TO_A, YESTERDAY), (NEXT_TO_A, YESTERDAY))
    shares = exposure(pd.concat([city, around]), [A, B], NOW)
    assert list(shares.index) == [A, B]
    assert list(shares) == pytest.approx([0.53219, 0.46781], abs=1e-5)
    assert list(exposure(city, [A, B], NOW)) == pytest.approx([0.5, 0.5])


def test_reference_date_only_decides_which_records_enter():
    before = weighed((A, YESTERDAY), (B, "2023-03-10 08:30"))
    before["time"] = pd.to_datetime(before["time"])
    shares = exposure(before, [A, B, C], NOW)
    next_year = exposure(before, [A, B, C], NOW + pd.DateOffset(years=1))
    assert list(next_year) == pytest.approx(list(shares))

    later = weighed((C, NOW + pd.Timedelta(days=1)))
    with_later = exposure(pd.concat([before, later]), [A, B, C], NOW)
    assert list(with_later) == pytest.approx(list(shares))
