"""Find the bus lines that go directly from one point to another at a given time."""

from collections import defaultdict
from typing import NamedTuple

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely import LineString, Point, get_coordinates
from shapely.ops import substring

from rotario.hours import DAY_MIN, MAX_GAP_MIN, join
from rotario.paths import NEAR_M, STEP_M
from rotario.published import METRIC_CRS

SHORT_WALK_M = 400
MAX_WALK_M = 1000
# In the June GTFS buses average 20 km/h, about 4 times walking speed (4.8 km/h).
WALK_WEIGHT = 4
# Beyond 1 km only the walk matters; the bus distance just breaks ties.
ONLY_WALK = 1_000_000
# With no line within 1 km, places to get on up to this far are options to choose from.
BOARDING_RADIUS_M = 2500
MAX_PLACES = 5
SAME_PLACE_M = 400
ACROSS_WATER = 1e12  # more than any walk, so walks across water come last
SHORELINE_M = 20  # the outline of the city is simplified: less than this is not water
WARNING_MIN = 60
ORDER = "Menor soma da caminhada (com peso 4) e do trecho de ônibus"
ORDER_BEYOND_LIMIT = "Menor caminhada"
TYPES = {"regular": "", "brt": "BRT", "frescao": "Executivo"}  # same as in lines.js

to_meters = Transformer.from_crs(4326, METRIC_CRS, always_xy=True).transform
to_degrees = Transformer.from_crs(METRIC_CRS, 4326, always_xy=True).transform


class StopList(NamedTuple):
    destination: str
    ids: np.ndarray
    names: np.ndarray
    x: np.ndarray
    y: np.ndarray
    meters: np.ndarray
    windows: dict  # kind of day: minutes when buses leave the first stop, (start, end)
    path: LineString


class Service(NamedTuple):
    """One direction of a line."""

    name: str
    stop_lists: list


class Network(NamedTuple):
    services: list
    unchecked: list  # (name, path) of the lines left out of the search
    places: dict  # stop id: {"lat", "lon"}
    services_at: dict  # stop id: the services that call there
    points: dict  # stop id: Point, in meters


class Moment(NamedTuple):
    minute: int
    days: tuple  # the kinds of the day before, the day itself and the day after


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


def clock(minute):
    return f"{minute // 60 % 24:02}:{minute % 60:02}"


def load_network(folder):
    def read(name):
        return pd.read_csv(folder / name, dtype=str, keep_default_na=False)

    stops = read("stops.csv")
    stops = stops.astype({"lat": float, "lon": float})
    stops["x"], stops["y"] = to_meters(stops["lon"], stops["lat"])
    places = stops.set_index("stop_id")[["lat", "lon"]].to_dict("index")
    line_stops = read("line_stops.csv").astype({"sequence": int, "meters": int})
    line_stops = line_stops.merge(stops, on="stop_id", validate="many_to_one")
    line_stops = line_stops.sort_values("sequence")

    windows = defaultdict(lambda: defaultdict(list))
    for *key, day, start, end in read("line_hours.csv").itertuples(index=False):
        windows[tuple(key)][day].append((minutes(start), minutes(end)))

    in_search = set(line_stops["code"])
    names, paths, unchecked = {}, defaultdict(list), []
    lines = gpd.read_file(folder / "lines.geojson").to_crs(METRIC_CRS)
    for line in lines.itertuples():
        name = line_name(line.number, line.type, line.service)
        if line.code in in_search:
            names[line.code, line.direction] = name
            paths[line.code, line.direction].append(line)
        elif line.day == "U":
            unchecked.append((name, line.geometry))

    stop_lists = defaultdict(list)
    for (*key, pattern), group in line_stops.groupby(["code", "direction", "pattern"]):
        key = tuple(key)
        columns = [
            group[name].to_numpy() for name in ("stop_id", "name", "x", "y", "meters")
        ]
        hours = windows[*key, pattern]
        # Some lines have other streets, and other stops, on Sundays.
        day = "D" if set(hours) == {"D"} else "U"
        options = [path for path in paths[key] if path.day == day] or paths[key]
        # Others have two paths in the same direction, one for each stop list.
        distance = group["meters"].max()
        path = min(options, key=lambda path: abs(path.geometry.length - distance))
        stop_lists[key].append(
            StopList(path.destination, *columns, hours, path.geometry)
        )
    services = [Service(names[key], found) for key, found in stop_lists.items()]
    services_at = defaultdict(list)
    for service in services:
        for stop in {stop for stops in service.stop_lists for stop in stops.ids}:
            services_at[stop].append(service)
    points = dict(zip(stops["stop_id"], gpd.points_from_xy(stops["x"], stops["y"])))
    return Network(services, unchecked, places, services_at, points)


