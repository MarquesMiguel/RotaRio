"""Independent tests of the boarding options beyond 1 km, written from the spec.

Written without seeing the code. Expected values are the approved cases (numbers 1 to
10) or sums done by hand.
"""

import csv
import json
from pathlib import Path

import pytest
import shapely
from pyproj import Transformer

from rotario.search import load_network, search

PUBLISHED = Path(__file__).parents[1] / "published"
TO_METRES = Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)
TO_DEGREES = Transformer.from_crs("EPSG:31983", "EPSG:4326", always_xy=True)

# Invented places are (metres east, metres north) of the origin, which is at (0, 0).
# Unless a case says otherwise, every line stops right at the destination, so the total
# walk is the walk to the boarding stop, always less than the 4500 m of walking directly.
EAST, NORTH = TO_METRES.transform(-43.45, -22.90)
DESTINATION = (4500, 0)
DAY = ("04:00", "22:00")


def degrees(east, north):
    lon, lat = TO_DEGREES.transform(east, north)
    return round(lat, 8), round(lon, 8)


def place(point):
    return degrees(EAST + point[0], NORTH + point[1])


def line(code, *trip, bus=7000, window=DAY):
    """Describe a line that calls at these places, `bus` metres from first to last."""
    step = bus / (len(trip) - 1)
    return code, [(point, round(i * step)) for i, point in enumerate(trip)], window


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


def names(result):
    return [item["name"] for item in result["lines"]]


def limits(result):
    return result["walk_limit_m"], result["boarding_radius_m"]


def stop(point, walk):
    return {"stop": f"Stop {point}", "walk_m": pytest.approx(walk, abs=4)}


# Case 1: real network, Fundão to Cocotá


def beside(stop_id, east, north):
    with (PUBLISHED / "stops.csv").open(newline="", encoding="utf-8") as file:
        [row] = [row for row in csv.DictReader(file) if row["stop_id"] == stop_id]
    x, y = TO_METRES.transform(float(row["lon"]), float(row["lat"]))
    return degrees(x + east, y + north)


@pytest.fixture(scope="module")
def city():
    text = (PUBLISHED / "municipality.geojson").read_text(encoding="utf-8")
    [feature] = json.loads(text)["features"]
    outline = shapely.geometry.shape(feature["geometry"])
    land = shapely.transform(outline, TO_METRES.transform, interleaved=False)
    return load_network(PUBLISHED), land


# Stops of 696 and of its night service SN696 on the way to Cocotá. Several stops share
# the names "Teixeira Ribeiro" and "Praça Poeta Manuel Bandeira".
AVENIDA_BRASIL = "3157O00007C0"
COCOTA = "3096O00008C0"


@pytest.mark.parametrize("time", ["00:27", "10:00"])
@pytest.mark.parametrize(
    "origin",
    [beside(AVENIDA_BRASIL, 1500, 56), (-22.8578, -43.2268)],
    ids=["1500 m from the stop", "approved coordinates"],
)
def test_case_1_fundao_to_cocota_boards_on_the_island_first(city, origin, time):
    network, land = city
    result = search(network, origin, beside(COCOTA, 95, 95), time, WEEKDAYS, land)
    assert limits(result) == (None, 2500)
    first, *others = result["lines"]
    assert first["board"]["stop"].startswith("Terminal Aroldo Melodia")
    assert first["crosses_water"] is False
    # It is the closest stop across the water, so it has to be among the options.
    assert {
        item["crosses_water"]
        for item in others
        if item["board"]["stop"] == "Teixeira Ribeiro"
    } == {True}


# Cases 2 to 10: invented places


def test_case_2_boarding_by_land_comes_before_a_shorter_walk_across_water(tmp_path):
    across, by_land = (-1500, 0), (0, 2000)
    result = find(
        tmp_path,
        line("100", across, DESTINATION, bus=6500),
        line("200", by_land, DESTINATION),
        land=land_without(-700, -5000, -600, 5000),
    )
    assert limits(result) == (None, 2500)
    assert [(item["board"], item["crosses_water"]) for item in result["lines"]] == [
        (stop(by_land, 2000), False),
        (stop(across, 1500), True),
    ]


def test_case_3_boarding_stops_go_up_to_2500_m(tmp_path):
    inside = line("100", (0, 2400), DESTINATION)
    outside = line("200", (0, -2600), DESTINATION)
    result = find(tmp_path, outside, inside)
    assert (names(result), limits(result)) == (["100"], (None, 2500))


def test_case_4_stops_250_m_apart_are_one_place(tmp_path):
    near = line("100", (0, 1200), DESTINATION)
    far = line("200", (0, 1450), DESTINATION, bus=6000)
    [found] = find(tmp_path, far, near)["lines"]
    assert (found["name"], found["board"]) == ("100", stop((0, 1200), 1200))
    # It calls at another stop, so it is not one of the lines of this one either.
    assert found["also"] == []


