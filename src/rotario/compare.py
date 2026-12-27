"""Compare the recorded exposure of the bus lines found for one trip.

A record is not the same as an occurrence, and the result is not the chance of being shot.
"""

from functools import cache
from math import ceil

import h3
import numpy as np

from rotario.paths import STEP_M
from rotario.risk import LEVEL
from rotario.search import WALK_WEIGHT, to_meters

# Times the lowest total of the search. Up to the first limit, lines count as tied: with
# the records drawn again at random, smaller differences changed sides more often.
BAND_LIMITS = [1.25, 2]
ORDER = (
    "Faixa de exposição registrada e, dentro dela, menor soma da caminhada (com peso 4) "
    "e do trecho de ônibus"
)
ORDER_BEYOND_LIMIT = "Faixa de exposição registrada e, dentro dela, menor caminhada"


def measurer(shares):
    """Return a function that gives the recorded exposure along [lat, lon] points, and km.

    A km in a hexagon with the city's average share counts 1. Hexagons without a share,
    on the edge of the city, take the lowest one. The function remembers what it measured,
    because lines share walks and routes. That includes locations: use a new one for each
    search and never keep it.
    """
    lowest, average = shares.min(), shares.mean()
    shares = shares.to_dict()

    @cache
    def measure(points):
        lat, lon = np.transpose(points)
        x, y = to_meters(lon, lat)
        along = np.append(0, np.hypot(np.diff(x), np.diff(y)).cumsum())
        steps = max(1, ceil(along[-1] / STEP_M))
        middles = (np.arange(steps) + 0.5) * along[-1] / steps
        places = zip(np.interp(middles, along, lat), np.interp(middles, along, lon))
        cells = [h3.latlng_to_cell(*place, LEVEL) for place in places]
        total = sum(shares.get(cell, lowest) for cell in cells)
        km = float(along[-1]) / 1000
        return km * float(total / steps / average), km

    return measure


def compare(lines, origin, destination, shares, measure=None):
    """Put the lines of a search in bands of recorded exposure, lowest first.

    The walks count too, in a straight line and with the weight they have in the search.
    Inside a band the lines are tied, so they stay in the order of the search. A line
    without a route cannot be measured: it goes last, without a band.
    """
    measure = measure or measurer(shares)
    trips, unmeasured = [], []
    for line in lines:
        if not line["route"]:
            blank = {"exposure": None, "per_km": None, "band": None, "lowest": False}
            unmeasured.append({"name": line["name"]} | blank)
            continue
        board, alight = (
            (line[stop]["lat"], line[stop]["lon"]) for stop in ("board_at", "alight_at")
        )
        bus, km = measure(tuple(map(tuple, line["route"])))
        walks = [(origin, board), (alight, destination)]
        walk = sum(measure(ends)[0] for ends in walks)
        total = bus + WALK_WEIGHT * walk
        trips.append({"name": line["name"], "exposure": total, "per_km": bus / km})

    lowest = min((trip["exposure"] for trip in trips), default=0)
    for trip in trips:
        above = [trip["exposure"] > limit * lowest for limit in BAND_LIMITS]
        trip["band"] = 1 + sum(above)
    trips.sort(key=lambda trip: trip["band"])
    for trip in trips:
        # With every line in the same band, none stands out.
        trip["lowest"] = trip is trips[0] and trips[-1]["band"] > 1
    return trips + unmeasured


def rank(answer, origin, destination, shares):
    """Add the bands to an answer of the search, and put its lines in their order.

    Each place to get on is compared by itself. Only the bands are added, not the values.
    """
    is_far = not answer["walk_limit_m"]
    groups = [answer, *answer["boarding_places"]]
    for group in groups:
        blank = {"band": None, "lowest": False, "shortest": False}
        group["lines"] = [line | blank for line in group["lines"]]

    shortest = answer["lines"][:1]
    if is_far:
        # A straight walk across water cannot be measured.
        options = [line for line in answer["lines"] if not line["crosses_water"]]
        if len(options) < 2:
            return answer
        shortest = [min(options, key=trip_cost)]
    for line in shortest:
        line["shortest"] = True
    answer["order"] = ORDER_BEYOND_LIMIT if is_far else ORDER

    measure = measurer(shares)
    for group in groups:
        # Far away, the same line can be at two places: tell them apart by position.
        lines = [line | {"name": i} for i, line in enumerate(group["lines"])]
        for line in lines:
            if is_far and line["crosses_water"]:
                line["route"] = []
        trips = compare(lines, origin, destination, shares, measure)
        group["lines"] = [
            group["lines"][trip["name"]]
            | {key: trip[key] for key in ("band", "lowest")}
            for trip in trips
        ]
    return answer


def trip_cost(line):
    """Return the sum that the search uses to choose the stops, in meters."""
    walk = line["board"]["walk_m"] + line["alight"]["walk_m"]
    return WALK_WEIGHT * walk + line["bus_m"]
