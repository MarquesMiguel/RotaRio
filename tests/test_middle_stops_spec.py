"""Independent tests of the stops between getting on and off, written from the spec.

Written without seeing the code. The maintainer approved the cases on 2026-12-27.
Expected values are those cases or sums done by hand. "Sum" in the comments is
4 x walk + bus, in metres: the search picks the stops with the smallest one.
"""

from itertools import pairwise

import pytest
from fastapi.testclient import TestClient
from test_days_spec import MIDWEEK, SUNDAY
from test_days_spec import find as find_on_day
from test_search_spec import DAY, find, line

from rotario.api import app

# Read in the city's original GTFS file of 2026-06-10.
STOPS_OF_457 = [
    "Rei Pelé",
    "Estação São Cristóvão :: Sul",
    "Sergipe",
    "Praça da Bandeira :: Pista Central",
    "BRS 1,3,5: Cidade Nova",
    "Marquês de Sapucaí",
    "Fluminense Football Club",
    "Universidade Santa Úrsula",
    "Marquês de Olinda",
    "Joia Valansi",
    "BRS 3,I: Visconde de Ouro Preto I",
    "Escola Municipal João Saldanha",
    "Arnaldo Quintela",
    "Shopping RioSul",
    "BRS 1,2,3,I: Duvivier",
    "BRS 1,3,I: República do Peru",
    "BRS 1,3,I: Hilário de Gouveia",
]


def test_case_1_line_457_from_maracana_to_copacabana():
    body = {
        "origin": {"lat": -22.91351, "lon": -43.22771},
        "destination": {"lat": -22.97076, "lon": -43.1854},
        "date": "2026-12-27",
        "time": "16:09",
    }
    with TestClient(app) as client:
        response = client.post("/search", json=body)
    assert response.status_code == 200
    [found] = [item for item in response.json()["lines"] if item["name"] == "457"]
    assert found["destination"] == "Copacabana"
    assert found["board"]["stop"] == "Mata Machado :: Pista Central"
    assert found["alight"]["stop"] == "BRS 1,3,I: Anita Garibaldi"
    assert found["bus_m"] == pytest.approx(11790, abs=1)

    middle = found["middle_stops"]
    assert [item["stop"] for item in middle] == STOPS_OF_457
    # The distances grow along the trip and stay inside it.
    distances = [0, *(item["bus_m"] for item in middle), found["bus_m"]]
    assert all(before < after for before, after in pairwise(distances))


def test_case_2_only_the_stops_between_the_two_ends(tmp_path):
    # A, B, C and D are at -300, 0, 400 and 900 m of the street. The person goes from
    # B to D: sum 900, against 1200 + 1200 = 2400 from A, 1600 + 500 = 2100 from C and
    # 2000 + 400 = 2400 getting off at C.
    trip = [(-300, 0), (0, 300), (400, 700), (900, 1200)]
    # Line 200 boards 600 m from B, only to have a second place to get on.
    other = line("200", ([(-600, 0), (900, 1500)], DAY))
    result = find(tmp_path, line("100", (trip, DAY)), other, to=900)

    [at_b] = [item for item in result["boarding_places"] if item["stop"] == "Stop 0"]
    for group in (result, at_b):
        [found] = [item for item in group["lines"] if item["name"] == "100"]
        assert found["board"]["stop"] == "Stop 0"
        assert found["alight"]["stop"] == "Stop 900"
        # C is 700 - 300 = 400 m after B.
        assert found["middle_stops"] == [{"stop": "Stop 400", "bus_m": 400}]


def test_case_3_consecutive_stops_have_nothing_between(tmp_path):
    # From 0 to 5000: sum 5000. Using the stop before or the one after adds a walk of
    # 800 m and 800 m of bus. Both are on the line, but outside the trip.
    trip = [(-800, 0), (0, 800), (5000, 5800), (5800, 6600)]
    [found] = find(tmp_path, line("100", (trip, DAY)))["lines"]
    assert found["board"]["stop"] == "Stop 0"
    assert found["alight"]["stop"] == "Stop 5000"
    assert found["middle_stops"] == []


def test_case_4_second_call_at_the_same_stop(tmp_path):
    # A (0), B (-2000), A again and C (5000). No walk, so only the bus counts: 5000 m
    # from the second time at A, against 9000 m from the first.
    trip = [(0, 0), (-2000, 2000), (0, 4000), (5000, 9000)]
    [found] = find(tmp_path, line("100", (trip, DAY)))["lines"]
    assert found["board"]["stop"] == "Stop 0"
    assert found["bus_m"] == pytest.approx(5000, abs=4)
    assert found["middle_stops"] == []


@pytest.mark.parametrize(
    ("days", "middle"),
    [
        (MIDWEEK, [{"stop": "Stop 2000", "bus_m": 2000}]),
        (SUNDAY, [{"stop": "Stop 3000", "bus_m": 3000}]),
    ],
    ids=["weekday", "sunday"],
)
def test_case_5_stops_of_the_day_that_was_asked(tmp_path, days, middle):
    # The ends are the same on both days. Only the stop in the middle changes. The
    # person is at both ends, so there is no walk and the whole trip is used.
    weekday_trip = [(0, 0), (2000, 2000), (5000, 5000)]
    sunday_trip = [(0, 0), (3000, 3000), (5000, 5000)]
    sunday_path = line("100", path=[0, 5000], day="D")
    hours = ["1 U 05:00-23:00", "2 D 05:00-23:00"]
    lists = weekday_trip, sunday_trip
    found = find_on_day(tmp_path, hours, days, "10:00", *lists, more=[sunday_path])
    assert found["board"]["stop"] == "Stop 0"
    assert found["alight"]["stop"] == "Stop 5000"
    assert found["middle_stops"] == middle
