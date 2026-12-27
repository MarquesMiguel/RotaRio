"""Service hours corrected with the operating plans, tested from the spec only.

Expected values are the approved cases (H and F numbers) or worked out by hand. Sources:
P1, SMTR operating plan from 2026-12-18:
https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026/12/SPPO-Plano-Operacional-Dezembro-a-partir-do_261218_185317.pdf
P2, Sistema Rio plan from 2026-08-30:
https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026/10/SISTEMA-RIO-Lote-A2-GTU-Lote-B2-TUSE-A-partir-do-dia-30-de-Agosto-de-2026-Retificado.pdf
"""

import geopandas as gpd
import pandas as pd
import pytest

from rotario.hours import update_hours
from rotario.plans import read_plan
from rotario.published import PUBLISHED
from rotario.search import load_network, search


def read(name):
    return pd.read_csv(PUBLISHED / name, dtype=str, keep_default_na=False)


# Published files


@pytest.mark.parametrize(
    ("code", "direction", "expected"),
    [
        # June: all day. No departures from 22:00 to 04:00.
        ("634", "0", [["04:00", "22:00"]]),
        # June: 04:00-21:49. Departures until the 00-01 band.
        ("302", "0", [["04:00", "25:00"]]),
        # June: 05:00-22:00. Departures also in 04-05, 22-23 and 23-24.
        ("117", "1", [["04:00", "24:00"]]),
        # As in June.
        ("229", "0", [["05:00", "21:00"]]),
        # June: 03:40-22:20. No departures in 09-12 nor after 18:00.
        ("SR388", "0", [["03:40", "09:00"], ["12:00", "18:00"]]),
        # June: 06:00-20:40. One departure in 05-06.
        ("006", "0", [["05:00", "20:40"]]),
        # June: 04:00-00:00. Departures also in 03-04 and 00-01.
        ("807", "1", [["03:00", "25:00"]]),
    ],
    ids=["H1", "H2", "H3", "H4", "H5", "H6", "H7"],
)
def test_h1_to_h7_hours_follow_the_plan(code, direction, expected):
    # After midnight the hours go on past 24:00, as in the GTFS.
    # Sources: P1, and P2 for 807. Minutes read by hand in the June GTFS.
    hours = read("line_hours.csv")
    hours = hours[(hours["code"] == code) & (hours["direction"] == direction)]
    hours = hours[hours["day"] == "U"]
    assert sorted(hours[["start", "end"]].to_numpy().tolist()) == expected


def test_h9_line_that_is_not_in_the_plan_is_unchecked():
    # Source: P1 has no line 635.
    assert "635" not in set(read("line_stops.csv")["code"])
    assert "635" not in set(read("line_hours.csv")["code"])

    # Both ends of its own path on the map are 0 m away from the path.
    paths = gpd.read_file(PUBLISHED / "lines.geojson").query("code == '635'")
    path = paths[paths["direction"].astype(str) == "0"].geometry.item()
    (start_lon, start_lat), (end_lon, end_lat) = path.coords[0], path.coords[-1]
    network = load_network(PUBLISHED)
    ends = (start_lat, start_lon), (end_lat, end_lon)
    result = search(network, *ends, "10:00", ("U", "U", "U"))
    assert "635" in result["unchecked_lines"]


# Reading a plan

HEADING = """\
Plano Operacional do SPPO - Dezembro de 2026
Dias Úteis
Linha Consórcio Sentido Extensão (m) 00-01 01-02 02-03 03-04 04-05 05-06 06-09 09-12
"""
# Real rows, from P1 and P2.
SR388 = (
    "SR388 Santa Cruz Ida 69.561 0 0,000 0 0,000 0 0,000 1 69,561 2 139,122 2 139,122 "
    "5 347,805 0 0,000 1 69,561 4 278,244 0 0,000 0 0,000 0 0,000 0 0,000\n"
)
L807 = (
    "807 A2 - GTU Volta 15.674 1 15,674 0 0,000 0 0,000 1 15,674 2 31,348 2 31,348 "
    "9 141,066 8 125,392 8 125,392 8 125,392 10 156,740 3 47,022 2 31,348 2 31,348\n"
)
# Invented Saturday numbers: one departure, in 06-09.
SATURDAY = (
    "Sábado\n"
    "SR388 Santa Cruz Ida 69.561 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 "
    "1 69,561 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000\n"
    "807 A2 - GTU Volta 15.674 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 "
    "1 15,674 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000 0 0,000\n"
)


