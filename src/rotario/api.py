"""Web API for the direct line search. It also serves the page that uses it.

Run with: uv run uvicorn rotario.api:app
"""

from typing import Annotated

import geopandas as gpd
import shapely
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rotario.published import PUBLISHED
from rotario.search import load_network, search

app = FastAPI(title="RotaRio")
network = load_network(PUBLISHED)
city = gpd.read_file(PUBLISHED / "municipality.geojson").geometry.union_all()


class Place(BaseModel):
    lat: Annotated[float, Field(ge=-90, le=90)]
    lon: Annotated[float, Field(ge=-180, le=180)]


class Query(BaseModel):
    origin: Place
    destination: Place
    time: Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


# The default answer repeats what was sent, which includes the location.
@app.exception_handler(RequestValidationError)
def refuse_invalid_data(request, error):
    return JSONResponse({"detail": "Dados inválidos."}, 422)


# POST, so that the location goes in the body: addresses end up in server logs.
@app.post("/search")
def search_lines(query: Query):
    places = {"A origem": query.origin, "O destino": query.destination}
    for label, place in places.items():
        if not shapely.contains_xy(city, place.lon, place.lat):
            message = f"{label} fica fora da cidade do Rio de Janeiro."
            raise HTTPException(422, message)
    origin, destination = ((place.lat, place.lon) for place in places.values())
    return search(network, origin, destination, query.time)


@app.get("/health")
def health():
    """Answer once the API is up. The page calls it on opening, to wake the API."""


app.mount("/", StaticFiles(directory=PUBLISHED, html=True))
