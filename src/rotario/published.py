"""Shared paths, and source credits for the public files."""

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parents[2]
RAW = ROOT / "data" / "raw"
PUBLISHED = ROOT / "published"  # everything here is on the site
MODEL = ROOT / "model"  # public in git, but not on the site

METRIC_CRS = 31983  # SIRGAS 2000 / UTM 23S, in meters


def source(name, item_id, credit, changes, data_date=None):
    entry = {
        "name": name,
        "url": f"https://www.arcgis.com/home/item.html?id={item_id}",
        "credit": credit,
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "retrieved": date.today().isoformat(),
        "changes": changes,
    }
    if data_date:
        entry["data_date"] = data_date
    return entry


def save_sources(entries):
    """Update only the given files, so one download does not erase another's credits."""
    path = PUBLISHED / "sources.json"
    sources = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    text = json.dumps(sources | entries, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
