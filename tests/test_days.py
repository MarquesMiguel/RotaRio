"""Hours of the right kind of day: the cases approved by the maintainer.

Expected values were read by hand in these files:
P1, SMTR operating plan from 2026-12-18:
https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026/12/SPPO-Plano-Operacional-Dezembro-a-partir-do_261218_185317.pdf
G, SMTR GTFS of 2026-06-10, which also gives the holidays the hours of a Sunday.
"""

import geopandas as gpd
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from rotario.api import app
from rotario.days import day_type
from rotario.hours import update_hours
from rotario.plans import read_plan
from rotario.published import METRIC_CRS, PUBLISHED
from rotario.search import load_network


def ask(code, direction, date, time):
    """Search from the first to the last stop of a line, and return the whole answer."""
    stops = pd.read_csv(PUBLISHED / "stops.csv").set_index("stop_id")[["lat", "lon"]]
    trip = pd.read_csv(PUBLISHED / "line_stops.csv", dtype={"code": str})
    trip = trip.query("code == @code and direction == @direction and pattern == 1")
    trip = trip.sort_values("sequence")["stop_id"]
    # A circular line ends where it starts: get off halfway.
    last = trip.iloc[len(trip) // 2 if code in ("010", "844") else -1]
    origin, destination = (stops.loc[stop].to_dict() for stop in (trip.iloc[0], last))
    body = {"origin": origin, "destination": destination, "date": date, "time": time}
    response = TestClient(app).post("/search", json=body)
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("code", "direction", "name", "date", "time", "appears"),
    [
        # P1, Sunday: no departures in 03-04, one in 04-05.
        ("908", 0, "908", "2026-12-27", "03:17", False),
        ("908", 0, "908", "2026-12-27", "04:10", True),
        # P1, Saturday: one departure in 03-04, in the night from Saturday to Sunday.
        ("SN908", 0, "908 · Noturno", "2026-12-27", "03:17", True),
        # P1, weekday: one departure in 03-04.
        ("908", 0, "908", "2026-12-28", "03:17", True),
        # P1, Saturday: one departure in 00-01, and G has it until 00:35.
        ("623", 1, "623", "2026-12-27", "00:30", True),
        # P1, Sunday: none in 00-01.
        ("623", 1, "623", "2026-12-28", "00:30", False),
        # P1: 4 departures in 09-12 on Saturday, none on Sunday.
        ("010", 0, "010", "2027-01-02", "10:00", True),
        ("010", 0, "010", "2026-12-27", "10:00", False),
        # P1: 5 departures in 12-15 on weekdays, none on Saturday.
        ("844", 0, "844", "2026-12-28", "14:00", True),
        ("844", 0, "844", "2027-01-02", "14:00", False),
        # G: 2027-01-01, a Friday, has the hours of a Sunday.
        ("010", 0, "010", "2027-01-01", "10:00", False),
        # P1: none in 00-01 on Sunday, one on weekdays. The day before is what counts.
        ("845", 1, "845", "2027-01-02", "00:20", False),
        ("845", 1, "845", "2027-01-09", "00:20", True),
        # G: weekdays only, from 06:20 to 09:00.
        ("2110", 0, "2110 · Executivo", "2026-12-28", "08:00", True),
        ("2110", 0, "2110 · Executivo", "2027-01-02", "08:00", False),
        # G: until 00:51 on Friday night and 23:31 on Saturday night.
        ("50", 0, "50 · BRT", "2027-01-09", "00:30", True),
        ("50", 0, "50 · BRT", "2026-12-27", "00:30", False),
    ],
    ids=[
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7a",
        "7b",
        "8a",
        "8b",
        "9",
        "10a",
        "10b",
        "11a",
        "11b",
        "12a",
        "12b",
    ],
)
def test_approved_cases(code, direction, name, date, time, appears):
    found = ask(code, direction, date, time)["lines"]
    assert (name in [line["name"] for line in found]) == appears


def test_sunday_path_is_only_for_the_stops_of_a_sunday():
    # In SMTR's layer, 2335 and 2338 have other paths on Sundays, almost as long as the
    # usual ones. In G, some of their stop lists only run on Sundays.
    layer = gpd.read_file(PUBLISHED / "lines.geojson").to_crs(METRIC_CRS)
    sunday = list(layer[layer["day"] == "D"].geometry)
    lists = [
        stops
        for service in load_network(PUBLISHED).services
        if service.name.startswith(("2335", "2338"))
        for stops in service.stop_lists
    ]
    assert len(lists) == 10
    for stops in lists:
        on_sunday_path = any(stops.path.equals(path) for path in sunday)
        assert on_sunday_path == (set(stops.windows) == {"D"})


