"""Checks on the exposure file that the API uses.

Expected values are the approved cases: arithmetic done by hand and the maintainer's
decision on rounding.
"""

import json

import pandas as pd
from fastapi.testclient import TestClient

from rotario.api import app
from rotario.published import MODEL, PUBLISHED
from rotario.risk import times_average


def test_case_1_times_the_average_rounded():
    # The average is 0.25: 2.8, 0.8, 0.36 and 0.04, which rises to the lowest value.
    shares = pd.Series([0.70, 0.20, 0.09, 0.01])
    assert list(times_average(shares)) == [2.8, 0.8, 0.4, 0.1]


def test_case_9_published_file_has_no_counts():
    values = pd.read_csv(MODEL / "exposure.csv")
    assert list(values.columns) == ["cell", "exposure"]
    assert values["cell"].nunique() == len(values) == 11_141


def test_case_10_credit_and_date():
    sources = json.loads((PUBLISHED / "sources.json").read_text(encoding="utf-8"))
    source = sources["exposure.csv"]
    assert source["credit"] == "Instituto Fogo Cruzado"
    assert source["url"].startswith("https://api.fogocruzado.org.br")
    assert source["data_date"] == "2026-12-25"


def test_exposure_file_is_not_on_the_site():
    # The page does not need it, and it would let anyone list places by exposure.
    assert TestClient(app).get("/exposure.csv").status_code == 404
