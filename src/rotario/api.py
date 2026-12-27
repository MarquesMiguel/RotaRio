"""Web API for the direct line search. It also serves the page that uses it.

Run with: uv run uvicorn rotario.api:app
"""

from datetime import date
from typing import Annotated

import geopandas as gpd
import pandas as pd
import shapely
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rotario.compare import rank
from rotario.days import days_around, describe_day
from rotario.published import METRIC_CRS, MODEL, PUBLISHED
from rotario.search import load_network, search

# Land of the neighboring cities, drawn by hand on the map: walking there is not crossing
# water. It overlaps Rio and stays away from the bays.
NEIGHBORS = shapely.Polygon(
    [
        (-43.78, -22.90),
        (-43.70, -22.88),
        (-43.60, -22.87),
        (-43.55, -22.84),
        (-43.50, -22.83),
        (-43.46, -22.855),
        (-43.42, -22.84),
        (-43.36, -22.815),
        (-43.30, -22.815),
        (-43.285, -22.812),
        (-43.285, -22.72),
        (-43.78, -22.72),
    ]
)

app = FastAPI(title="RotaRio")
network = load_network(PUBLISHED)
shares = pd.read_csv(MODEL / "exposure.csv", index_col="cell")["exposure"]
boundary = gpd.read_file(PUBLISHED / "municipality.geojson").geometry
city = boundary.union_all()
neighbors = gpd.GeoSeries([NEIGHBORS], crs=boundary.crs)
land = pd.concat([boundary, neighbors]).to_crs(METRIC_CRS).union_all()
shapely.prepare(land)


class Place(BaseModel):
    lat: Annotated[float, Field(ge=-90, le=90)]
    lon: Annotated[float, Field(ge=-180, le=180)]


class Query(BaseModel):
    origin: Place
    destination: Place
    # The day before and the day after have to exist too.
    date: Annotated[date, Field(gt=date.min, lt=date.max)]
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
    days = days_around(query.date)
    answer = search(network, origin, destination, query.time, days, land)
    day = describe_day(query.date, query.time)
    return rank(answer, origin, destination, shares) | {"day": day}


@app.get("/health")
def health():
    """Answer once the API is up. The page calls it on opening, to wake the API."""


app.mount("/", StaticFiles(directory=PUBLISHED, html=True))
