"""Work out when the buses leave, from the June GTFS and the current operating plans."""

from itertools import product

import pandas as pd

DAY_MIN = 24 * 60
MAX_GAP_MIN = 60
DAYS = "USD"  # weekday, Saturday and Sunday
# Hours of the time bands in the operating plans.
PLAN_BANDS = [0, 1, 2, 3, 4, 5, 6, 9, 12, 15, 18, 21, 22, 23, 24]
EARLY_BANDS = 6  # up to 6:00, where the hours can also be the end of the day before


def windows(spans):
    """Join spans of minutes that touch or overlap into windows."""
    found = []
    for start, end in sorted(spans):
        if found and start <= found[-1][1]:
            found[-1][1] = max(found[-1][1], end)
        else:
            found.append([start, end])
    return found


def departure_windows(departures):
    """Join fixed departures up to an hour apart. A lone one starts and ends its window."""
    found = []
    for time in sorted(departures):
        if found and time - found[-1][1] <= MAX_GAP_MIN:
            found[-1][1] = time
        else:
            found.append([time, time])
    return found


def join(windows):
    """Join windows up to an hour apart."""
    joined = []
    for start, end in sorted(windows):
        if joined and start - joined[-1][1] <= MAX_GAP_MIN:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return [tuple(window) for window in joined]


def update_hours(june, departures):
    """Correct the June windows with the departures of each time band in the plan.

    Minutes count from the start of the day, and go past 24:00 after midnight.
    """

    def june_hours(start, end):
        return [
            (max(start, first), min(end, last))
            for first, last in june
            if max(start, first) < min(end, last) or start <= first == last < end
        ]

    found = []
    for band, count in enumerate(departures):
        if not count:
            continue
        start, end = (hour * 60 for hour in PLAN_BANDS[band : band + 2])
        kept = june_hours(start, end)
        if band < EARLY_BANDS:
            late = start + DAY_MIN, end + DAY_MIN
            after_midnight = june_hours(*late)
            # Does the day start here, and does the bus go on from the night before?
            starts_the_day = all(departures[band : EARLY_BANDS + 1])
            goes_on = departures[-1] and all(departures[: band + 1])
            if starts_the_day and not goes_on:
                # After a gap in the night, these are the first of the day, not the last.
                after_midnight = [
                    (first - DAY_MIN, last - DAY_MIN) for first, last in after_midnight
                ]
            kept += after_midnight
            runs_late = any(last > DAY_MIN for _, last in june)
            if not starts_the_day or (goes_on and runs_late):
                start, end = late
        found += kept or [(start, end)]
    return join(found)


def line_hours(patterns, trips, frequencies, departures, june_only):
    """List when each stop pattern leaves its first stop, by kind of day.

    The June hours are corrected with the operating plans, except for the lines that the
    plans never cover (`june_only`). Other lines missing from the plans are left out.
    """
    rows = []
    spans = frequencies.groupby("trip_id")[["start", "end"]].agg(list)
    trips = trips.join(spans)
    by_pattern = dict(list(trips.groupby(["code", "direction_id", "stops", "day"])))
    june = set(trips.groupby(["code", "direction_id", "day"]).groups)
    for (key, pattern), day in product(patterns.items(), DAYS):
        group = by_pattern.get((*key, day))
        if group is None:
            # On this day June has only other stops, or no bus at all.
            if (*key[:2], day) in june or (*key, "U") not in by_pattern:
                continue
            found = []
        elif (timed := group.dropna(subset="start")).empty:  # trips with fixed times
            found = departure_windows(group["departure"])
        elif len(timed) < len(group):
            raise ValueError(f"{key[:2]} mixes frequencies and fixed times")
        else:
            found = windows(zip(timed["start"].explode(), timed["end"].explode()))
        if key[0] not in june_only:
            found = update_hours(found, departures[day].get(key[:2], []))
        for start, end in found:
            clock = [f"{time // 60:02}:{time % 60:02}" for time in (start, end)]
            rows.append((*key[:2], pattern, day, *clock))
    columns = ["code", "direction", "pattern", "day", "start", "end"]
    return pd.DataFrame(rows, columns=columns)
