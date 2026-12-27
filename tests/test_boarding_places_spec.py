"""Independent tests of the places to get on within 1 km, written from the spec.

Written without seeing the code. Expected values are the approved cases (numbers 2 to
10) or sums done by hand. Case 1 (real network) is covered elsewhere.
"""

import csv
import json

import pytest
import shapely
from pyproj import Transformer

from rotario.search import load_network, search

TO_METRES = Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)
TO_DEGREES = Transformer.from_crs("EPSG:31983", "EPSG:4326", always_xy=True)

# Invented places are (metres east, metres north) of the origin, which is at (0, 0).
# Every line stops right at the destination, so the total walk is the walk to the
# boarding stop, always less than the 4500 m of walking directly.
# "Sum" in the comments is 4 x walk + bus, the number that sorts stops and lines.
EAST, NORTH = TO_METRES.transform(-43.45, -22.90)
DESTINATION = (4500, 0)
DAY = ("04:00", "22:00")


def place(point):
    lon, lat = TO_DEGREES.transform(EAST + point[0], NORTH + point[1])
    return round(lat, 8), round(lon, 8)


def line(code, *calls, bus=7000, window=DAY):
    """Describe a line that ends at the destination.

    Each call is a place and the bus metres from there to the destination. A place
    alone is `bus` metres away.
    """
    calls = [call if isinstance(call[0], tuple) else (call, bus) for call in calls]
    total = calls[0][1]
    trip = [(point, total - left) for point, left in calls]
    return code, [*trip, (DESTINATION, total)], window


def by_day(start, end):
    """Write one window as in line_hours.csv, on weekdays. It may end on the next day."""
    if end < start:
        end = f"{int(end[:2]) + 24}{end[2:]}"
    return ["U", start, end]


WEEKDAYS = ("U", "U", "U")  # the day before, the day of the trip and the day after


