"""Independent tests of the hours of the right day, written from the spec only.

Expected values are worked out by hand. In the comments, U is a weekday, S a Saturday
and D a Sunday or holiday, and 25:30 is 01:30 on the next calendar day.
"""

import csv
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from test_search_spec import CARIOCA, SAENS_PENA, TRIP, assert_route, build, line, place

from rotario.api import app
from rotario.days import day_type, days_around
from rotario.hours import update_hours
from rotario.plans import read_plan
from rotario.search import load_network, search

# The day before, the day of the trip and the day after.
MIDWEEK, FRIDAY = ("U", "U", "U"), ("U", "U", "S")
SATURDAY, SUNDAY, MONDAY = ("U", "S", "D"), ("S", "D", "U"), ("D", "U", "U")
HOLIDAY, DAY_AFTER_HOLIDAY = ("U", "D", "U"), ("D", "U", "U")
ABSENT = None


def find(folder, hours, days, time, *lists, more=()):
    """Search from 0 to 5000 m on line 100. Hours are "pattern day start-end" rows."""
    lists = lists or (TRIP,)
    # `build` only writes weekday hours, so its hours file is replaced.
    build(folder, line("100", *[(trip, ("05:00", "06:00")) for trip in lists]), *more)
    rows = [["code", "direction", "pattern", "day", "start", "end"]]
    for pattern, day, window in map(str.split, hours):
        rows.append(["100", "0", pattern, day, *window.split("-")])
    with (folder / "line_hours.csv").open("w", newline="", encoding="utf-8") as file:
        csv.writer(file).writerows(rows)
    result = search(load_network(folder), place(0), place(5000), time, days)
    return result["lines"][0] if result["lines"] else ABSENT


def summary(found):
    """Return "start-end", plus a warning if there is one, or None."""
    if found is ABSENT:
        return ABSENT
    text = "{start}-{end}".format(**found["departures"])
    text += " near start" if found["near_start"] else ""
    return text + (" near end" if found["near_end"] else "")


# Which day's hours count

EACH_DAY = ["1 U 05:00-25:30", "1 S 07:00-24:40", "1 D 08:00-22:00"]


@pytest.mark.parametrize(
    ("days", "time", "expected"),
    [
        (FRIDAY, "23:00", "05:00-01:30"),
        # Early on Saturday, Friday's buses still run: until 01:30, not until 00:40.
        (SATURDAY, "00:41", "05:00-01:30 near end"),
        (SATURDAY, "01:30", "05:00-01:30 near end"),
        (SATURDAY, "01:31", ABSENT),
        (SATURDAY, "07:00", "07:00-00:40 near start"),
        # Early on Sunday, Saturday's buses run until 00:40, not until 01:30.
        (SUNDAY, "00:40", "07:00-00:40 near end"),
        (SUNDAY, "00:41", ABSENT),
        # Sunday stops at 22:00, so nothing is left early on Monday.
        (SUNDAY, "22:01", ABSENT),
        (MONDAY, "00:10", ABSENT),
        (MONDAY, "05:00", "05:00-01:30 near start"),
        # A holiday between two weekdays.
        (HOLIDAY, "01:30", "05:00-01:30 near end"),
        (HOLIDAY, "05:30", ABSENT),
        (DAY_AFTER_HOLIDAY, "01:00", ABSENT),
    ],
)
def test_hours_around_midnight(tmp_path, days, time, expected):
    assert summary(find(tmp_path, EACH_DAY, days, time)) == expected


# Windows joined between two days of different kinds

TOUCH = ["1 U 05:00-24:00", "1 S 00:00-22:00"]
GAP_60 = ["1 U 06:00-25:00", "1 S 02:00-20:00"]
GAP_61 = ["1 U 06:00-25:00", "1 S 02:01-20:00"]
SHORT = ["1 U 20:00-24:30", "1 S 01:00-05:00"]
OVER_24_H = ["1 S 05:00-30:00"]
EXACTLY_24_H = ["1 S 05:00-29:00"]
UNDER_24_H = ["1 S 05:00-28:59"]
ALL_DAY = ["1 U 00:00-24:00", "1 S 00:00-24:00"]