def test_answer_says_which_hours_it_uses():
    def day(date, time="10:00"):
        return ask("908", 0, date, time)["day"]

    plain = {"holiday": "", "optional": False, "night_of": ""}
    assert day("2026-12-28") == {"hours": "dia útil"} | plain
    assert day("2027-01-02") == {"hours": "sábado"} | plain
    assert day("2026-12-27") == {"hours": "domingo"} | plain
    # G: a holiday. Before 6:00, buses of the night before are still running.
    new_year = {"hours": "domingo", "holiday": "Confraternização Universal"}
    assert day("2027-01-01") == plain | new_year
    assert day("2026-12-28", "03:17") == plain | {
        "hours": "dia útil",
        "night_of": "domingo",
    }
    # Decreto Rio 59.103, 2026-12-17, as reported by Diário do Rio on 2026-12-18.
    assert day("2026-12-31") == plain | {"hours": "dia útil", "optional": True}


def test_holidays_have_the_hours_of_a_sunday():
    # G, calendar_dates.txt: these holidays are in the Sunday service, on any weekday.
    for date in ["2026-12-25", "2027-01-01", "2027-11-15"]:
        assert day_type(pd.Timestamp(date).date()) == "D"
    # G has no 2026-12-24 there: it is an ordinary Thursday.
    assert day_type(pd.Timestamp("2026-12-24").date()) == "U"


# Real rows of line 908 in P1, one of each table, in their order.
L908 = (
    # Weekday
    "908 Internorte Ida 24.856 0 0,000 0 0,000 0 0,000 1 24,856 12 298,272 "
    "10 248,560 22 546,832 23 571,688 22 546,832 36 894,816 24 596,544 4 99,424 0 0,000 0 0,000\n"
    # Saturday
    "908 Internorte Ida 24.856 0 0,000 0 0,000 0 0,000 0 0,000 2 49,712 "
    "3 74,568 17 422,552 23 571,688 19 472,264 15 372,840 11 273,416 2 49,712 1 24,856 0 0,000\n"
    # Sunday
    "908 Internorte Ida 24.856 0 0,000 0 0,000 0 0,000 0 0,000 1 24,856 "
    "1 24,856 7 173,992 8 198,848 7 173,992 6 149,136 7 173,992 2 49,712 1 24,856 0 0,000\n"
    # Optional holiday
    "908 Internorte Ida 24.856 0 0,000 0 0,000 0 0,000 1 24,856 7 173,992 "
    "6 149,136 14 347,984 14 347,984 14 347,984 22 546,832 15 372,840 2 49,712 0 0,000 0 0,000\n"
)


def test_plan_tables_are_read_in_order():
    # The first number of each pair, read by hand.
    counts = {
        "U": [0, 0, 0, 1, 12, 10, 22, 23, 22, 36, 24, 4, 0, 0],
        "S": [0, 0, 0, 0, 2, 3, 17, 23, 19, 15, 11, 2, 1, 0],
        "D": [0, 0, 0, 0, 1, 1, 7, 8, 7, 6, 7, 2, 1, 0],
    }
    for day, expected in counts.items():
        assert read_plan(L908, day) == {("908", "0"): expected}


@pytest.mark.parametrize(
    ("june", "bands", "expected"),
    [
        # A departure in 00-01 goes on from the night before: until 25:00.
        ([(300, 1380)], [0, *range(5, 14)], [(300, 1500)]),
        # One in 03-04 comes before those of the morning.
        ([(240, 1320)], range(3, 12), [(180, 1320)]),
        # June tells that the departures in 03-04 are the last of the night.
        ([(1380, 1680)], [0, 1, 2, 3, 13], [(1380, 1680)]),
        # June 27:20-28:40, with no bus in 02-03 any more: 03:20-04:40, joined to 05:00.
        ([(300, 1320), (1640, 1720)], range(3, 12), [(200, 1320)]),
    ],
    ids=["end of the day", "start of the day", "night line", "broken night"],
)
def test_early_departures_go_to_the_right_end_of_the_day(june, bands, expected):
    departures = [int(band in bands) for band in range(14)]
    assert update_hours(june, departures) == expected
