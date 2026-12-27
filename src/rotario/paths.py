"""Compare the paths of the bus lines, and place stops along them."""

import numpy as np
import shapely

NEAR_M = 50  # closer than this is the same street, drawn differently
CHANGED_M = 200
STEP_M = 10


def off_path_m(a, b):
    """Return the longest stretch of one path that lies away from the other, in meters."""
    if shapely.hausdorff_distance(a, b) < 1:  # same drawing; skips the slow part
        return 0
    return max(
        a.difference(b.buffer(NEAR_M)).length, b.difference(a.buffer(NEAR_M)).length
    )


def paths_by_direction(table, code, direction):
    return {
        key: shapely.union_all(group.drop_duplicates().to_numpy())
        for key, group in table.groupby([code, direction])["geometry"]
    }


def is_reversed(a, b):
    """Tell whether one path starts where the other ends."""
    start, end = shapely.get_point(a, [0, -1])
    ends = shapely.get_point(b, [0, -1])
    same_way = shapely.distance([start, end], ends).sum()
    return shapely.distance([end, start], ends).sum() + CHANGED_M < same_way


def positions_on_path(path, stops):
    """Return how far along the path each stop is, in meters, keeping their order.

    Return None if a stop is over 50 m away or the path passes them in another order.
    When the path passes a stop twice, choose what leaves the stops closest to it overall.
    """
    positions = np.append(np.arange(0, path.length, STEP_M), path.length)
    samples = shapely.line_interpolate_point(path, positions)
    # A stop can fall between two samples, so its distance to them is slightly longer.
    limit = np.hypot(NEAR_M, STEP_M / 2)
    index = np.arange(len(positions))
    cost, previous = np.zeros(len(positions)), []
    for stop in stops:
        # For each sample, the cheapest place at or before it for the stop before.
        cheapest = np.minimum.accumulate(cost)
        previous.append(np.maximum.accumulate(np.where(cost == cheapest, index, 0)))
        distance = shapely.distance(samples, stop)
        cost = cheapest + np.where(distance <= limit, distance**2, np.inf)
    if np.isinf(cost.min()):
        return None
    chosen = [cost.argmin()]
    for back in previous[:0:-1]:
        chosen.append(back[chosen[-1]])
    return positions[chosen[::-1]].tolist()
