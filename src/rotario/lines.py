"""Combine SMTR's June GTFS with its current bus layers and report what changed.

The GTFS has the order of the stops, but some paths are out of date. The layers have
the current paths, but not the order of the stops.

Run with: uv run python -m rotario.lines
"""

import json
import re
from collections import defaultdict
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from itertools import product
from urllib.request import urlopen
from zipfile import ZipFile

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pypdf import PdfReader

from rotario.published import METRIC_CRS, PUBLISHED, RAW, save_sources, source

GTFS = "https://dados.mobilidade.rio/gtfs/schedule"
HOSTED = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Hosted"
PATHS = f"{HOSTED}/Rede_%C3%94nibus_SPPO_visualiza%C3%A7%C3%A3o/FeatureServer/1"
STOPS = f"{HOSTED}/Rede_%C3%94nibus_SPPO_2_visualiza%C3%A7%C3%A3o/FeatureServer/0"
# SMTR's operating plans in force, by start date. The page below lists new ones.
PLANS_PAGE = "https://transportes.prefeitura.rio/linhas-de-onibus/"
UPLOADS = "https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026"
PLANS = {
    "2026-12-18": f"{UPLOADS}/12/SPPO-Plano-Operacional-Dezembro-a-partir-do_261218_185317.pdf",
    "2026-08-30": f"{UPLOADS}/10/SISTEMA-RIO-Lote-A2-GTU-Lote-B2-TUSE-A-partir-do-dia-30-de-Agosto-de-2026-Retificado.pdf",
}
PAGE = 1000  # most features the server returns at once
CREDIT = (
    "Secretaria Municipal de Transportes (SMTR), Prefeitura da Cidade do Rio de Janeiro"
)

NEAR_M = 50  # closer than this is the same street, drawn differently
CHANGED_M = 200
TOLERANCE_M = 5
STEP_M = 10
DAY_MIN = 24 * 60
MAX_GAP_MIN = 60
# Weekday, Saturday and Sunday, in the order of the operating plans. The plan of
# 2026-12-18 has no titles, but the one of 2026-08-30 does, and the departures of each
# table are closest to those of the same day in the June GTFS. A fourth table is for
# optional holidays, which are not used.
DAYS = "USD"
PLAN_TABLES = 4
# Hours of the time bands in the operating plans.
PLAN_BANDS = [0, 1, 2, 3, 4, 5, 6, 9, 12, 15, 18, 21, 22, 23, 24]
EARLY_BANDS = 6  # up to 6:00, where the hours can also be the end of the day before

# Resolução SMTR 3529/2022 defines SN, SV, SP and SR; 3756/2024 defines LECD.
# No official meaning was found for ESP: its only line, ESP01, is a direct BRT service.
SERVICES = {
    "": "",
    "SN": "Noturno",
    "SV": "Variante",
    "SVA": "Variante",
    "SVB": "Variante",
    "SP": "Parcial",
    "SPA": "Parcial",
    "SPB": "Parcial",
    "SR": "Rápido",
    "LECD": "Em teste",
    "ESP": "Direto",
}

# Renames missing from SMTR's data. Add one only with a source.
CONFIRMED_RENAMES = {
    # https://diariodorio.com/linha-sv391-ligando-padre-miguel-a-praca-da-republica-passa-a-operar-como-391-a-partir-deste-domingo/
    "SV391": "391",
    # https://portalflumibussrj.com.br/2026/07/19/prefeitura-do-rio-efetiva-linhas-lecds-e-promove-alteracoes-em-19-linhas-a-partir-deste-domingo-19/
    "LECD149": "SN552",
}


def describe(code, note):
    """Return the line number and the kind of service, in words, for an SMTR code."""
    letters, digits = re.fullmatch(r"([A-Z]*)(.*)", code).groups()
    if letters not in SERVICES or not digits.isdigit():
        raise ValueError(f"Unknown line code: {code}")
    if (
        letters == "LECD"
    ):  # its digits are only a sequence; the note has the line number
        digits = re.sub(r"^S[A-Z]+", "", note)
    elif letters == "ESP":
        digits = ""
    return digits, SERVICES[letters]