@pytest.mark.parametrize(
    ("hours", "days", "time", "expected"),
    [
        # Friday 05:00 to Saturday 22:00 is 41 h: only the part in the day is shown.
        (TOUCH, FRIDAY, "05:30", "05:00-00:00 near start"),
        (TOUCH, FRIDAY, "23:50", "05:00-00:00"),
        (TOUCH, SATURDAY, "00:10", "00:00-22:00"),
        (TOUCH, SATURDAY, "21:30", "00:00-22:00 near end"),
        # From 01:00 to 02:00 is 60 min: one window, of 38 h, running in the gap too.
        (GAP_60, SATURDAY, "01:30", "00:00-20:00"),
        # 61 min: two windows.
        (GAP_61, SATURDAY, "00:30", "06:00-01:00 near end"),
        (GAP_61, SATURDAY, "01:30", ABSENT),
        (GAP_61, SATURDAY, "02:01", "02:01-20:00 near start"),
        # Friday 20:00 to Saturday 05:00 is 9 h: shown whole on both days.
        (SHORT, FRIDAY, "23:45", "20:00-05:00"),
        (SHORT, SATURDAY, "00:45", "20:00-05:00"),
        # Only on Saturday: 25 h, seen from the day it starts and the day it ends.
        (OVER_24_H, SATURDAY, "12:00", "05:00-00:00"),
        (OVER_24_H, SUNDAY, "03:00", "00:00-06:00"),
        (EXACTLY_24_H, SATURDAY, "12:00", "05:00-00:00"),
        (UNDER_24_H, SATURDAY, "12:00", "05:00-04:59"),
        # The whole day.
        (ALL_DAY, SATURDAY, "00:10", "00:00-24:00"),
        (ALL_DAY, MIDWEEK, "23:59", "00:00-24:00"),
    ],
)
def test_windows_joined_across_days(tmp_path, hours, days, time, expected):
    assert summary(find(tmp_path, hours, days, time)) == expected


@pytest.mark.parametrize(
    ("hours", "days", "time", "appears"),
    [
        # Only on Saturday, at 00:20: shown from 23:20 on Friday.
        ("1 S 00:20-00:20", FRIDAY, "23:19", False),
        ("1 S 00:20-00:20", FRIDAY, "23:20", True),
        ("1 S 00:20-00:20", SATURDAY, "00:20", True),
        ("1 S 00:20-00:20", SATURDAY, "00:21", False),
        ("1 S 00:20-00:20", SATURDAY, "23:30", False),
        # At the end of a weekday, so the last one of the week is early on Saturday.
        ("1 U 24:20-24:20", SATURDAY, "00:20", True),
        ("1 U 24:20-24:20", SATURDAY, "23:30", False),
        ("1 U 24:20-24:20", SUNDAY, "23:30", False),
        ("1 U 24:20-24:20", MONDAY, "00:20", False),
    ],
)
def test_isolated_departure_around_midnight(tmp_path, hours, days, time, appears):
    expected = "00:20-00:20" if appears else ABSENT
    assert summary(find(tmp_path, [hours], days, time)) == expected


@pytest.mark.parametrize(
    ("days", "time", "stop", "corners"),
    [
        (SATURDAY, "10:00", "Stop 0", (0, 5000)),
        # Still Saturday's bus, with Saturday's stops.
        (SUNDAY, "00:30", "Stop 0", (0, 5000)),
        (SUNDAY, "10:00", "Stop -300", (-300, 7000, 5000)),
        # Still Sunday's bus.
        (MONDAY, "00:30", "Stop -300", (-300, 7000, 5000)),
        (MONDAY, "10:00", "Stop 0", (0, 5000)),
    ],
)
def test_sunday_has_its_own_stops_and_path(tmp_path, days, time, stop, corners):
    # The Sunday bus goes on to 7000 and comes back: 7300 + 2000 = 9300 m, as its path.
    sunday_trip = [(-300, 0), (7000, 7300), (5000, 9300)]
    sunday_path = line("100", path=[-300, 7000, 5000], day="D")
    hours = ["1 U 05:00-23:00", "1 S 05:00-25:00", "2 D 07:00-25:00"]
    found = find(tmp_path, hours, days, time, TRIP, sunday_trip, more=[sunday_path])
    assert found["board"]["stop"] == stop
    assert_route(found, *corners)