def test_plan_gives_the_weekday_departures():
    # Read by hand in the rows above: the first number of each pair.
    assert read_plan(HEADING + SR388 + L807 + SATURDAY) == {
        ("SR388", "0"): [0, 0, 0, 1, 2, 2, 5, 0, 1, 4, 0, 0, 0, 0],
        ("807", "1"): [1, 0, 0, 1, 2, 2, 9, 8, 8, 8, 10, 3, 2, 2],
    }


def test_f1_departures_that_do_not_match_the_kilometres_are_an_error():
    # 4 x 69.561 = 278.244 km, not the 347.805 km printed for 5 departures.
    wrong = SR388.replace("5 347,805", "4 347,805")
    with pytest.raises(ValueError):
        read_plan(HEADING + L807 + wrong)


def test_f2_text_without_plan_rows_is_an_error():
    with pytest.raises(ValueError):
        read_plan(HEADING)


# Correcting the June hours

BANDS = [
    "00-01",
    "01-02",
    "02-03",
    "03-04",
    "04-05",
    "05-06",
    "06-09",
    "09-12",
    "12-15",
    "15-18",
    "18-21",
    "21-22",
    "22-23",
    "23-24",
]


def departures(first, last, without=()):
    """One departure in each band from first to last, going past midnight if needed."""
    start = BANDS.index(first)
    count = (BANDS.index(last) - start) % len(BANDS) + 1
    served = {BANDS[(start + step) % len(BANDS)] for step in range(count)}
    return [int(band in served - set(without)) for band in BANDS]


def windows(text):
    """Turn "04:00-21:49 ..." into [(240, 1309), ...]."""

    def minutes(clock):
        hour, minute = clock.split(":")
        return int(hour) * 60 + int(minute)

    pairs = [window.split("-") for window in text.split()]
    return [(minutes(start), minutes(end)) for start, end in pairs]


@pytest.mark.parametrize(
    ("june", "plan", "expected"),
    [
        # Rule 2: June's minutes are kept on both sides of midnight.
        ("04:06-24:14", departures("04-05", "00-01"), "04:06-24:14"),
        # Rule 1: nothing in 23-24 nor 00-01, so it stops when 22-23 ends.
        ("04:06-24:14", departures("04-05", "22-23"), "04:06-23:00"),
        # Rule 3: June ends exactly when 21-22 starts, so the whole band is used.
        ("05:00-21:00", departures("05-06", "21-22"), "05:00-22:00"),
        # Rule 4: with nothing in 21-22, the gap from 21:00 to 22:00 is 60 min: joined.
        (
            "05:00-21:00 22:00-24:00",
            departures("05-06", "23-24", without=["21-22"]),
            "05:00-24:00",
        ),
        # From 21:00 to 22:01 it is 61 min: two windows.
        (
            "05:00-21:00 22:01-24:00",
            departures("05-06", "23-24", without=["21-22"]),
            "05:00-21:00 22:01-24:00",
        ),
        # Rules 3 and 4: June's hours plus 22:00-04:00 leave no gap.
        ("04:00-22:00", departures("00-01", "23-24"), "00:00-24:00"),
        # Rule 1: the isolated departure at 05:00 has no bus in 05-06 any more.
        ("05:00-05:00 16:00-16:00", departures("15-18", "15-18"), "16:00-16:00"),
        # Rule 1, in every band.
        ("05:00-21:00", [0] * 14, ""),
    ],
    ids=[
        "crosses midnight",
        "stops before midnight",
        "June ends where the band starts",
        "gap of 60 min",
        "gap of 61 min",
        "all day",
        "isolated departure",
        "no departures",
    ],
)
def test_june_hours_are_corrected_by_the_plan(june, plan, expected):
    assert update_hours(windows(june), plan) == windows(expected)


# Extra case


def test_circular_row_with_more_than_1000_km_is_read():
    # Invented row. 30 x 35.445 = 1063.350 km, printed with a thousands point. Skipping
    # the row would take a line that runs out of the search.
    row = "900 Viação Exemplo Circular 35.445" + " 0 0,000" * 6 + " 30 1.063,350"
    text = HEADING + row + " 0 0,000" * 7 + "\n"
    assert read_plan(text) == {("900", "0"): [0] * 6 + [30] + [0] * 7}
