"""Independent tests of the direct search, written from the spec without seeing the code.

Expected values are the approved cases (S, T, R and P numbers) or sums done by hand.
"""

import csv
import json
import logging
from itertools import pairwise
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pyproj import Transformer

from rotario.api import app
from rotario.search import load_network, search

# Invented network: everything lies on one straight west-east street, measured in metres.
# The origin is at 0. `meters` (bus distance) is chosen freely, as if the bus made detours.
TO_METRES = Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)
TO_DEGREES = Transformer.from_crs("EPSG:31983", "EPSG:4326", always_xy=True)
EAST, NORTH = TO_METRES.transform(-43.45, -22.90)

DAY = ("04:00", "22:00")
TRIP = [(0, 0), (5000, 5000)]  # (position on the street, bus metres)


def place(x):
    lon, lat = TO_DEGREES.transform(EAST + x, NORTH)
    return round(lat, 8), round(lon, 8)


def line(code, *lists, path=None, direction=0, **properties):
    """Describe one direction of a line. Each list is (stops, window, window, ...)."""
    path = path or [x for x, _ in lists[0][0]]
    properties = {
        "code": code,
        "number": code,
        "service": "",
        "type": "regular",
        "operator": "",
        "direction": str(direction),
        "destination": "Centro",
        "day": "U",
        "status": "same",
    } | properties
    return {"lists": lists, "path": path, "properties": properties}


def by_day(start, end):
    """Write one window as in line_hours.csv, on weekdays. It may end on the next day."""
    if end < start:
        end = f"{int(end[:2]) + 24}{end[2:]}"
    return ["U", start, end]


WEEKDAYS = ("U", "U", "U")  # the day before, the day of the trip and the day after