def off_path_m(a, b):
    """Return the longest stretch of one path that lies away from the other, in meters."""
    if shapely.hausdorff_distance(a, b) < 1:  # same drawing; skips the slow part
        return 0
    return max(
        a.difference(b.buffer(NEAR_M)).length, b.difference(a.buffer(NEAR_M)).length
    )


def download_layer(url, filename):
    def get(path):
        with urlopen(f"{url}{path}", timeout=120) as response:
            return json.load(response)

    count = get("/query?where=1%3D1&returnCountOnly=true&f=json")["count"]
    query = "/query?where=1%3D1&outFields=*&outSR=4326&orderByFields=fid&f=geojson"
    features = []
    for offset in range(0, count, PAGE):
        features += get(f"{query}&resultOffset={offset}")["features"]
    if len({feature["properties"]["fid"] for feature in features}) != count:
        raise RuntimeError(f"{filename}: expected {count} features")
    path = RAW / filename
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    edited = get("?f=json")["editingInfo"]["lastEditDate"] / 1000
    layer = gpd.read_file(path).to_crs(METRIC_CRS)
    return layer, datetime.fromtimestamp(edited, UTC).date().isoformat()


def download_gtfs():
    with urlopen(GTFS, timeout=120) as response:
        edited = parsedate_to_datetime(response.headers["Last-Modified"])
        edited = edited.date().isoformat()
        # The city keeps only the latest file, so a new one must not replace ours.
        path = RAW / f"gtfs-{edited}.zip"
        path.write_bytes(response.read())
    return path, edited


def download_plans():
    """Return the departures of every line in the operating plans, by kind of day."""
    departures = {day: {} for day in DAYS}
    for start, url in PLANS.items():
        path = RAW / f"plan-{start}.pdf"
        with urlopen(url, timeout=120) as response:
            path.write_bytes(response.read())
        text = "\n".join(page.extract_text() for page in PdfReader(path).pages)
        for day in DAYS:
            departures[day] |= read_plan(text, day)
    return departures


def read_plan(text, day="U"):
    """Return the departures in each time band, by line and direction, on a kind of day."""

    def number(value):
        return float(value.replace(".", "").replace(",", "."))

    tables = defaultdict(list)
    row = r"(\S+) .+? (Ida|Volta|Circular) ([\d.]+) (\d.*)"
    for line in text.splitlines():
        found = re.fullmatch(row, " ".join(line.split()))
        if not found:
            continue
        code, way, meters, values = found.groups()
        counts, distances = values.split()[::2], values.split()[1::2]
        trips = [int(count) for count in counts]
        kilometers = [count * number(meters) / 1000 for count in trips]
        if len(trips) != len(PLAN_BANDS) - 1 or not np.allclose(
            kilometers, [number(value) for value in distances], rtol=0, atol=0.1
        ):
            raise ValueError(f"Unexpected numbers in the plan: {line}")
        tables[code, "1" if way == "Volta" else "0"].append(trips)
    if not tables:
        raise ValueError("No line was found in the plan")
    # With a table missing, a line would get the hours of another kind of day.
    if day != "U" and any(len(rows) < PLAN_TABLES for rows in tables.values()):
        raise ValueError("A line is not in every table of the plan")
    return {line: rows[DAYS.index(day)] for line, rows in tables.items()}


