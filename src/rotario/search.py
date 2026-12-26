"""Find the bus lines that go directly from one point to another at a given time."""

from collections import defaultdict
from typing import NamedTuple

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely import Point

from rotario.lines import DAY_MIN, MAX_GAP_MIN
from rotario.published import METRIC_CRS

SHORT_WALK_M = 400
MAX_WALK_M = 1000
# In the June GTFS buses average 20 km/h, about 4 times walking speed (4.8 km/h).
WALK_WEIGHT = 4
# Beyond 1 km only the walk matters; the bus distance just breaks ties.
ONLY_WALK = 1_000_000
WARNING_MIN = 60
ORDER = "Menor soma da caminhada (com peso 4) e do trecho de ônibus"
ORDER_BEYOND_LIMIT = "Menor caminhada"
TYPES = {"regular": "", "brt": "BRT", "frescao": "Executivo"}  # same as in lines.js

to_meters = Transformer.from_crs(4326, METRIC_CRS, always_xy=True).transform


class StopList(NamedTuple):
    destination: str
    ids: np.ndarray
    names: np.ndarray
    x: np.ndarray
    y: np.ndarray
    meters: np.ndarray
    windows: list  # minutes when buses leave the first stop: (start, end)


class Service(NamedTuple):
    """One direction of a line."""

    name: str
    stop_lists: list


class Network(NamedTuple):
    services: list
    unchecked: list  # (name, path) of the lines left out of the search


class Trip(NamedTuple):
    cost: float
    board: str
    alight: str
    walk_from_m: float
    walk_to_m: float
    bus_m: int
    stop_ids: tuple


def line_name(number, type, service):
    """Return the name shown to people: number, type and kind of service, in words."""
    return " · ".join(filter(None, [number, TYPES[type], service]))


def minutes(clock):
    hour, minute = clock.split(":")
    return int(hour) * 60 + int(minute)


def load_network(folder):
    def read(name):
        return pd.read_csv(folder / name, dtype=str, keep_default_na=False)

    stops = read("stops.csv")
    stops["x"], stops["y"] = to_meters(
        stops["lon"].astype(float), stops["lat"].astype(float)
    )
    line_stops = read("line_stops.csv").astype({"sequence": int, "meters": int})
    line_stops = line_stops.merge(stops, on="stop_id", validate="many_to_one")
    line_stops = line_stops.sort_values("sequence")

    windows = defaultdict(list)
    for *key, start, end in read("line_hours.csv").itertuples(index=False):
        windows[tuple(key)].append((minutes(start), minutes(end)))

    in_search = set(line_stops["code"])
    names, paths, unchecked = {}, defaultdict(list), []
    lines = gpd.read_file(folder / "lines.geojson").to_crs(METRIC_CRS)
    for line in lines[lines["day"] == "U"].itertuples():
        name = line_name(line.number, line.type, line.service)
        if line.code in in_search:
            names[line.code, line.direction] = name
            paths[line.code, line.direction].append(line)
        else:
            unchecked.append((name, line.geometry))

    stop_lists = defaultdict(list)
    for (*key, pattern), group in line_stops.groupby(["code", "direction", "pattern"]):
        key = tuple(key)
        columns = [
            group[name].to_numpy() for name in ("stop_id", "name", "x", "y", "meters")
        ]
        # Some lines have two paths in the same direction, one for each stop list.
        distance = group["meters"].max()
        path = min(paths[key], key=lambda path: abs(path.geometry.length - distance))
        stop_lists[key].append(
            StopList(path.destination, *columns, windows[*key, pattern])
        )
    services = [Service(names[key], found) for key, found in stop_lists.items()]
    return Network(services, unchecked)


def best_trip(stops, origin, destination, limit, walk_weight):
    """Choose where to get on and off, or return None if the list does not serve."""
    walk_from = np.hypot(stops.x - origin.x, stops.y - origin.y)
    walk_to = np.hypot(stops.x - destination.x, stops.y - destination.y)
    boards = np.flatnonzero(walk_from <= limit)[:, None]
    alights = np.flatnonzero(walk_to <= limit)
    walk = walk_from[boards] + walk_to[alights]
    bus = stops.meters[alights] - stops.meters[boards]
    useful = (boards < alights) & (walk < origin.distance(destination))
    if not useful.any():
        return None
    cost = np.where(useful, walk_weight * walk + bus, np.inf)
    row, column = np.unravel_index(cost.argmin(), cost.shape)
    board, alight = boards[row, 0], alights[column]
    return Trip(
        cost[row, column],
        stops.names[board],
        stops.names[alight],
        walk_from[board],
        walk_to[alight],
        bus[row, column],
        (stops.ids[board], stops.ids[alight]),
    )


