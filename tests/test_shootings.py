"""Checks on the shootings download, against a fake API with invented records."""

import json

import httpx
import pytest

from rotario import shootings

MONDAY = "2026-01-05T10:00:00-03:00"
TUESDAY = "2026-01-06T10:00:00-03:00"

# Shortened from https://api.fogocruzado.org.br/docs/endpoint/occurrences
DOCS_EXAMPLE = {
    "id": "a7bfebed-ce9c-469d-a656-924ed8248e95",
    "documentNumber": 12622,
    "address": "Av. Jardim Muribeca - Muribeca, Jaboatão dos Guararapes - PE",
    "state": {"id": "813ca36b", "name": "Pernambuco"},
    "region": {"id": "758e86d0", "region": "Nordeste"},
    "city": {"id": "5bd3bfe5", "name": "JABOATAO DOS GUARARAPES"},
    "neighborhood": {"id": "60d7c5c7", "name": "MURIBECA"},
    "subNeighborhood": None,
    "locality": None,
    "latitude": "-8.1576367000",
    "longitude": "-34.9696372000",
    "date": "2018-04-01T03:00:00.000Z",
    "policeAction": False,
    "agentPresence": False,
    "relatedRecord": None,
    "contextInfo": {
        "mainReason": {"id": "7751b6c6", "name": "Execução"},
        "complementaryReasons": [],
        "clippings": [{"id": "6af07088", "name": "Feminicídio"}],
        "massacre": False,
        "policeUnit": None,
    },
    "transports": [],
    "victims": [
        {
            "id": "98635fee-6019-4022-81b8-ef9b8894f53e",
            "situation": "Dead",
            "deathDate": "2018-04-01T03:00:00.000Z",
            "age": 22,
            "ageGroup": {"id": "1247dd9f", "name": "Adulto"},
            "genre": {"id": "cd8372e3", "name": "Feminino"},
            "race": None,
        }
    ],
    "animalVictims": [],
}


def record(number, **changes):
    return DOCS_EXAMPLE | {"id": str(number), "victims": []} | changes


def fake_api(pages, count, updates):
    """Serve the given pages. Each page has its own last update."""

    def respond(request):
        path = request.url.path.removeprefix("/api/v2")
        if path == "/auth/login":
            token = {"accessToken": "token", "expiresIn": 3600}
            return httpx.Response(201, json={"data": token})
        assert request.headers["Authorization"] == "Bearer token"
        if path == "/states":
            states = [{"id": "pe", "name": "Pernambuco"}]
            states.append({"id": "rj", "name": "Rio de Janeiro"})
            return httpx.Response(200, json={"data": states})
        assert path == "/occurrences"
        assert request.url.params["idState"] == "rj"
        page = int(request.url.params["page"])
        meta = {"itemCount": count, "hasNextPage": page < len(pages)}
        return httpx.Response(
            200,
            json={"pageMeta": meta, "data": pages[page - 1]},
            headers={"X-Last-Update-State": updates[page - 1]},
        )

    return httpx.MockTransport(respond)


@pytest.fixture
def collect(tmp_path, monkeypatch):
    monkeypatch.setattr(shootings, "PAUSE_S", 0)

    def run(pages, count, updates=None):
        api = fake_api(pages, count, updates or [MONDAY] * len(pages))
        with httpx.Client(transport=api) as client:
            return shootings.collect(client, "user@example.com", "secret", tmp_path)

    return run


def ids(path):
    return [item["id"] for item in json.loads(path.read_text(encoding="utf-8"))]


FIVE = [[record(1), record(2)], [record(3), record(4)], [record(5)]]


def test_all_pages_are_saved(collect):
    assert ids(collect(FIVE, count=5)) == ["1", "2", "3", "4", "5"]


@pytest.mark.parametrize(
    "pages",
    [
        [[record(1), record(2)], [record(3), record(4)]],
        [[record(1), record(2)], [record(2), record(3)], [record(4)]],
    ],
    ids=["one missing", "one repeated and one missing"],
)
def test_incomplete_download_saves_nothing(collect, tmp_path, pages):
    with pytest.raises(RuntimeError, match="expected 5"):
        collect(pages, count=5)
    assert list(tmp_path.iterdir()) == []


def test_update_during_download_saves_nothing(collect, tmp_path):
    with pytest.raises(RuntimeError, match="changed during"):
        collect(FIVE, count=5, updates=[MONDAY, MONDAY, TUESDAY])
    assert list(tmp_path.iterdir()) == []


def test_repeating_does_not_duplicate(collect, tmp_path):
    collect(FIVE, count=5)
    path = collect(FIVE, count=5)
    assert list(tmp_path.iterdir()) == [path]
    assert ids(path) == ["1", "2", "3", "4", "5"]


def test_new_data_does_not_replace_the_old_file(collect, tmp_path):
    old = collect(FIVE, count=5)
    before = old.read_bytes()
    corrected = [[record(1, policeAction=True), record(2)], [record(3), record(4)]]
    new = collect(corrected, count=4, updates=[TUESDAY] * 2)
    assert sorted(tmp_path.iterdir()) == sorted([old, new])
    assert old.read_bytes() == before
    assert ids(new) == ["1", "2", "3", "4"]
    assert json.loads(new.read_text(encoding="utf-8"))[0]["policeAction"] is True


def test_keeps_place_and_reason_but_not_who_the_victims_are(collect):
    text = collect([[DOCS_EXAMPLE]], count=1).read_text(encoding="utf-8")
    [saved] = json.loads(text)
    assert saved["victims"] == {"Dead": 1}
    assert saved["contextInfo"]["mainReason"]["name"] == "Execução"
    assert saved["date"] == "2018-04-01T03:00:00.000Z"
    assert (saved["latitude"], saved["longitude"]) == (
        "-8.1576367000",
        "-34.9696372000",
    )
    assert saved["neighborhood"]["name"] == "MURIBECA"
    for detail in ["age", "ageGroup", "genre", "race", "deathDate"]:
        assert f'"{detail}"' not in text
    assert "98635fee" not in text  # the victim's id
