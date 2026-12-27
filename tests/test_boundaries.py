"""Checks on the published boundary files. Expected values come from outside the code."""

from pathlib import Path

import geopandas as gpd
import pytest
from shapely import Point

PUBLISHED = Path(__file__).parents[1] / "published"
MODEL = Path(__file__).parents[1] / "model"
METRIC_CRS = 31983  # SIRGAS 2000 / UTM 23S, in meters


@pytest.fixture
def municipality():
    return gpd.read_file(PUBLISHED / "municipality.geojson")


@pytest.fixture
def neighborhoods():
    return gpd.read_file(MODEL / "neighborhoods.geojson")


def area_km2(layer):
    return layer.to_crs(METRIC_CRS).area.sum() / 1e6


def test_municipality_area_matches_ibge(municipality):
    # IBGE, territorial area 2025. City Hall draws the coast and islands differently.
    assert area_km2(municipality) == pytest.approx(1200.329, rel=0.01)


def test_municipality_extent_matches_ibge(municipality):
    # IBGE mesh API, municipality 3304557: west, south, east, north. 0.005 degrees is ~500 m.
    expected = [-43.7961, -23.0824, -43.0990, -22.7461]
    assert list(municipality.total_bounds) == pytest.approx(expected, abs=0.005)


def test_all_neighborhoods_are_present_once(neighborhoods):
    # 166 in the City Hall data in August 2026, plus Ingleses, created on 2026-09-03.
    # If this fails after an update, look for a new law before changing the number.
    assert len(neighborhoods) == 167
    assert neighborhoods["name"].nunique() == 167
    assert neighborhoods["code"].nunique() == 167


def test_neighborhoods_cover_the_municipality(municipality, neighborhoods):
    assert area_km2(neighborhoods) == pytest.approx(area_km2(municipality), rel=0.001)


def test_niteroi_museum_is_outside_rio(municipality, neighborhoods):
    # Museu de Arte Contemporânea de Niterói, coordinates from Wikipedia.
    museum = Point(-43.1260722, -22.9078167)
    assert not municipality.contains(museum).any()
    assert not neighborhoods.contains(museum).any()