# Kind of day

HOLIDAYS_2027 = (
    "01-01 01-20 02-08 02-09 03-26 04-21 04-23 05-01 05-27 09-07 10-12 11-02 11-15 "
    "11-20 12-25"
)


def test_kind_of_every_day_of_2027():
    for number in range(365):
        day = date(2027, 1, 1) + timedelta(days=number)
        expected = "UUUUUSD"[day.weekday()]
        if day.strftime("%m-%d") in HOLIDAYS_2027:
            expected = "D"
        assert day_type(day) == expected, day


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        # Christmas is a Friday. The 24th and the 31st keep weekday hours.
        ("2026-12-24", ("U", "U", "D")),
        ("2026-12-25", ("U", "D", "S")),
        ("2026-12-26", ("D", "S", "D")),
        ("2026-12-31", ("U", "U", "D")),
        ("2027-01-01", ("U", "D", "S")),
        # Carnival Monday, between a Sunday and carnival Tuesday; then Ash Wednesday.
        ("2027-02-08", ("D", "D", "D")),
        ("2027-02-10", ("D", "U", "U")),
        # May 1 is a Saturday.
        ("2027-05-01", ("U", "D", "D")),
    ],
)
def test_days_around_holidays(day, expected):
    assert days_around(date.fromisoformat(day)) == expected


# Operating plan


def plan_row(code, way, departures):
    """Write departures in the 06-09 band only, on a route of 10 km."""
    pairs = ["0 0,000"] * 6 + [f"{departures} {departures * 10},000"]
    return " ".join([code, "Exemplo", way, "10.000", *pairs, *["0 0,000"] * 7]) + "\n"


def plan(*tables):
    ways = [("100", "Ida"), ("100", "Volta"), ("200", "Circular")]
    return "Plano Operacional\n" + "".join(
        f"Tabela {number}\n"
        + "".join(plan_row(*way, count) for way, count in zip(ways, counts))
        for number, counts in enumerate(tables, start=1)
    )


# Weekday, Saturday, Sunday and optional holiday, then an extra table.
FOUR = [(9, 8, 7), (6, 5, 4), (3, 2, 1), (11, 12, 13)]
FIVE = [*FOUR, (14, 15, 16)]


@pytest.mark.parametrize("tables", [FOUR, FIVE], ids=["four tables", "extra table"])
@pytest.mark.parametrize(
    ("day", "counts"), [("U", (9, 8, 7)), ("S", (6, 5, 4)), ("D", (3, 2, 1))]
)
def test_plan_of_each_day(tables, day, counts):
    keys = [("100", "0"), ("100", "1"), ("200", "0")]
    expected = {
        key: [0] * 6 + [count] + [0] * 7
        for key, count in zip(keys, counts, strict=True)
    }
    assert read_plan(plan(*tables), day) == expected


@pytest.mark.parametrize("day", ["S", "D"])
def test_plan_with_a_missing_table_is_an_error(day):
    # Line 200 is missing from the last table, so it has three rows.
    text = plan(*FOUR[:3], (11, 12))
    with pytest.raises(ValueError):
        read_plan(text, day)
    assert read_plan(text, "U")[("200", "0")][6] == 7


# June hours corrected with the plan


def minutes(text):
    """Turn "04:00-25:30 ..." into [(240, 1530), ...]."""
    clocks = [window.split("-") for window in text.split()]
    return [tuple(int(c[:2]) * 60 + int(c[3:]) for c in pair) for pair in clocks]