def build(folder, *lines):
    stops, line_stops, line_hours, features = {}, [], [], []
    for item in lines:
        properties = item["properties"]
        for pattern, (trip, *windows) in enumerate(item["lists"], start=1):
            key = [properties["code"], properties["direction"], pattern]
            for sequence, (x, meters) in enumerate(trip, start=1):
                stops[x] = [f"s{x}", f"Stop {x}", *place(x), True]
                line_stops.append([*key, sequence, f"s{x}", meters])
            line_hours += [[*key, *by_day(*window)] for window in windows]
        path = [place(x)[::-1] for x in item["path"]]
        geometry = {"type": "LineString", "coordinates": path}
        features.append(
            {"type": "Feature", "properties": properties, "geometry": geometry}
        )

    key = ["code", "direction", "pattern"]
    tables = {
        "stops.csv": [["stop_id", "name", "lat", "lon", "in_current_layer"]]
        + list(stops.values()),
        "line_stops.csv": [[*key, "sequence", "stop_id", "meters"], *line_stops],
        "line_hours.csv": [[*key, "day", "start", "end"], *line_hours],
    }
    for name, rows in tables.items():
        with (folder / name).open("w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerows(rows)
    collection = {"type": "FeatureCollection", "features": features}
    (folder / "lines.geojson").write_text(json.dumps(collection), encoding="utf-8")
    return load_network(folder)


def find(folder, *lines, to=5000, time="10:00"):
    return search(build(folder, *lines), place(0), place(to), time, WEEKDAYS)


def names(result):
    return [item["name"] for item in result["lines"]]


def metres(value):
    return pytest.approx(value, abs=4)


# Stops, distances and order


def test_s1_boards_where_walking_and_riding_cost_least(tmp_path):
    # 4 x 0 + 5000 = 5000, against 4 x 300 + 4600 = 5800.
    trip = [(0, 0), (300, 400), (4000, 5000)]
    result = find(tmp_path, line("100", (trip, DAY)), to=4000)
    [found] = result["lines"]
    assert result["walk_limit_m"] == 1000
    assert result["unchecked_lines"] == []
    assert (found["name"], found["destination"]) == ("100", "Centro")
    assert found["departures"] == {"start": "04:00", "end": "22:00"}
    assert found["board"] == {"stop": "Stop 0", "walk_m": metres(0)}
    assert found["alight"] == {"stop": "Stop 4000", "walk_m": metres(0)}
    assert found["bus_m"] == metres(5000)


def test_s2_circular_line_does_not_ride_the_whole_loop(tmp_path):
    # 4 x 350 + 2000 = 3400, against 4 x 50 + 10000 = 10200.
    trip = [(0, 0), (1150, 2000), (1550, 10000)]
    [found] = find(tmp_path, line("100", (trip, DAY)), to=1500)["lines"]
    assert found["alight"] == {"stop": "Stop 1150", "walk_m": metres(350)}
    assert found["bus_m"] == metres(2000)


def test_s3_line_in_the_opposite_direction_does_not_appear(tmp_path):
    trip = [(5000, 0), (0, 5000)]
    assert find(tmp_path, line("100", (trip, DAY)))["lines"] == []


@pytest.mark.parametrize(
    ("to_board", "from_alight", "long_walk"),
    [(390, 390, False), (410, 0, True), (0, 410, True)],
)
def test_s4_long_walk_is_over_400_m_at_either_end(
    tmp_path, to_board, from_alight, long_walk
):
    trip = [(-to_board, 0), (5000 + from_alight, 6000)]
    result = find(tmp_path, line("100", (trip, DAY)))
    [found] = result["lines"]
    assert result["walk_limit_m"] == 1000
    assert found["long_walk"] is long_walk
    assert found["board"]["walk_m"] == metres(to_board)
    assert found["alight"]["walk_m"] == metres(from_alight)


def test_s5_near_and_far_lines_both_appear(tmp_path):
    # 4 x 700 + 5700 = 8500 comes before 4 x 300 + 8000 = 9200, despite the long walk.
    near = line("100", ([(-300, 0), (5000, 8000)], DAY))
    far = line("200", ([(-700, 0), (5000, 5700)], DAY))
    result = find(tmp_path, near, far)
    assert result["walk_limit_m"] == 1000
    assert [(item["name"], item["long_walk"]) for item in result["lines"]] == [
        ("200", True),
        ("100", False),
    ]


def test_s6_only_line_beyond_1_km_appears(tmp_path):
    trip = [(-1500, 0), (21500, 23000)]
    result = find(tmp_path, line("100", (trip, DAY)), to=20000)
    [found] = result["lines"]
    assert result["walk_limit_m"] is None
    assert found["long_walk"] is True
    assert found["board"]["walk_m"] == metres(1500)
    assert found["alight"]["walk_m"] == metres(1500)


def test_s7_beyond_1_km_only_the_shortest_walk_appears(tmp_path):
    # Walks: 2500 against 3000. With the bus, 4 x 2500 + 30000 = 40000 is more than
    # 4 x 3000 + 23000 = 35000, but beyond 1 km only the walks count.
    less_walk = line("100", ([(-1250, 0), (21250, 30000)], DAY))
    less_bus = line("200", ([(-1500, 0), (21500, 23000)], DAY))
    result = find(tmp_path, less_bus, less_walk, to=20000)
    assert (names(result), result["walk_limit_m"]) == (["100"], None)


def test_s8_no_bus_when_walking_directly_is_shorter(tmp_path):
    # 200 + 200 = 400 m of walking to the stops, for points 300 m apart.
    trip = [(-200, 0), (500, 700)]
    assert find(tmp_path, line("100", (trip, DAY)), to=300)["lines"] == []


def test_s9_smallest_sum_comes_first(tmp_path):
    # 4 x 250 + 4000 = 5000, against 4 x 0 + 6000 = 6000.
    second = line("10", ([(0, 0), (3000, 6000)], DAY))
    first = line("90", ([(-250, 0), (3000, 4000)], DAY), type="brt")
    assert names(find(tmp_path, second, first, to=3000)) == ["90 · BRT", "10"]


@pytest.mark.parametrize("reverse", [False, True])
def test_s10_same_name_appears_once_with_its_best_option(tmp_path, reverse):
    name = {"number": "415", "service": "Noturno"}
    better = line("SN415", ([(0, 0), (5000, 5000)], DAY), **name)
    worse = line("X", ([(0, 0), (5000, 6000)], DAY), direction=1, **name)
    lines = [worse, better] if reverse else [better, worse]
    [found] = find(tmp_path, *lines)["lines"]
    assert (found["name"], found["bus_m"]) == ("415 · Noturno", metres(5000))


def test_s11_line_out_of_the_search_is_listed_if_it_passes_both_points(tmp_path):
    result = find(
        tmp_path,
        line("100", (TRIP, DAY)),
        line("900", path=[100, 4900], status="path_changed", type="frescao"),
        line("901", path=[100, 2000], status="path_changed"),
    )
    assert names(result) == ["100"]
    assert result["unchecked_lines"] == ["900 · Executivo"]


# Time

ABSENT = None
PLAIN, NEAR_START, NEAR_END = (False, False), (True, False), (False, True)


def warnings(folder, time, *lists):
    lines = find(folder, line("100", *lists), time=time)["lines"]
    if not lines:
        return ABSENT
    [found] = lines
    return found["near_start"], found["near_end"]


@pytest.mark.parametrize(
    ("window", "time", "expected"),
    [
        # T1
        (("04:00", "21:26"), "03:59", ABSENT),
        (("04:00", "21:26"), "04:00", NEAR_START),
        (("04:00", "21:26"), "04:59", NEAR_START),
        (("04:00", "21:26"), "05:00", PLAIN),
        (("04:00", "21:26"), "20:26", PLAIN),
        (("04:00", "21:26"), "20:27", NEAR_END),
        (("04:00", "21:26"), "21:26", NEAR_END),
        (("04:00", "21:26"), "21:27", ABSENT),
        # T2
        (("04:06", "00:14"), "12:00", PLAIN),
        (("04:06", "00:14"), "23:50", NEAR_END),
        (("04:06", "00:14"), "00:14", NEAR_END),
        (("04:06", "00:14"), "00:15", ABSENT),
        (("04:06", "00:14"), "02:00", ABSENT),
        # T3
        (("00:00", "24:00"), "00:00", PLAIN),
        (("00:00", "24:00"), "03:00", PLAIN),
        (("00:00", "24:00"), "23:59", PLAIN),
        # T4
        (("16:00", "16:00"), "14:59", ABSENT),
        (("16:00", "16:00"), "15:00", PLAIN),
        (("16:00", "16:00"), "16:00", PLAIN),
        (("16:00", "16:00"), "16:01", ABSENT),
    ],
)
def test_t1_to_t4_one_window(tmp_path, window, time, expected):
    assert warnings(tmp_path, time, (TRIP, window)) == expected


EVENING, NIGHT = ("04:18", "23:59"), ("23:59", "04:10")


@pytest.mark.parametrize("time", ["23:30", "02:00", "04:12"])
def test_t5_lists_that_both_serve_the_trip_are_joined(tmp_path, time):
    assert warnings(tmp_path, time, (TRIP, EVENING), (TRIP, NIGHT)) == PLAIN


@pytest.mark.parametrize(("time", "expected"), [("23:30", NEAR_END), ("02:00", ABSENT)])
def test_t6_list_that_does_not_serve_the_trip_does_not_count(tmp_path, time, expected):
    # The night list goes the other way: its last stop is 7000 m from the destination.
    away = [(0, 0), (-2000, 2000)]
    assert warnings(tmp_path, time, (TRIP, EVENING), (away, NIGHT)) == expected


@pytest.mark.parametrize(
    ("time", "stop", "window", "expected"),
    [("23:30", "Stop 0", EVENING, NEAR_END), ("02:00", "Stop -700", NIGHT, PLAIN)],
)
def test_t7_lists_with_different_boarding_stops_are_not_joined(
    tmp_path, time, stop, window, expected
):
    # At 02:00 the night list started 121 min ago and ends in 130 min: no warning.
    other_stop = [(-700, 0), (5000, 5700)]
    lists = [(TRIP, EVENING), (other_stop, NIGHT)]
    [found] = find(tmp_path, line("100", *lists), time=time)["lines"]
    assert found["board"]["stop"] == stop
    assert found["departures"] == {"start": window[0], "end": window[1]}
    assert (found["near_start"], found["near_end"]) == expected


# Extra cases: combinations of rules, worked out by hand


NEAR_TRIP = [(-350, 0), (5000, 8000)]
FAR_TRIP = [(500, 0), (5000, 5000)]


@pytest.mark.parametrize(
    "lines",
    [
        [line("100", ([(-350, 0), (500, 3000), (5000, 8000)], DAY))],
        [
            line("A", (NEAR_TRIP, DAY), number="100"),
            line("B", (FAR_TRIP, DAY), number="100"),
        ],
    ],
    ids=["two stops of one line", "two codes with one name"],
)
def test_smaller_sum_wins_even_with_a_walk_over_400_m(tmp_path, lines):
    # Rule 1: 4 x 500 + 5000 = 7000 wins over 4 x 350 + 8000 = 9400.
    [found] = find(tmp_path, *lines)["lines"]
    assert found["board"] == {"stop": "Stop 500", "walk_m": metres(500)}
    assert (found["bus_m"], found["long_walk"]) == (metres(5000), True)


def test_near_option_that_is_not_running_does_not_hide_the_far_one(tmp_path):
    # Rules 1 and 3: at 12:00 both options 100 m away have stopped, one of them with the
    # same name as the line that runs 700 m away.
    stopped = ([(-100, 0), (5000, 5100)], ("04:00", "10:00"))
    result = find(
        tmp_path,
        line("100", stopped),
        line("A", stopped, number="200"),
        line("B", ([(-700, 0), (5000, 5700)], DAY), number="200"),
        time="12:00",
    )
    [found] = result["lines"]
    assert (found["name"], found["long_walk"]) == ("200", True)
    assert found["board"]["stop"] == "Stop -700"


@pytest.mark.parametrize(
    ("second_start", "time", "expected"),
    [
        # Rule 6: 09:00 to 11:00 is a 120 min gap, so there are two separate windows.
        ("11:00", "08:30", NEAR_END),
        ("11:00", "10:00", ABSENT),
        ("11:00", "11:30", NEAR_START),
        # 09:00 to 10:00 is exactly 60 min, so they are one window, 05:00 to 20:00.
        ("10:00", "08:30", PLAIN),
        ("10:00", "09:30", PLAIN),
    ],
)
def test_only_gaps_up_to_60_min_are_joined(tmp_path, second_start, time, expected):
    first, second = ("05:00", "09:00"), (second_start, "20:00")
    assert warnings(tmp_path, time, (TRIP, first), (TRIP, second)) == expected


@pytest.mark.parametrize(
    ("time", "expected"),
    [("23:10", ABSENT), ("23:30", PLAIN), ("00:20", PLAIN), ("00:21", ABSENT)],
)
def test_isolated_departure_after_midnight(tmp_path, time, expected):
    # Rule 5: 60 min before 00:20 is 23:20 of the previous day.
    assert warnings(tmp_path, time, (TRIP, ("00:20", "00:20"))) == expected


@pytest.mark.parametrize(
    ("time", "stop"), [("12:00", "Stop -300"), ("23:00", "Stop 0")]
)
def test_boarding_stop_comes_from_the_list_running_now(tmp_path, time, stop):
    # Rule 6: the windows are 120 and 180 min apart, so they are not joined. By day the
    # bus does not call at Stop 0, although it would be the better stop.
    day = ([(-300, 0), (5000, 5300)], ("05:00", "20:00"))
    night = ([(0, 0), (5000, 5000)], ("22:00", "02:00"))
    [found] = find(tmp_path, line("100", day, night), time=time)["lines"]
    assert found["board"]["stop"] == stop


def test_unchecked_line_must_pass_both_points_in_one_direction(tmp_path):
    # Rule 11: one direction ends 3000 m before the destination and the other starts
    # 3000 m after the origin, so no single direction passes both.
    result = find(
        tmp_path,
        line("100", (TRIP, DAY)),
        line("900", path=[0, 2000], status="new"),
        line("900", path=[5000, 3000], status="new", direction=1),
    )
    assert result["unchecked_lines"] == []


@pytest.mark.parametrize(
    ("walk", "limit", "path_away", "unchecked"),
    [
        (100, 1000, 700, ["900"]),
        (1500, None, 700, ["900"]),
        (1500, None, 1100, []),
    ],
)
def test_unchecked_lines_always_use_1_km(tmp_path, walk, limit, path_away, unchecked):
    # Rule 11: 700 m from both points is within 1 km and 1100 m is not, however far the
    # stops of the line found are.
    result = find(
        tmp_path,
        line("100", ([(-walk, 0), (5000, 5000 + walk)], DAY)),
        line("900", path=[path_away, 5000 - path_away], status="not_compared"),
    )
    assert (result["walk_limit_m"], result["unchecked_lines"]) == (limit, unchecked)


# Real network, through the HTTP interface

SAENS_PENA = (-22.92452, -43.23257)
CARIOCA = (-22.90741, -43.17834)
CANDELARIA = (-22.90085, -43.17779)
CENTRAL = (-22.90355, -43.19142)
NITEROI = (-22.89396, -43.12406)
TREZE_DE_MAIO = (-22.90899, -43.17668)
A_TUESDAY = "2026-12-29"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as client:
        yield client


def post(client, origin, destination, time):
    points = {"origin": origin, "destination": destination}
    body = {key: {"lat": lat, "lon": lon} for key, (lat, lon) in points.items()}
    return client.post("/search", json=body | {"date": A_TUESDAY, "time": time})


def found_lines(client, origin, destination, time):
    response = post(client, origin, destination, time)
    assert response.status_code == 200
    return {item["name"]: item for item in response.json()["lines"]}


@pytest.mark.parametrize(
    ("destination", "name"),
    [(CARIOCA, "415"), (CANDELARIA, "220"), (TREZE_DE_MAIO, "229")],
    ids=["R1", "R2", "R3"],
)
def test_r1_to_r3_known_direct_lines(client, destination, name):
    assert name in found_lines(client, SAENS_PENA, destination, "10:00")


def test_r4_way_back_has_the_right_headsign(client):
    lines = found_lines(client, CANDELARIA, SAENS_PENA, "10:00")
    assert "usina" in lines["220"]["destination"].lower()


def test_r5_night_line_replaces_the_day_line(client):
    lines = found_lines(client, SAENS_PENA, CENTRAL, "23:30")
    assert "415 · Noturno" in lines
    assert "220" not in lines


def test_r6_night_line_after_midnight(client):
    assert "415 · Noturno" in found_lines(client, SAENS_PENA, CENTRAL, "00:30")


def test_r7_no_night_line_at_noon(client):
    assert "415 · Noturno" not in found_lines(client, SAENS_PENA, CENTRAL, "12:00")


def test_r8_origin_outside_the_city_is_refused(client):
    response = post(client, NITEROI, CENTRAL, "10:00")
    assert response.status_code == 422
    detail = response.json()["detail"].lower()
    assert "origem" in detail
    assert "destino" not in detail
    assert "22.89" not in detail
    assert "43.12" not in detail


def test_p1_location_is_never_logged(client, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    origin, destination = (-22.92431, -43.23243), (-22.90743, -43.17831)
    outside = (-22.89423, -43.12412)
    statuses = [
        post(client, origin, destination, "10:00").status_code,
        post(client, outside, destination, "10:00").status_code,
        post(client, origin, destination, "25:99").status_code,
    ]
    assert statuses == [200, 422, 422]
    printed = capsys.readouterr()
    logged = caplog.text + printed.out + printed.err
    # Three decimals, so that rounded coordinates are caught too.
    for value in (*origin, *destination, *outside):
        assert f"{abs(value):.3f}" not in logged


# Case 8: coordinates of the boarding and alighting stops, as published in stops.csv


def position(x):
    lat, lon = place(x)
    return {"lat": lat, "lon": lon}


def test_case_8_coordinates_are_those_of_the_named_stops(tmp_path):
    # Four stops, none at the origin (0) or destination (5000); the middle two win:
    # 4 x (200 + 300) + 4500 = 6500, against 4 x (600 + 300) + 5300 = 8900,
    # 4 x (200 + 400) + 5200 = 7600 and 4 x (600 + 400) + 6000 = 10000.
    trip = [(-600, 0), (200, 800), (4700, 5300), (5400, 6000)]
    result = find(tmp_path, line("100", (trip, DAY)))
    [found] = json.loads(json.dumps(result))["lines"]
    assert found["board"]["stop"] == "Stop 200"
    assert found["alight"]["stop"] == "Stop 4700"
    assert found["board_at"] == position(200)
    assert found["alight_at"] == position(4700)


@pytest.mark.parametrize(
    ("time", "board", "alight"), [("12:00", -300, 4800), ("23:00", 100, 5200)]
)
def test_case_8_coordinates_follow_the_list_running_now(tmp_path, time, board, alight):
    # The windows are 120 and 180 min apart, so they are not joined (rule 6). The way
    # back has other stops and does not serve the trip.
    day = ([(-300, 0), (4800, 5100)], ("05:00", "20:00"))
    night = ([(100, 0), (5200, 5100)], ("22:00", "02:00"))
    way_back = line("100", ([(5050, 0), (-50, 5100)], DAY), direction=1)
    [found] = find(tmp_path, way_back, line("100", day, night), time=time)["lines"]
    assert found["board"]["stop"] == f"Stop {board}"
    assert found["alight"]["stop"] == f"Stop {alight}"
    assert found["board_at"] == position(board)
    assert found["alight_at"] == position(alight)


def test_case_8_coordinates_reach_the_http_answer(client):
    # The names of both stops of line 229 are unique, so each gives one published row.
    published = Path(__file__).parents[1] / "published"
    with (published / "stops.csv").open(newline="", encoding="utf-8") as file:
        stops = list(csv.DictReader(file))
    found = found_lines(client, SAENS_PENA, TREZE_DE_MAIO, "10:00")["229"]
    for end in ("board", "alight"):
        [stop] = [row for row in stops if row["name"] == found[end]["stop"]]
        expected = {"lat": float(stop["lat"]), "lon": float(stop["lon"])}
        assert found[f"{end}_at"] == expected


# Route: the stretch of the line's path between the two stops


def assert_route(found, *corners):
    """Check that the route runs through these positions on the street, in this order.

    With the ends, the extremes and the length all right, there is no room left for a
    detour or a step back.
    """
    points = [TO_METRES.transform(lon, lat) for lat, lon in found["route"]]
    street = [east - EAST for east, _ in points]
    legs = [abs(b - a) for a, b in pairwise(corners)]
    length = sum(abs(b - a) for a, b in pairwise(street))
    assert all(north == pytest.approx(NORTH, abs=5) for _, north in points)
    assert street[0] == pytest.approx(corners[0], abs=15)
    assert street[-1] == pytest.approx(corners[-1], abs=15)
    assert min(street) == pytest.approx(min(corners), abs=15)
    assert max(street) == pytest.approx(max(corners), abs=15)
    assert length == pytest.approx(sum(legs), abs=30 * len(legs))


def test_route_goes_from_stop_to_stop_and_no_further(tmp_path):
    # The bus metres (5200) are more than the 4700 m of path between the stops, so
    # measuring them from the boarding stop would overshoot the alighting stop.
    trip = [(-2000, 0), (100, 2100), (4800, 7300), (8000, 10500)]
    path = [-2000, 1000, 3000, 8000]
    result = find(tmp_path, line("100", (trip, DAY), path=path))
    [found] = json.loads(json.dumps(result))["lines"]
    assert (found["board_at"], found["alight_at"]) == (position(100), position(4800))
    assert found["bus_m"] == metres(5200)
    assert_route(found, 100, 4800)
    for pair in found["route"]:
        assert pair == [round(value, 5) for value in pair]


@pytest.mark.parametrize(
    ("trip", "path", "to", "bus_m", "corners"),
    [
        # Way out: 0 is passed at 1000 and 9000 m of the path, 2000 at 3000 and 7000 m.
        (
            [(-1000, 0), (0, 1000), (2000, 3000), (4000, 5000)]
            + [(2000, 7000), (0, 9000), (-1000, 10000)],
            [-1000, 4000, -1000],
            2000,
            2000,
            (0, 2000),
        ),
        # Same path and points, but the bus only calls at 2000 on the way back.
        (
            [(-1000, 0), (0, 1000), (4000, 5000), (2000, 7000), (-1000, 10000)],
            [-1000, 4000, -1000],
            2000,
            6000,
            (0, 4000, 2000),
        ),
        # Way back: 0 is passed at 3000 and 7000 m of the path, -2000 at 1000 and 9000 m.
        (
            [(-3000, 0), (-2000, 1000), (0, 3000), (2000, 5000)]
            + [(0, 7000), (-2000, 9000), (-3000, 10000)],
            [-3000, 2000, -3000],
            -2000,
            2000,
            (0, -2000),
        ),
    ],
    ids=["way out", "past the turn", "way back"],
)
def test_route_uses_the_right_pass_of_a_repeated_street(
    tmp_path, trip, path, to, bus_m, corners
):
    [found] = find(tmp_path, line("100", (trip, DAY), path=path), to=to)["lines"]
    assert (found["board_at"], found["alight_at"]) == (position(0), position(to))
    assert found["bus_m"] == metres(bus_m)
    assert_route(found, *corners)


@pytest.mark.parametrize(
    ("origin", "to", "headsign", "corners"),
    [(0, 5000, "Centro", (100, 4900)), (5000, 0, "Bairro", (4800, 200))],
    ids=["there", "back"],
)
def test_route_follows_the_direction_of_the_trip(
    tmp_path, origin, to, headsign, corners
):
    there = ([(-1000, 0), (100, 1100), (4900, 5900), (6000, 7000)], DAY)
    back = ([(6000, 0), (4800, 1200), (200, 5800), (-1000, 7000)], DAY)
    network = build(
        tmp_path,
        line("100", there, destination="Centro"),
        line("100", back, destination="Bairro", direction=1),
    )
    ends = place(origin), place(to)
    [found] = search(network, *ends, "10:00", WEEKDAYS)["lines"]
    assert found["destination"] == headsign
    assert_route(found, *corners)
