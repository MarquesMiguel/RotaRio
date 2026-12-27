"""Lines whose path changed since June, tested from the spec without seeing the code.

Expected values are the approved cases (C numbers) or sums done by hand. Source P is the
SMTR operating plan in force from 2026-12-12:
https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026/12/SPPO-Plano-Operacional-Dezembro-a-partir-do-dia-12-de-dezembro-de-2026.pdf
"""

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from shapely import LineString, Point
from test_search_spec import DAY, SAENS_PENA, TRIP, find, found_lines, line, names

from rotario.api import app
from rotario.paths import positions_on_path
from rotario.published import PUBLISHED

STREET = LineString([(0, 0), (2000, 0)])


def read(name):
    return pd.read_csv(PUBLISHED / name, dtype=str, keep_default_na=False)


def positions(path, *stops):
    return positions_on_path(path, [Point(stop) for stop in stops])


@pytest.mark.parametrize(
    ("code", "direction", "length"),
    [
        ("302", "1", 35445),
        ("342", "1", 29073),
        ("552", "0", 31999),
        ("639", "1", 33921),
        ("774", "0", 16804),
    ],
)
def test_c1_distance_to_the_last_stop_matches_the_plan(code, direction, length):
    # Source P. Direction 0 is "Ida" and 1 is "Volta".
    stops = read("line_stops.csv")
    stops = stops[(stops["code"] == code) & (stops["direction"] == direction)]
    assert not stops.empty
    assert stops["meters"].astype(int).max() == pytest.approx(length, abs=100)


@pytest.mark.parametrize(
    ("origin", "to", "name", "headsign"),
    [
        # Terminal Gentileza to Terminal Alvorada.
        ((-22.89870, -43.21167), (-23.00153, -43.36614), "302", "Terminal Alvorada"),
        # Praça Saens Peña to Pavuna station.
        (SAENS_PENA, (-22.80632, -43.36548), "665", "Pavuna"),
        # Madureira station to Jardim América.
        ((-22.87668, -43.33762), (-22.81001, -43.32321), "774", "Jardim América"),
    ],
    ids=["C2", "C3", "C4"],
)
def test_c2_to_c4_changed_lines_are_found(origin, to, name, headsign):
    # Source P.
    with TestClient(app) as client:
        lines = found_lines(client, origin, to, "10:00")
    assert name in lines
    assert lines[name]["destination"] == headsign


def test_c6_stop_40_m_away_is_accepted_and_60_m_is_not():
    # The limit is 50 m. The point of the street nearest to (1000, 40) is at 1000 m.
    assert positions(STREET, (200, 0), (1000, 40), (1800, 0)) == pytest.approx(
        [200, 1000, 1800], abs=10
    )
    assert positions(STREET, (200, 0), (1000, 60), (1800, 0)) is None


def test_c7_stops_passed_in_another_order_are_not_accepted():
    # The bus used to serve 1800 before 1000. The new path passes 1000 first, only once.
    assert positions(STREET, (200, 0), (1800, 0), (1000, 0)) is None


def test_c8_line_that_lost_a_direction_stays_out():
    # 107 had two directions in June and is circular in source P.
    assert "107" in set(read("divergence.csv")["current_code"])
    assert "107" not in set(read("line_stops.csv")["code"])


def test_c9_stop_served_on_the_way_back_counts_the_way_back():
    # 2000 m out and 2000 m back. The stop at the turning point can only be at 2000, so
    # the one before it is on the way out and the ones after it are on the way back:
    # 2000 + (2000 - 1000) = 3000 and 2000 + 2000 = 4000.
    path = LineString([(0, 0), (2000, 0), (0, 0)])
    stops = [(500, 0), (2000, 0), (1000, 0), (0, 0)]
    assert positions(path, *stops) == pytest.approx([500, 2000, 3000, 4000], abs=10)


def test_search_uses_the_lines_that_have_stops_whatever_their_status(tmp_path):
    # 100 and 200 have stops, so neither is unchecked, although 200 is not running at
    # 10:00. 900 passes both points and has no stops.
    result = find(
        tmp_path,
        line("100", (TRIP, DAY), status="path_changed"),
        line("200", (TRIP, ("04:00", "06:00")), status="path_changed"),
        line("900", path=[0, 5000], status="path_changed"),
        time="10:00",
    )
    assert names(result) == ["100"]
    assert result["unchecked_lines"] == ["900"]


# Extra cases, worked out from the rules


@pytest.mark.parametrize(
    ("stops", "expected"),
    [
        # The second stop is 30 m from the way out and 0 m from the way back. Way back:
        # 2000 + 30 + (2000 - 1000) = 3030. Taking the first pass would hide 2030 m.
        ([(500, 0), (1000, 30)], [500, 3030]),
        # The second stop is 20 m from the way out and 10 m from the way back, but the
        # third one, 500 m ahead, is only in order if both are on the way out.
        ([(500, 0), (1000, 20), (1500, 0)], [500, 1000, 1500]),
    ],
    ids=["closest pass is the second", "closest pass breaks the order"],
)
def test_avenue_with_two_lanes_uses_the_closest_pass_that_keeps_the_order(
    stops, expected
):
    path = LineString([(0, 0), (2000, 0), (2000, 30), (0, 30)])
    assert positions(path, *stops) == pytest.approx(expected, abs=10)


def test_changed_lines_enter_with_every_direction():
    # Rules 1 to 3: both directions must pass, so a line never enters with only one, which
    # would tell a person that there is no bus back.
    report = read("divergence.csv")
    directions = read("line_stops.csv").groupby("code")["direction"].nunique()
    entered = report[
        (report["status"] == "path_changed")
        & report["current_code"].isin(directions.index)
    ]
    assert not entered.empty
    found = entered["current_code"].map(directions).tolist()
    assert found == entered["june_directions"].astype(int).tolist()
    assert found == entered["current_directions"].astype(int).tolist()