def read_gtfs(path):
    """Return the June lines, their trips by kind of day, stop sequences and hours."""
    with ZipFile(path) as archive:

        def table(name, **options):
            with archive.open(f"{name}.txt") as file:
                return pd.read_csv(file, dtype=str, keep_default_na=False, **options)

        lines = table("routes").rename(columns={"route_short_name": "code"})
        calendar = table("calendar").set_index("service_id")
        trips = table("trips").merge(lines[["route_id", "code"]], on="route_id")
        flags = calendar[["monday", "saturday", "sunday"]].set_axis([*DAYS], axis=1)
        if not (flags.astype(int).sum(axis=1) == 1).all():
            raise ValueError("A service runs on more than one kind of day")
        trips["day"] = trips["service_id"].map(flags.idxmax(axis=1))
        columns = ["trip_id", "stop_sequence", "stop_id", "departure_time"]
        columns += ["shape_dist_traveled"]
        times = table("stop_times", usecols=columns)
        frequencies = table("frequencies")
        stops = table("stops")
        points = table("shapes")

    times = times[times["trip_id"].isin(trips["trip_id"])]
    times = times.astype({"stop_sequence": int}).sort_values(
        ["trip_id", "stop_sequence"]
    )
    by_trip = times.groupby("trip_id")
    trips = trips.set_index("trip_id")
    trips["stops"] = by_trip["stop_id"].agg(tuple)
    trips["meters"] = by_trip["shape_dist_traveled"].agg(tuple)
    trips["departure"] = minutes(by_trip["departure_time"].first())

    points = points.astype({"shape_pt_sequence": int})
    points = points.sort_values(["shape_id", "shape_pt_sequence"])
    index, shape_ids = pd.factorize(points["shape_id"])
    coordinates = points[["shape_pt_lon", "shape_pt_lat"]].astype(float).to_numpy()
    shapes = gpd.GeoSeries(
        shapely.linestrings(coordinates, indices=index), index=shape_ids, crs=4326
    ).to_crs(METRIC_CRS)
    trips["geometry"] = trips["shape_id"].map(shapes)

    frequencies["start"] = minutes(frequencies["start_time"])
    frequencies["end"] = minutes(frequencies["end_time"])
    return lines, trips, frequencies, stops.set_index("stop_id")


def minutes(times):
    parts = times.str.split(":", expand=True).astype(int)
    return parts[0] * 60 + parts[1]


def match_codes(june, current):
    """Pair June codes with current ones. Both arguments map each code to its note."""
    gone, added = june.keys() - current.keys(), current.keys() - june.keys()
    renames = CONFIRMED_RENAMES.items()
    renames |= {(note, code) for code, note in current.items()}
    renames |= {(code, note) for code, note in june.items()}
    renames = {(old, new) for old, new in renames if old in gone and new in added}
    pairs = dict(renames)
    if not len(pairs) == len(set(pairs.values())) == len(renames):
        raise ValueError(f"A line has more than one match: {sorted(renames)}")
    return pairs | {code: code for code in june.keys() & current.keys()}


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


def swapped_directions(trips, paths, pairs):
    """Find the June lines whose direction ids, 0 and 1, SMTR has since swapped."""
    june = trips.set_index(["code", "direction_id"])["geometry"].to_dict()
    current = paths.set_index(["servico", "direcao"])["geometry"].to_dict()
    return [
        old
        for old, new in pairs.items()
        if all(
            (old, way) in june
            and (new, way) in current
            and is_reversed(june[old, way], current[new, way])
            for way in "01"
        )
    ]


def compare(june, current, pairs, june_paths, current_paths):
    """Return one row per line, with what happened to it since June."""
    rows = [(old, new) for old, new in pairs.items()]
    rows += [(old, "") for old in june.keys() - pairs.keys()]
    rows += [("", new) for new in current.keys() - set(pairs.values())]

    report = []
    for old, new in rows:
        before = {d: path for (code, d), path in june_paths.items() if code == old}
        after = {d: path for (code, d), path in current_paths.items() if code == new}
        changed = ""
        if not new:
            status = "missing"
        elif not old:
            status = "new"
        elif not before or not after:
            status = "not_compared"
        else:
            both = before.keys() & after.keys()
            changed = round(
                max((off_path_m(before[d], after[d]) for d in both), default=0)
            )
            same = changed <= CHANGED_M and before.keys() == after.keys()
            status = "same" if same else "path_changed"
        number, service = describe(new or old, current.get(new) or june.get(old, ""))
        report.append(
            {
                "june_code": old,
                "current_code": new,
                "number": number,
                "service": service,
                "status": status,
                "off_path_m": changed,
                "june_directions": len(before),
                "current_directions": len(after),
            }
        )
    return pd.DataFrame(report).sort_values(["number", "current_code", "june_code"])