# Each plan has one digit per band: 00-01 to 05-06, then 06-09 to 21-22, then 22-23 and
# 23-24. A 1 is a band with departures.
@pytest.mark.parametrize(
    ("june", "plan_bands", "expected"),
    [
        # Rule 1, after midnight: nothing in 01-02, so it stops at 25:00.
        ("22:00-26:00", "100000 000000 11", "22:00-25:00"),
        # Rule 5, June decides. The night bus keeps its minutes at the end of the day.
        ("23:10-29:30", "111111 000000 01", "23:10-29:30"),
        # June has 00-01 at both ends of the day, so both are kept.
        ("00:10-00:40 05:00-24:20", "100001 111111 11", "00:10-00:40 05:00-24:20"),
        # The exception: nothing in 02-03, buses from 03-04 to 06-09, so 27:20 is the
        # first bus of the day, 03:20. The 10 min from 03:50 to 04:00 are joined.
        ("05:00-22:00 27:20-27:50", "000111 111111 00", "03:20-22:00"),
        # Rule 5, June does not decide. 04-05 leads to 06-09, so it is the start.
        ("05:00-22:00", "000011 111111 00", "04:00-22:00"),
        # 00-01 does not lead to 06-09 (nothing in 01-02), so it is the end. June stops
        # at 23:30, and the 30 min until 24:00 are joined.
        ("05:00-23:30", "100001 111111 11", "05:00-25:00"),
        # 02-03 to 04-05 are the start and 00-01 is the end. From 22:00 to 23:00 it is
        # 60 min, so they are joined.
        ("05:00-22:00", "101111 111111 01", "02:00-25:00"),
        # Buses all night, and June went past midnight: 01-02 to 04-05 are the end,
        # 25:00-29:00, joined to 24:30. June has 05-06 at the start.
        ("05:00-24:30", "111111 111111 11", "05:00-29:00"),
        # A night bus that now goes on until 06:00: nothing in 06-09, so it is the end.
        ("23:00-28:00", "111111 000000 01", "23:00-30:00"),
        # No June hours at all, and only 00-01 in the plan: the end.
        ("", "100000 000000 00", "24:00-25:00"),
    ],
)
def test_early_hours_go_to_the_right_end_of_the_day(june, plan_bands, expected):
    departures = [int(digit) for digit in plan_bands.replace(" ", "")]
    assert update_hours(minutes(june), departures) == minutes(expected)


# HTTP interface


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as client:
        yield client


def post(client, **when):
    ends = {"origin": SAENS_PENA, "destination": CARIOCA}
    body = {key: {"lat": lat, "lon": lon} for key, (lat, lon) in ends.items()}
    return client.post("/search", json=body | when)


@pytest.mark.parametrize(
    ("day", "time", "hours", "is_holiday", "night_of"),
    [
        ("2026-12-29", "00:30", "dia útil", False, ""),
        # Saturday after Christmas: its night buses kept Sunday hours, until 06:00.
        ("2026-12-26", "05:59", "sábado", False, "domingo"),
        ("2026-12-26", "06:00", "sábado", False, ""),
        ("2026-12-27", "00:30", "domingo", False, "sábado"),
        ("2027-01-01", "00:30", "domingo", True, "dia útil"),
        # Carnival Tuesday, after another holiday.
        ("2027-02-09", "00:30", "domingo", True, ""),
    ],
)
def test_answer_says_which_hours_are_in_use(
    client, day, time, hours, is_holiday, night_of
):
    answer = post(client, date=day, time=time).json()["day"]
    assert (answer["hours"], answer["night_of"]) == (hours, night_of)
    assert bool(answer["holiday"]) is is_holiday
    assert answer["optional"] is False


def test_optional_holiday_keeps_weekday_hours(client):
    answer = post(client, date="2026-12-24", time="10:00").json()["day"]
    assert (answer["hours"], answer["optional"]) == ("dia útil", True)


@pytest.mark.parametrize(
    "when", [{}, {"date": "2026-02-30"}, {"date": "29/12/2026"}, {"date": "hoje"}]
)
def test_bad_date_is_refused_without_repeating_what_was_sent(client, when):
    response = post(client, time="10:00", **when)
    assert response.status_code == 422
    for value in (*SAENS_PENA, *CARIOCA):
        assert f"{abs(value):.3f}" not in response.text
    for value in when.values():
        assert value not in response.text
