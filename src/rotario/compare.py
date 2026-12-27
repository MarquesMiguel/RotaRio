"""Compare the recorded exposure of the bus lines found for one trip.

A record is not the same as an occurrence, and the result is not the chance of being shot.
"""

from math import ceil

import h3
import numpy as np

from rotario.lines import STEP_M
from rotario.risk import LEVEL
from rotario.search import WALK_WEIGHT, to_meters

# Times the lowest total of the search. Up to the first limit, lines count as tied: with
# the records drawn again at random, smaller differences changed sides more often.
BAND_LIMITS = [1.25, 2]


def measure(points, shares):
    """Return the recorded exposure along [lat, lon] points, and their length in km.

    A km in a hexagon with the city's average share counts 1. Hexagons without a share,
    on the edge of the city, take the lowest one.
    """
    lat, lon = np.transpose(points)
    x, y = to_meters(lon, lat)
    along = np.append(0, np.hypot(np.diff(x), np.diff(y)).cumsum())
    steps = max(1, ceil(along[-1] / STEP_M))
    middles = (np.arange(steps) + 0.5) * along[-1] / steps
    places = zip(np.interp(middles, along, lat), np.interp(middles, along, lon))
    cells = [h3.latlng_to_cell(*place, LEVEL) for place in places]
    values = shares.reindex(cells, fill_value=shares.min()) / shares.mean()
    km = float(along[-1]) / 1000
    return km * float(values.mean()), km


def compare(lines, origin, destination, shares):
    """Put the lines of a search in bands of recorded exposure, lowest first.

    The walks count too, in a straight line and with the weight they have in the search.
    Inside a band the lines are tied, so they stay in the order of the search.
    """
    trips = []
    for line in lines:
        board, alight = (
            (line[stop]["lat"], line[stop]["lon"]) for stop in ("board_at", "alight_at")
        )
        bus, km = measure(line["route"], shares)
        walks = [(origin, board), (alight, destination)]
        walk = sum(measure(ends, shares)[0] for ends in walks)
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
    return trips