def crosses_water(point, x, y, land):
    """Tell which straight walks, from a point to each (x, y), leave the land."""
    if land is None:
        return np.zeros(len(x), bool)
    ends = np.stack([np.full((len(x), 2), (point.x, point.y)), np.stack([x, y], 1)], 1)
    walks = shapely.linestrings(ends)
    crosses = ~shapely.covers(land, walks)
    outside = shapely.difference(walks[crosses], land)
    crosses[crosses] = shapely.length(outside) > SHORELINE_M
    return crosses


def trip_between(stops, board, alight, cost, walk_from, walk_to):
    return Trip(
        cost,
        stops.names[board],
        stops.names[alight],
        walk_from[board],
        walk_to[alight],
        stops.meters[alight] - stops.meters[board],
        (stops.ids[board], stops.ids[alight]),
    )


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
    return trip_between(stops, board, alight, cost[row, column], walk_from, walk_to)


def calls_at(stops, stop_ids):
    """Tell whether a list has both stops, in this order."""
    board, alight = (np.flatnonzero(stops.ids == stop) for stop in stop_ids)
    return len(board) > 0 and len(alight) > 0 and board[0] < alight[-1]


def passes(path, stop):
    """Return how far along the path, in meters, each time it goes by the stop."""
    corners = get_coordinates(path)
    along = np.append(0, np.hypot(*np.diff(corners, axis=0).T).cumsum())
    positions = np.append(np.arange(0, along[-1], STEP_M), along[-1])
    x, y = (np.interp(positions, along, column) for column in corners.T)
    distance = np.hypot(x - stop.x, y - stop.y)
    near = np.flatnonzero(distance <= max(NEAR_M, distance.min()) + STEP_M / 2)
    each = np.split(near, np.flatnonzero(np.diff(near) > 1) + 1)
    return [positions[pass_[distance[pass_].argmin()]] for pass_ in each]


def route(path, board, alight, bus_m):
    """Return the part of the path between two stops, as [lat, lon] points.

    When the path goes by a stop more than once, choose what best fits the bus distance.
    """
    options = [
        (abs(end - start - bus_m), start, end)
        for start in passes(path, board)
        for end in passes(path, alight)
        if start < end
    ]
    if not options:
        return []
    _, start, end = min(options)
    lon, lat = to_degrees(*get_coordinates(substring(path, start, end)).T)
    return np.column_stack([lat, lon]).round(5).tolist()


def middle_stops(stops, trip):
    """Return the stops where the bus calls during a trip, without its two ends."""
    boards, alights = (np.flatnonzero(stops.ids == stop) for stop in trip.stop_ids)
    # A list can have the same stop twice: the distance by bus tells which one it is.
    board, alight = next(
        (board, alight)
        for board in boards
        for alight in alights
        if board < alight and stops.meters[alight] - stops.meters[board] == trip.bus_m
    )
    return [
        {"stop": stops.names[i], "bus_m": int(stops.meters[i] - stops.meters[board])}
        for i in range(board + 1, alight)
    ]


def windows_around(lists, days):
    """Return the hours of the stop lists in minutes from the start of the day.

    They include the hours of the day before, that can go on past midnight, and of the day
    after, that can start soon after it.
    """
    return join(
        (start + shift, end + shift)
        for stops in lists
        for day, shift in zip(days, (-DAY_MIN, 0, DAY_MIN))
        for start, end in stops.windows[day]
    )