def calls_at(stops, stop_ids):
    """Tell whether a list has both stops, in this order."""
    board, alight = (np.flatnonzero(stops.ids == stop) for stop in stop_ids)
    return len(board) > 0 and len(alight) > 0 and board[0] < alight[-1]


def length(window):
    start, end = window
    return DAY_MIN if window == (0, DAY_MIN) else (end - start) % DAY_MIN


def join(windows):
    """Join windows up to an hour apart, also across midnight."""
    joined = []
    for window in sorted(windows):
        start, end = window[0], window[0] + length(window)
        if joined and start - joined[-1][1] <= MAX_GAP_MIN:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])

    def reaches_the_next_day():
        return joined[0][0] + DAY_MIN - joined[-1][1] <= MAX_GAP_MIN

    while len(joined) > 1 and reaches_the_next_day():
        _, end = joined.pop(0)
        joined[-1][1] = max(joined[-1][1], end + DAY_MIN)
    if reaches_the_next_day():
        return [(0, DAY_MIN)]
    return [(start, end % DAY_MIN) for start, end in joined]


def is_running(window, now):
    start, end = window
    if start == end:  # a single departure, shown from an hour before
        return (end - now) % DAY_MIN <= MAX_GAP_MIN
    return (now - start) % DAY_MIN <= length(window)


def departures(window, now):
    start, end = window
    all_day = length(window) == DAY_MIN
    warn = not all_day and start != end
    return {
        "departures": {
            "start": f"{start // 60:02}:{start % 60:02}",
            "end": f"{end // 60:02}:{end % 60:02}",
        },
        "near_start": warn and (now - start) % DAY_MIN < WARNING_MIN,
        "near_end": warn and (end - now) % DAY_MIN < WARNING_MIN,
    }


def find(services, origin, destination, now, limit, walk_weight):
    """Return the best option for each line name."""
    best = {}
    for service in services:
        trips = []
        for stops in service.stop_lists:
            trip = best_trip(stops, origin, destination, limit, walk_weight)
            if trip:
                running = any(is_running(window, now) for window in stops.windows)
                trips.append((not running, trip, stops))
        # The list running now comes first. Between two joined windows none is running.
        for _, trip, stops in sorted(trips, key=lambda option: option[:2]):
            lists = [
                other for other in service.stop_lists if calls_at(other, trip.stop_ids)
            ]
            windows = [window for other in lists for window in other.windows]
            if len(lists) > 1:
                windows = join(windows)
            current = [window for window in windows if is_running(window, now)]
            if current:
                if service.name not in best or trip < best[service.name][0]:
                    option = (trip, service.name, stops.destination, current[0])
                    best[service.name] = option
                break
    return best


def search(network, origin, destination, time):
    """Return the direct lines between two (lat, lon) points at a time like "10:00"."""
    now = minutes(time)
    origin, destination = (
        Point(to_meters(lon, lat)) for lat, lon in (origin, destination)
    )
    limit = MAX_WALK_M
    found = find(network.services, origin, destination, now, limit, WALK_WEIGHT)
    if not found:
        limit = None
        found = find(network.services, origin, destination, now, np.inf, ONLY_WALK)
    found = sorted(found.values())
    if not limit:
        found = found[:1]

    names = {name for _, name, _, _ in found}
    unchecked = {
        name
        for name, path in network.unchecked
        if path.distance(origin) <= MAX_WALK_M
        and path.distance(destination) <= MAX_WALK_M
    }
    return {
        "walk_limit_m": limit,
        "order": ORDER if limit else ORDER_BEYOND_LIMIT,
        "lines": [
            {
                "name": name,
                "destination": destination,
                **departures(window, now),
                "long_walk": bool(max(trip.walk_from_m, trip.walk_to_m) > SHORT_WALK_M),
                "board": {"stop": trip.board, "walk_m": round(trip.walk_from_m)},
                "alight": {"stop": trip.alight, "walk_m": round(trip.walk_to_m)},
                "bus_m": int(trip.bus_m),
            }
            for trip, name, destination, window in found
        ],
        "unchecked_lines": sorted(unchecked - names),
    }
