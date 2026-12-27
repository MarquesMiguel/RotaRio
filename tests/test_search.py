"""Checks on line names and request validation. The search rules are in test_search_spec.py."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from rotario.api import app
from rotario.published import PUBLISHED
from rotario.search import line_name, load_network, search


@pytest.mark.parametrize(
    ("number", "type", "service", "expected"),
    [
        # Same names as on the map: tests/lines.test.mjs has the sources.
        ("355", "regular", "Noturno", "355 · Noturno"),
        ("", "regular", "Em teste", "Em teste"),
        ("485", "regular", "", "485"),
        ("90", "brt", "", "90 · BRT"),
        ("2343", "frescao", "", "2343 · Executivo"),
        ("", "frescao", "Direto", "Executivo · Direto"),
    ],
)
def test_lines_have_the_same_names_as_on_the_map(number, type, service, expected):
    assert line_name(number, type, service) == expected


@pytest.mark.parametrize("time", ["24:00", "9:00", "10:60", "agora", None])
def test_invalid_time_is_refused(time):
    point = {"lat": -22.92452, "lon": -43.23257}
    body = {"origin": point, "destination": point, "time": time}
    assert TestClient(app).post("/search", json=body).status_code == 422


def test_invalid_coordinate_is_refused_without_repeating_the_location():
    body = """{"origin": {"lat": NaN, "lon": -43.23257},
               "destination": {"lat": 122.90741, "lon": -43.17834}, "time": "10:00"}"""
    response = TestClient(app).post("/search", content=body)
    assert response.status_code == 422
    assert "122.90741" not in response.text


@pytest.mark.parametrize(
    ("time", "destination"),
    [("12:00", "Terminal Fundão"), ("02:00", "Terminal Aroldo Melodia")],
)
def test_headsign_belongs_to_the_stop_list_running_now(time, destination):
    # Read by hand in the June GTFS: BRT 42 leaves Madureira with 22 stops and the
    # headsign "Terminal Fundão" by day, and with 12 stops and "Terminal Aroldo Melodia"
    # from 00:00 to 04:00.
    stops = pd.read_csv(PUBLISHED / "stops.csv").set_index("name")[["lat", "lon"]]
    madureira, praca_do_carmo = (
        tuple(stops.loc[[name]].iloc[0])
        for name in ("Madureira - Manaceia", "Praça do Carmo")
    )
    lines = search(load_network(PUBLISHED), madureira, praca_do_carmo, time)["lines"]
    assert {item["name"]: item["destination"] for item in lines}[
        "42 · BRT"
    ] == destination


def test_health_answers_without_data():
    # The page calls it on opening, to wake the API up.
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() is None