def window_now(service, stop_ids, now):
    """Return the hours of a service between two stops, or None if it is not running."""
    lists = [other for other in service.stop_lists if calls_at(other, stop_ids)]
    windows = windows_around(lists, now.days)
    return next((window for window in windows if is_running(window, now)), None)


def lists_now(service, now):
    """Return the stop lists running now. Between two joined windows none is: return all."""
    running = [stops for stops in service.stop_lists if runs(stops, now)]
    return running or service.stop_lists


def runs(stops, now):
    return any(is_running(window, now) for window in windows_around([stops], now.days))


def is_running(window, now):
    start, end = window
    if start == end:  # a single departure, shown from an hour before
        start -= MAX_GAP_MIN
    return start <= now.minute <= end


def departures(window, now):
    start, end = window
    warn = start != end
    near_start = warn and now.minute - start < WARNING_MIN
    near_end = warn and end - now.minute < WARNING_MIN
    if end - start >= DAY_MIN:  # joined to another day: show only this one
        start, end = max(start, 0), min(end, DAY_MIN)
    all_day = (start, end) == (0, DAY_MIN)
    return {
        "departures": {
            "start": clock(start),
            "end": "24:00" if all_day else clock(end),
        },
        "near_start": near_start,
        "near_end": near_end,
    }


def find(services, origin, destination, now, limit, walk_weight):
    """Return the best option for each line name."""
    best = {}
    for service in services:
        trips = []
        for stops in service.stop_lists:
            trip = best_trip(stops, origin, destination, limit, walk_weight)
            if trip:
                trips.append((not runs(stops, now), trip, stops))
        # The list running now comes first. Between two joined windows none is running.
        for _, trip, stops in sorted(trips, key=lambda option: option[:2]):
            window = window_now(service, trip.stop_ids, now)
            if window:
                if service.name not in best or trip < best[service.name][0]:
                    best[service.name] = (trip, service.name, stops, window)
                break
    return best


def trips_by_boarding(stops, ends, limit, walk_weight, water):
    """Return the best trip from each stop within the limit, in no order."""
    origin, destination = ends
    walk_from = np.hypot(stops.x - origin.x, stops.y - origin.y)
    walk_to = np.hypot(stops.x - destination.x, stops.y - destination.y)
    boards = np.flatnonzero(walk_from <= limit)[:, None]
    alights = np.flatnonzero(walk_to <= limit)
    if not len(boards) or not len(alights):
        return []
    walk = walk_from[boards] + walk_to[alights]
    bus = stops.meters[alights] - stops.meters[boards]
    useful = (boards < alights) & (walk < origin.distance(destination))
    board_water = np.array([stop in water[0] for stop in stops.ids[boards[:, 0]]])
    alight_water = np.array([stop in water[1] for stop in stops.ids[alights]])
    crossings = board_water[:, None].astype(int) + alight_water
    cost = np.where(useful, ACROSS_WATER * crossings + walk_weight * walk + bus, np.inf)
    return [
        trip_between(stops, board, alights[column], costs[column], walk_from, walk_to)
        for board, column, costs in zip(boards[:, 0], cost.argmin(axis=1), cost)
        if np.isfinite(costs[column])
    ]


