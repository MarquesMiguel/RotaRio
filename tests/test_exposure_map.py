"""Checks on the exposure files that the site uses.

Expected values are the approved cases: arithmetic done by hand and the maintainer's
decisions on rounding and bands.
"""

import json

import pandas as pd
import pytest

from rotario.published import PUBLISHED
from rotario.risk import map_bands, times_average


def test_case_1_times_the_average_rounded():
    # The average is 0.25: 2.8, 0.8, 0.36 and 0.04, which rises to the lowest value.
    shares = pd.Series([0.70, 0.20, 0.09, 0.01])
    assert list(times_average(shares)) == [2.8, 0.8, 0.4, 0.1]


@pytest.mark.parametrize(
    ("value", "records", "band"),
    [
        (0.1, 1, 1),
        (0.9, 1, 1),
        (1.0, 1, 2),
        (2.9, 1, 2),
        (3.0, 1, 3),
        (0.9, 0, None),
        (1.2, 0, 2),
    ],
    ids=[f"case {number}" for number in range(2, 9)],
)
def test_bands_of_the_map(value, records, band):
    bands = map_bands(pd.Series({"cell": value}), pd.Series({"cell": records}))
    assert bands.get("cell") == band


def test_case_9_published_files_have_no_counts():
    values = pd.read_csv(PUBLISHED / "exposure.csv")
    assert list(values.columns) == ["cell", "exposure"]
    assert values["cell"].nunique() == len(values) == 11_141
    layer = json.loads((PUBLISHED / "exposure.geojson").read_text(encoding="utf-8"))
    assert [item["properties"] for item in layer["features"]] == [
        {"band": 1},
        {"band": 2},
        {"band": 3},
    ]


def test_case_10_credit_and_date():
    sources = json.loads((PUBLISHED / "sources.json").read_text(encoding="utf-8"))
    for name in ("exposure.csv", "exposure.geojson"):
        assert sources[name]["credit"] == "Instituto Fogo Cruzado"
        assert sources[name]["url"].startswith("https://api.fogocruzado.org.br")
        assert sources[name]["data_date"] == "2026-12-25"
