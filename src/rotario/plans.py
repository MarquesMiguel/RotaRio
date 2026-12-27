"""Read the departures in SMTR's operating plans, which are PDF files."""

import re
from collections import defaultdict
from urllib.request import urlopen

import numpy as np
from pypdf import PdfReader

from rotario.hours import DAYS, PLAN_BANDS
from rotario.published import RAW

# SMTR's operating plans in force, by start date. The page below lists new ones.
PLANS_PAGE = "https://transportes.prefeitura.rio/linhas-de-onibus/"
UPLOADS = "https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026"
PLANS = {
    "2026-12-18": f"{UPLOADS}/12/SPPO-Plano-Operacional-Dezembro-a-partir-do_261218_185317.pdf",
    "2026-08-30": f"{UPLOADS}/10/SISTEMA-RIO-Lote-A2-GTU-Lote-B2-TUSE-A-partir-do-dia-30-de-Agosto-de-2026-Retificado.pdf",
}
# The tables follow the order of DAYS. The plan of 2026-12-18 has no titles, but the one
# of 2026-08-30 does, and the departures of each table are closest to those of the same
# day in the June GTFS. A fourth table is for optional holidays, which are not used.
PLAN_TABLES = 4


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