def test_case_5_only_the_first_five_places_appear(tmp_path):
    # The closest two places are 500 m apart: 1200 and 1700 m north, 1300 and 1800 m
    # south. The sixth place has the shortest bus distance, which only breaks ties.
    result = find(
        tmp_path,
        line("600", (0, -1800), DESTINATION, bus=5000),
        line("500", (0, 1700), DESTINATION),
        line("300", (1400, 0), DESTINATION),
        line("100", (0, 1200), DESTINATION),
        line("400", (-1500, 0), DESTINATION),
        line("200", (0, -1300), DESTINATION),
    )
    assert names(result) == ["100", "200", "300", "400", "500"]


def test_case_6_lines_at_the_same_two_stops_are_one_item(tmp_path):
    longer = line("100", (0, 1200), DESTINATION, bus=6000)
    shorter = line("200", (0, 1200), DESTINATION, bus=5000)
    [found] = find(tmp_path, longer, shorter)["lines"]
    assert (found["name"], found["also"]) == ("200", ["100"])
    assert found["bus_m"] == pytest.approx(5000, abs=4)


def test_case_7_a_line_within_1_km_leaves_the_search_unchanged(tmp_path):
    # Water does not matter here, even with 100 m of it on the way to the stop.
    result = find(
        tmp_path,
        line("100", (0, 900), DESTINATION),
        line("200", (0, -1200), DESTINATION),
        land=land_without(-5000, 300, 5000, 400),
    )
    [found] = result["lines"]
    assert (found["name"], limits(result)) == ("100", (1000, None))
    assert (found["crosses_water"], found["also"]) == (False, [])


@pytest.mark.parametrize(
    ("land", "crosses_water"),
    [(None, False), (land_without(-5000, 1000, 5000, 1100), True)],
    ids=["no water", "water on the way"],
)
def test_case_8_without_options_only_the_shortest_walk_appears(
    tmp_path, land, crosses_water
):
    # The other line needs 3200 m of walking, by land and with a shorter bus distance.
    result = find(
        tmp_path,
        line("200", (0, -3200), DESTINATION, bus=6000),
        line("100", (0, 3000), DESTINATION),
        land=land,
    )
    [found] = result["lines"]
    assert limits(result) == (None, None)
    assert (found["name"], found["board"]) == ("100", stop((0, 3000), 3000))
    assert found["crosses_water"] is crosses_water


@pytest.mark.parametrize(("width", "crosses_water"), [(15, False), (25, True)])
def test_case_9_up_to_20_m_outside_the_outline_is_not_water(
    tmp_path, width, crosses_water
):
    land = land_without(-5000, 600, 5000, 600 + width)
    [found] = find(tmp_path, line("100", (0, 1500), DESTINATION), land=land)["lines"]
    assert found["crosses_water"] is crosses_water


def test_case_10_alighting_by_land_beats_a_shorter_walk_across_water(tmp_path):
    # The bus calls right at the origin. The destination is at (4500, 0).
    across, by_land = (4500, 1200), (4500, -1500)
    result = find(
        tmp_path,
        line("100", (0, 0), across, by_land),
        land=land_without(-5000, 500, 10000, 600),
    )
    [found] = result["lines"]
    assert limits(result) == (None, 2500)
    assert found["alight"] == stop(by_land, 1500)
    assert found["crosses_water"] is False


# Extra cases: combinations of rules, worked out by hand


def test_also_has_only_the_lines_that_make_this_trip_now(tmp_path):
    # All five call at the same two stops, but 400 goes the opposite way and 500 only
    # starts at 20:00, ten hours after the search.
    board = (0, 1200)
    result = find(
        tmp_path,
        line("500", board, DESTINATION, bus=5500, window=("20:00", "22:00")),
        line("400", DESTINATION, board, bus=5500),
        line("300", board, DESTINATION, bus=6000),
        line("200", board, DESTINATION, bus=6500),
        line("100", board, DESTINATION, bus=5000),
    )
    [found] = result["lines"]
    assert (found["name"], found["also"]) == ("100", ["200", "300"])


def test_stop_across_water_does_not_hide_the_one_by_land_beside_it(tmp_path):
    # The stops are 361 m apart (300 east, 200 north), so they are one place. The walk
    # by land is 1726 m (300 east, 1700 north) and comes first, although the other is
    # 1500 m. At 600 m north it is 106 m east of the origin, clear of the water, which
    # ends 50 m east. The other walk has 100 m of water.
    across, by_land = (0, 1500), (300, 1700)
    result = find(
        tmp_path,
        line("100", across, DESTINATION),
        line("200", by_land, DESTINATION),
        land=land_without(-100, 600, 50, 700),
    )
    [found] = result["lines"]
    assert (found["name"], found["board"]) == ("200", stop(by_land, 1726))
    assert found["crosses_water"] is False