def boarding_places(network, ends, now, land, limit, walk_weight):
    """Return up to 5 places to get on, the ones across water last.

    Straight walks ignore walls and highways, so the person chooses the place. Each one is
    a list with its main option and the best one of every other line up to 400 m from it.
    """
    ids = np.array(list(network.points))
    points = np.array(list(network.points.values()))

    def across_water(point):
        near = shapely.dwithin(points, point, limit)
        x, y = shapely.get_coordinates(points[near]).T
        return set(ids[near][crosses_water(point, x, y, land)])

    water = [across_water(point) for point in ends]
    found = [
        (trip, service.name, stops, window)
        for service in network.services
        for stops in lists_now(service, now)
        for trip in trips_by_boarding(stops, ends, limit, walk_weight, water)
        if (window := window_now(service, trip.stop_ids, now))
    ]
    found.sort(key=lambda option: option[:2])

    def is_near(option, other):
        a, b = (network.points[trip.stop_ids[0]] for trip, *_ in (option, other))
        return a.distance(b) <= SAME_PLACE_M

    # Each stop is in one place only, so a place never sends people to another one.
    places = []
    for option in found:
        near = [place for place in places if is_near(option, place[0])]
        if near:
            if option[1] not in [name for _, name, _, _ in near[0]]:
                near[0].append(option)
        elif len(places) < MAX_PLACES:
            places.append([option])
    return places


def search(network, origin, destination, time, days, land=None):
    """Return the direct lines between two (lat, lon) points at a time like "10:00".

    `days` are the kinds of the day before the trip, its day and the day after: "U" for
    weekdays, "S" for Saturdays, "D" for Sundays and holidays.
    `land` is Rio and its neighbors, in meters, used to notice walks across water.
    """
    now = Moment(minutes(time), days)
    ends = [Point(to_meters(lon, lat)) for lat, lon in (origin, destination)]
    origin, destination = ends
    limit = MAX_WALK_M
    found = find(network.services, origin, destination, now, limit, WALK_WEIGHT)
    found = sorted(found.values())
    radius, places = None, []
    if found:
        places = boarding_places(network, ends, now, land, limit, WALK_WEIGHT)
    else:
        limit = None
        far = boarding_places(network, ends, now, land, BOARDING_RADIUS_M, ONLY_WALK)
        found = [place[0] for place in far]
        radius = BOARDING_RADIUS_M if found else None
    if not found:
        found = find(network.services, origin, destination, now, np.inf, ONLY_WALK)
        found = sorted(found.values())[:1]

    def has_water(trip):
        stops = [network.points[stop] for stop in trip.stop_ids]
        return any(
            crosses_water(point, [stop.x], [stop.y], land)[0]
            for point, stop in zip(ends, stops)
        )

    def also(trip, name):
        """Name the other lines running now between the same two stops."""
        return sorted(
            {
                service.name
                for service in network.services_at[trip.stop_ids[0]]
                if service.name != name and window_now(service, trip.stop_ids, now)
            }
        )

    def describe(option, check_water=True):
        trip, name, stops, window = option
        board, alight = trip.stop_ids
        path_ends = network.points[board], network.points[alight]
        return {
            "name": name,
            "destination": stops.destination,
            **departures(window, now),
            "long_walk": bool(max(trip.walk_from_m, trip.walk_to_m) > SHORT_WALK_M),
            "board": {"stop": trip.board, "walk_m": round(trip.walk_from_m)},
            "alight": {"stop": trip.alight, "walk_m": round(trip.walk_to_m)},
            "board_at": network.places[board],
            "alight_at": network.places[alight],
            "route": route(stops.path, *path_ends, trip.bus_m),
            "bus_m": int(trip.bus_m),
            "middle_stops": middle_stops(stops, trip),
            "crosses_water": check_water and bool(has_water(trip)),
            "also": also(trip, name) if radius else [],
        }

    names = {name for _, name, _, _ in found}
    unchecked = {
        name
        for name, path in network.unchecked
        if path.distance(origin) <= MAX_WALK_M
        and path.distance(destination) <= MAX_WALK_M
    }
    return {
        "walk_limit_m": limit,
        "boarding_radius_m": radius,
        "order": ORDER if limit else ORDER_BEYOND_LIMIT,
        "lines": [describe(option, check_water=not limit) for option in found],
        "boarding_places": [
            {
                "stop": place[0][0].board,
                "at": network.places[place[0][0].stop_ids[0]],
                "crosses_water": bool(has_water(place[0][0])),
                "lines": [describe(option) for option in place],
            }
            for place in places
            if len(places) > 1
        ],
        "unchecked_lines": sorted(unchecked - names),
    }