def build(folder, *lines):
    stops, line_stops, line_hours, features = {}, [], [], []
    for code, trip, window in lines:
        key = [code, "0", 1]
        for sequence, (point, meters) in enumerate(trip, start=1):
            stop_id = f"s{point[0]}_{point[1]}"
            stops[point] = [stop_id, f"Stop {point}", *place(point), True]
            line_stops.append([*key, sequence, stop_id, meters])
        line_hours.append([*key, *by_day(*window)])
        properties = {
            "code": code,
            "number": code,
            "service": "",
            "type": "regular",
            "operator": "",
            "direction": "0",
            "destination": "Centro",
            "day": "U",
            "status": "same",
        }
        path = [place(point)[::-1] for point, _ in trip]
        geometry = {"type": "LineString", "coordinates": path}
        features.append(
            {"type": "Feature", "properties": properties, "geometry": geometry}
        )

    key = ["code", "direction", "pattern"]
    tables = {
        "stops.csv": [
            ["stop_id", "name", "lat", "lon", "in_current_layer"],
            *stops.values(),
        ],
        "line_stops.csv": [[*key, "sequence", "stop_id", "meters"], *line_stops],
        "line_hours.csv": [[*key, "day", "start", "end"], *line_hours],
    }
    for name, rows in tables.items():
        with (folder / name).open("w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerows(rows)
    collection = {"type": "FeatureCollection", "features": features}
    (folder / "lines.geojson").write_text(json.dumps(collection), encoding="utf-8")
    return load_network(folder)


def land_without(west, south, east, north):
    """Return 40 x 40 km of land with one rectangle of water."""
    water = shapely.box(EAST + west, NORTH + south, EAST + east, NORTH + north)
    around = shapely.box(EAST - 20000, NORTH - 20000, EAST + 20000, NORTH + 20000)
    return around - water


def find(folder, *lines, land=None):
    network = build(folder, *lines)
    ends = place((0, 0)), place(DESTINATION)
    return search(network, *ends, "10:00", WEEKDAYS, land)


def limits(result):
    return result["walk_limit_m"], result["boarding_radius_m"]


def names(result):
    return [item["name"] for item in result["lines"]]


def main_stops(result):
    return [item["stop"] for item in result["boarding_places"]]


def boardings(group):
    """Return name, boarding stop, walk and bus of each line of a result or place."""
    return [
        (
            item["name"],
            item["board"]["stop"],
            pytest.approx(item["board"]["walk_m"], abs=4),
            pytest.approx(item["bus_m"], abs=4),
        )
        for item in group["lines"]
    ]


def test_case_2_one_line_with_stops_600_m_apart_has_two_places(tmp_path):
    # B is 800 m from the origin (510² + 617² = 800²) and 600 m from A (510² + 317²).
    # Sums: A 4 x 300 + 6000 = 7200, B 4 x 800 + 5400 = 8600.
    a, b = (0, 300), (510, 617)
    result = find(tmp_path, line("100", (a, 6000), (b, 5400)))
    assert limits(result) == (1000, None)
    assert boardings(result) == [("100", f"Stop {a}", 300, 6000)]

    first, second = result["boarding_places"]
    assert boardings(first) == [("100", f"Stop {a}", 300, 6000)]
    assert boardings(second) == [("100", f"Stop {b}", 800, 5400)]
    for found, point in ((first, a), (second, b)):
        lat, lon = place(point)
        assert found["stop"] == f"Stop {point}"
        # 0.00002 degrees is about 2 m.
        assert found["at"] == pytest.approx({"lat": lat, "lon": lon}, abs=2e-5)
        assert found["crosses_water"] is False


def test_case_3_stops_350_m_apart_are_one_place(tmp_path):
    result = find(tmp_path, line("100", (0, 300)), line("200", (350, 300)))
    assert result["boarding_places"] == []
    assert names(result) == ["100", "200"]


def test_case_4_each_place_has_all_its_lines_with_the_walk_to_it(tmp_path):
    # A and B are 762 m apart. Sums: line 10 at A 1200 + 6800 = 8000, line 10 at B
    # 2800 + 6000 = 8800, line 20 at B 2800 + 6500 = 9300.
    a, b = (-300, 0), (0, 700)
    result = find(tmp_path, line("20", b, bus=6500), line("10", (a, 6800), (b, 6000)))
    assert main_stops(result) == [f"Stop {a}", f"Stop {b}"]
    at_a, at_b = result["boarding_places"]
    assert boardings(at_a) == [("10", f"Stop {a}", 300, 6800)]
    assert boardings(at_b) == [
        ("10", f"Stop {b}", 700, 6000),
        ("20", f"Stop {b}", 700, 6500),
    ]
    # The main list still has line 10 at its best stop, and items have the same shape.
    assert boardings(result) == [
        ("10", f"Stop {a}", 300, 6800),
        ("20", f"Stop {b}", 700, 6500),
    ]
    assert {frozenset(item) for item in at_b["lines"]} == {
        frozenset(result["lines"][0])
    }


def test_case_5_a_line_boards_at_its_best_stop_of_the_place(tmp_path):
    # The two stops are 241 m apart. Sums: 1200 + 6000 = 7200 at the closer one and
    # 1600 + 5000 = 6600 at the other. The second place is 900 m or more from both.
    closer, better, elsewhere = (0, 300), (240, 320), (0, -600)
    result = find(
        tmp_path,
        line("100", (closer, 6000), (better, 5000)),
        line("200", elsewhere),
    )
    assert main_stops(result) == [f"Stop {better}", f"Stop {elsewhere}"]
    assert boardings(result["boarding_places"][0]) == [
        ("100", f"Stop {better}", 400, 5000)
    ]


def test_case_6_places_go_up_to_1000_m(tmp_path):
    # The first line is only there to have a second place, so the list is not empty.
    result = find(
        tmp_path,
        line("100", (0, 300)),
        line("200", (-990, 0)),
        line("300", (0, -1010)),
    )
    assert main_stops(result) == ["Stop (0, 300)", "Stop (-990, 0)"]
    assert names(result) == ["100", "200"]


def test_case_7_only_the_first_five_places_appear(tmp_path):
    # Same bus distance, so the shortest walk comes first. The closest two places are
    # 500 m apart: 300 and 800 m north, 400 and 900 m south.
    result = find(
        tmp_path,
        line("600", (0, -900)),
        line("500", (0, 800)),
        line("300", (600, 0)),
        line("100", (0, 300)),
        line("400", (-700, 0)),
        line("200", (0, -400)),
    )
    assert [names(found) for found in result["boarding_places"]] == [
        ["100"],
        ["200"],
        ["300"],
        ["400"],
        ["500"],
    ]
    assert names(result) == ["100", "200", "300", "400", "500", "600"]


def test_case_8_a_place_by_land_comes_before_a_closer_one_across_water(tmp_path):
    across, by_land = (-500, 0), (0, 900)
    result = find(
        tmp_path,
        line("100", across),
        line("200", by_land),
        land=land_without(-400, -5000, -300, 5000),
    )
    assert [
        (found["stop"], found["crosses_water"]) for found in result["boarding_places"]
    ] == [(f"Stop {by_land}", False), (f"Stop {across}", True)]
    # The main list keeps its order: 2000 + 7000 before 3600 + 7000.
    assert names(result) == ["100", "200"]


def test_case_9_a_place_without_lines_at_that_time_does_not_appear(tmp_path):
    result = find(
        tmp_path,
        line("100", (300, 0), window=("20:00", "22:00")),
        line("200", (0, 500)),
        line("300", (0, -600)),
    )
    assert main_stops(result) == ["Stop (0, 500)", "Stop (0, -600)"]
    assert names(result) == ["200", "300"]


def test_case_10_a_single_place_is_not_a_choice(tmp_path):
    result = find(tmp_path, line("100", (0, 300)), line("200", (0, 300), bus=8000))
    assert result["boarding_places"] == []
    assert (names(result), limits(result)) == (["100", "200"], (1000, None))


def test_case_10_no_places_when_no_line_is_within_1_km(tmp_path):
    result = find(tmp_path, line("100", (0, 1200)), line("200", (0, -1300)))
    assert result["boarding_places"] == []
    assert (names(result), limits(result)) == (["100", "200"], (None, 2500))


# Extra cases: combinations of rules, worked out by hand


def test_line_across_water_is_the_last_of_its_place(tmp_path):
    # The first two stops are 361 m apart (300 east, 200 north), so they are one place.
    # Sums: by land 2400 + 7000 = 9400, across water 2000 + 6000 = 8000. The walk of
    # 500 m to the second has 167 m of water, from 150 to 250 m west; the walk by land
    # goes straight north. The other place is 1200 m or more from both.
    by_land, across, elsewhere = (0, 600), (-300, 400), (0, -800)
    result = find(
        tmp_path,
        line("20", across, bus=6000),
        line("10", by_land),
        line("30", elsewhere),
        land=land_without(-250, 100, -150, 500),
    )
    assert [
        (found["stop"], found["crosses_water"], names(found))
        for found in result["boarding_places"]
    ] == [
        (f"Stop {by_land}", False, ["10", "20"]),
        (f"Stop {elsewhere}", False, ["30"]),
    ]


def test_a_stop_between_two_places_does_not_join_them(tmp_path):
    # 350 m from one stop to the next, 700 m from the first to the last. Walks: 300,
    # 461 and 762 m, with the same bus distance.
    first, between, last = (0, 300), (350, 300), (700, 300)
    result = find(tmp_path, line("300", last), line("200", between), line("100", first))
    assert main_stops(result) == [f"Stop {first}", f"Stop {last}"]
    assert boardings(result["boarding_places"][0]) == [
        ("100", f"Stop {first}", 300, 7000),
        ("200", f"Stop {between}", 461, 7000),
    ]
    assert "300" in names(result["boarding_places"][1])