def number_patterns(trips):
    """Number the stop sequences of each line and direction, longest first."""
    numbers = {}
    for key, group in trips.groupby(["code", "direction_id"]):
        patterns = sorted(group["stops"].unique(), key=lambda ids: (-len(ids), ids))
        numbers |= {(*key, ids): number for number, ids in enumerate(patterns, 1)}
    return numbers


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


def meters_on_current_path(patterns, paths, stops):
    """Measure again the stop lists of changed lines whose June stops are all still served.

    A line is left out unless the current paths serve every list, in both directions.
    """
    found = {}
    for code in {code for code, _, _ in patterns}:
        lists = [key for key in patterns if key[0] == code]
        served = {direction for path_code, direction in paths if path_code == code}
        if {direction for _, direction, _ in lists} != served:
            continue
        placed = {}
        for key in lists:
            points = stops.geometry[list(key[2])].tolist()
            options = (positions_on_path(path, points) for path in paths[key[:2]])
            if positions := next(filter(None, options), None):
                placed[key] = [position - positions[0] for position in positions]
        if len(placed) == len(lists):
            found |= placed
    return found


def stop_sequences(patterns, meters, stops, current_stops, current_paths):
    """List each line's stops in order, without those the bus no longer passes.

    `meters` is how far the bus has gone since the first stop of the June list.
    """
    rows = []
    for (code, direction, stop_ids), pattern in patterns.items():
        path = current_paths[code, direction]
        kept = [
            (stop, round(float(distance)))
            for stop, distance in zip(stop_ids, meters[code, direction, stop_ids])
            if stop in current_stops.index
            or path.distance(stops.geometry[stop]) <= NEAR_M
        ]
        rows += [
            (code, direction, pattern, sequence, stop, distance)
            for sequence, (stop, distance) in enumerate(kept, 1)
        ]
    columns = ["code", "direction", "pattern", "sequence", "stop_id", "meters"]
    return pd.DataFrame(rows, columns=columns)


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


