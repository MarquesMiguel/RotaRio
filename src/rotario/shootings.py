"""Download the shootings recorded by Fogo Cruzado in the state of Rio de Janeiro.

The file stays in data/, out of git: it has the place of each shooting.

Run with: uv run --env-file .env python -m rotario.shootings
"""

import json
import os
import time
from collections import Counter
from datetime import datetime

import httpx

from rotario.published import RAW

API = "https://api-service.fogocruzado.org.br/api/v2"
STATE = "Rio de Janeiro"
PAGE = 500  # the server breaks off pages of 5000
PAUSE_S = 1.1  # the server allows 60 requests a minute

# Only these fields are saved. The API also describes each victim, which we do not need.
FIELDS = [
    "id",
    "documentNumber",
    "date",
    "latitude",
    "longitude",
    "address",
    "state",
    "region",
    "city",
    "neighborhood",
    "subNeighborhood",
    "locality",
    "policeAction",
    "agentPresence",
    "relatedRecord",
    "contextInfo",
    "transports",
]


def trim(record):
    """Keep the shooting's own fields and count its victims by situation."""
    victims = Counter(victim["situation"] for victim in record["victims"])
    return {field: record[field] for field in FIELDS} | {"victims": victims}


def collect(client, email, password, folder):
    """Save every record in one file, named after the API's last update."""
    login = client.post(
        f"{API}/auth/login", json={"email": email, "password": password}
    ).raise_for_status()
    token = login.json()["data"]["accessToken"]

    def get(path, **params):
        time.sleep(PAUSE_S)
        return client.get(
            f"{API}/{path}",
            params=params,
            headers={"Authorization": f"Bearer {token}"},
        ).raise_for_status()

    states = {state["name"]: state["id"] for state in get("states").json()["data"]}
    records = {}
    versions = set()
    page, more = 1, True
    while more:
        response = get(
            "occurrences", idState=states[STATE], order="ASC", take=PAGE, page=page
        )
        content = response.json()
        count = content["pageMeta"]["itemCount"]
        updated = response.headers["X-Last-Update-State"]
        versions.add((count, updated))
        if len(versions) > 1:
            raise RuntimeError("The data changed during the download. Run it again.")
        records |= {record["id"]: trim(record) for record in content["data"]}
        page, more = page + 1, content["pageMeta"]["hasNextPage"]
    if len(records) != count:
        raise RuntimeError(f"Got {len(records)} different records, expected {count}")

    # The API only serves its latest version, so a new one must not replace ours.
    path = folder / f"shootings-{datetime.fromisoformat(updated):%Y-%m-%dT%H%M%S}.json"
    text = json.dumps([records[key] for key in sorted(records)], ensure_ascii=False)
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise RuntimeError(f"{path.name} already exists with different content")
        return path
    partial = path.with_suffix(".part")  # an interrupted save must not look complete
    partial.write_text(text, encoding="utf-8")
    return partial.replace(path)


def main():
    email = os.environ.get("FOGOCRUZADO_EMAIL")
    password = os.environ.get("FOGOCRUZADO_PASSWORD")
    if not email or not password:
        raise SystemExit("Fill in FOGOCRUZADO_EMAIL and FOGOCRUZADO_PASSWORD in .env")
    RAW.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120) as client:
        path = collect(client, email, password, RAW)
    print(f"{path.name}: {len(json.loads(path.read_text(encoding='utf-8')))} records")


if __name__ == "__main__":
    main()
