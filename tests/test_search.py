"""Checks on line names and request validation. The search rules are in test_search_spec.py."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from rotario.api import app
from rotario.published import PUBLISHED
from rotario.search import line_name, load_network, search

A_TUESDAY = "2026-12-29"
WEEKDAYS = ("U", "U", "U")  # the day before, the day of the trip and the day after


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
    body = {"origin": point, "destination": point}
    body |= {"date": A_TUESDAY, "time": time}
    assert TestClient(app).post("/search", json=body).status_code == 422


@pytest.mark.parametrize("date", ["2026-02-30", "0001-01-01", "9999-12-31", None])
def test_invalid_date_is_refused(date):
    point = {"lat": -22.92452, "lon": -43.23257}
    body = {"origin": point, "destination": point, "date": date, "time": "10:00"}
    assert TestClient(app).post("/search", json=body).status_code == 422


def test_invalid_coordinate_is_refused_without_repeating_the_location():
    body = """{"origin": {"lat": NaN, "lon": -43.23257},
               "destination": {"lat": 122.90741, "lon": -43.17834},
               "date": "2026-12-29", "time": "10:00"}"""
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
    network = load_network(PUBLISHED)
    lines = search(network, madureira, praca_do_carmo, time, WEEKDAYS)["lines"]
    assert {item["name"]: item["destination"] for item in lines}[
        "42 · BRT"
    ] == destination


@pytest.mark.parametrize("time", ["00:27", "10:00"])
def test_far_boarding_stays_on_the_same_side_of_the_water(time):
    # Reported by the maintainer, who knows the place: from Fundão to Cocotá, the search
    # sent people across the channel, to Avenida Brasil.
    body = {
        "origin": {"lat": -22.85625, "lon": -43.23286},
        "destination": {"lat": -22.80373, "lon": -43.1804},
        "date": A_TUESDAY,
        "time": time,
    }
    result = TestClient(app).post("/search", json=body).json()
    assert result["boarding_radius_m"] == 2500
    first, *others = result["lines"]
    assert first["board"]["stop"].startswith("Terminal Aroldo Melodia")
    assert not first["crosses_water"]
    across = [line for line in others if line["board"]["stop"] == "Teixeira Ribeiro"]
    assert all(line["crosses_water"] for line in across)


def test_walk_through_a_neighboring_city_is_not_across_water():
    # On the map, the straight walk to "Aloísio Lira" leaves Rio by the inland border,
    # near Nilópolis: there is land there, not the sea.
    body = {
        "origin": {"lat": -22.84744, "lon": -43.44996},
        "destination": {"lat": -22.884, "lon": -43.26886},
        "date": A_TUESDAY,
        "time": "10:00",
    }
    lines = TestClient(app).post("/search", json=body).json()["lines"]
    [found] = [line for line in lines if line["board"]["stop"] == "Aloísio Lira"]
    assert not found["crosses_water"]


def test_a_chosen_place_does_not_send_people_to_another_place():
    # From Tijuca to Centro, "Saens Peña Medical Center" is near two places. The person
    # who chooses the second one wants to avoid the first, so the point has to be used.
    origin, destination = (-22.92452, -43.23257), (-22.90741, -43.17834)
    result = search(load_network(PUBLISHED), origin, destination, "10:00", WEEKDAYS)
    found = result["boarding_places"]
    assert len(found) == 5
    for place in found:
        assert place["at"] in [line["board_at"] for line in place["lines"]]
    stops = [
        {tuple(line["board_at"].values()) for line in place["lines"]} for place in found
    ]
    assert sum(map(len, stops)) == len(set.union(*stops))


def test_boarding_option_has_the_headsign_running_now():
    # Same line and source as above: at night BRT 42 goes to Terminal Aroldo Melodia. The
    # origin is over 1 km away from any line that helps at this time.
    origin, destination = (-22.86738, -43.32189), (-22.83944, -43.23782)
    result = search(load_network(PUBLISHED), origin, destination, "00:30", WEEKDAYS)
    assert result["boarding_radius_m"] == 2500
    signs = [x["destination"] for x in result["lines"] if x["name"] == "42 · BRT"]
    assert set(signs) == {"Terminal Aroldo Melodia"}


def test_health_answers_without_data():
    # The page calls it on opening, to wake the API up.
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() is None


def test_answer_has_bands_but_no_exposure_values():
    # Tijuca to Centro, the example of docs/TECHNICAL.md. Approved case 10.
    body = {
        "origin": {"lat": -22.92452, "lon": -43.23257},
        "destination": {"lat": -22.90741, "lon": -43.17834},
        "date": A_TUESDAY,
        "time": "10:00",
    }
    answer = TestClient(app).post("/search", json=body).json()
    places = answer["boarding_places"]
    assert places
    for lines in [answer["lines"], *(place["lines"] for place in places)]:
        assert {item["band"] for item in lines} <= {1, 2, 3}
        assert not {"exposure", "per_km"} & {key for item in lines for key in item}
    assert [item["name"] for item in answer["lines"] if item["shortest"]] == ["229"]