def main():
    RAW.mkdir(parents=True, exist_ok=True)

    gtfs, gtfs_date = download_gtfs()
    paths, paths_date = download_layer(PATHS, "bus_paths.geojson")
    current_stops, stops_date = download_layer(STOPS, "bus_stops.geojson")
    june_lines, trips, frequencies, stops = read_gtfs(gtfs)
    departures = download_plans()

    paths["descricao"] = paths["descricao"].fillna("").str.strip()
    current_stops = current_stops.set_index("stop_id")
    stops = gpd.GeoDataFrame(
        stops,
        geometry=gpd.points_from_xy(stops["stop_lon"], stops["stop_lat"], crs=4326),
    ).to_crs(METRIC_CRS)

    june = dict(zip(june_lines["code"], june_lines["route_desc"]))
    current = dict(zip(paths["servico"], paths["descricao"]))
    weekday_paths = paths[paths["tipo_dia"] == "U"]
    current_paths = paths_by_direction(weekday_paths, "servico", "direcao")
    weekday_trips = trips[trips["day"] == "U"]
    pairs = match_codes(june, current)
    swapped = trips["code"].isin(
        swapped_directions(weekday_trips, weekday_paths, pairs)
    )
    trips.loc[swapped, "direction_id"] = trips["direction_id"].map({"0": "1", "1": "0"})
    weekday_trips = trips[trips["day"] == "U"]
    june_paths = paths_by_direction(weekday_trips, "code", "direction_id")
    report = compare(june, current, pairs, june_paths, current_paths)
    report.to_csv(PUBLISHED / "divergence.csv", index=False)

    by_current = report[report["current_code"] != ""].set_index("current_code")
    paths.geometry = paths.simplify(TOLERANCE_M)
    paths = paths.rename(
        columns={
            "servico": "code",
            "direcao": "direction",
            "destino": "destination",
            "consorcio": "operator",
            "tipo_rota": "type",
            "tipo_dia": "day",
        }
    )
    paths = paths.join(by_current[["number", "service", "status"]], on="code")
    columns = ["code", "number", "service", "type", "operator", "direction"]
    columns += ["destination", "day", "status", "geometry"]
    paths[columns].sort_values(["code", "direction"], kind="stable").to_crs(
        4326
    ).to_file(PUBLISHED / "lines.geojson", COORDINATE_PRECISION=5)

    # From here on, June lines carry their current codes.
    trips["code"] = trips["code"].map(pairs)
    patterns = number_patterns(trips)
    not_in_plans = (paths["type"] != "regular") | (paths["operator"] == "MOBI-Rio")
    june_only = set(paths.loc[not_in_plans, "code"])
    hours = line_hours(patterns, trips, frequencies, departures, june_only)
    hours.to_csv(PUBLISHED / "line_hours.csv", index=False)
    running = set(hours["code"])
    stopped = sorted({code for code, _, _ in patterns} - running)
    print("Out of the operating plans:", ", ".join(stopped))

    status = by_current["status"]
    changed = [key for key in patterns if status.get(key[0]) == "path_changed"]
    # Every trip with the same stops has the same distances.
    keys = ["code", "direction_id", "stops"]
    meters = trips.drop_duplicates(keys).set_index(keys)["meters"].to_dict()
    by_direction = weekday_paths.groupby(["servico", "direcao"])["geometry"]
    measured = meters_on_current_path(changed, by_direction.agg(list).to_dict(), stops)
    in_search = {
        key: number
        for key, number in patterns.items()
        if key[0] in running and (status.get(key[0]) == "same" or key in measured)
    }
    # Some lines take other streets, with other stops, on Sundays.
    all_paths = paths_by_direction(paths, "code", "direction")
    sequences = stop_sequences(
        in_search, meters | measured, stops, current_stops, all_paths
    )
    sequences.to_csv(PUBLISHED / "line_stops.csv", index=False)

    used = stops.loc[sorted(sequences["stop_id"].unique())].copy()
    used["in_current_layer"] = used.index.isin(current_stops.index)
    used.update(current_stops[["stop_name", "geometry"]])
    used = used.to_crs(4326)
    pd.DataFrame(
        {
            "stop_id": used.index,
            "name": used["stop_name"].str.strip(),
            "lat": used.geometry.y.round(6),
            "lon": used.geometry.x.round(6),
            "in_current_layer": used["in_current_layer"],
        }
    ).to_csv(PUBLISHED / "stops.csv", index=False)

    def gtfs_source(changes):
        item = "b577e4c4c0924888823b630bbdb2c6fd"
        return source("GTFS do Rio de Janeiro", item, CREDIT, changes, gtfs_date)

    save_sources(
        {
            "lines.geojson": source(
                "Itinerários de Serviços de Ônibus Regulares",
                "1bf2032a693746a68b70c2a3b2544859",
                CREDIT,
                "Contornos simplificados; tipo de serviço por extenso; situação desde o GTFS",
                paths_date,
            ),
            "stops.csv": source(
                "Pontos de Parada da rede de transporte público por ônibus (SPPO)",
                "fd07613c9a1c45299389c0f7cff8e2a0",
                CREDIT,
                "Só paradas usadas em line_stops.csv; as ausentes desta camada vêm do GTFS",
                stops_date,
            ),
            "line_stops.csv": gtfs_source(
                "Só linhas que mantêm as paradas de junho; distâncias das "
                "linhas com caminho alterado medidas em lines.geojson"
            ),
            "line_hours.csv": gtfs_source(
                "Horários de dia útil, sábado e domingo; faixas de partida reunidas e "
                "corrigidas com as partidas por faixa de horário dos planos operacionais"
            )
            | {
                "plans": [
                    {
                        "name": "Plano Operacional",
                        "url": url,
                        "page": PLANS_PAGE,
                        "credit": CREDIT,
                        "data_date": start,
                    }
                    for start, url in PLANS.items()
                ]
            },
            "divergence.csv": gtfs_source("Comparação com lines.geojson"),
        }
    )
    print(report["status"].value_counts().to_string())


if __name__ == "__main__":
    main()
