"""Checks on the published bus line files. Expected values come from outside the code."""

import geopandas as gpd
import pandas as pd
import pytest
from shapely import LineString

from rotario.lines import describe
from rotario.paths import CHANGED_M, off_path_m
from rotario.published import PUBLISHED


def read(name):
    return pd.read_csv(PUBLISHED / name, dtype=str, keep_default_na=False)


@pytest.fixture
def report():
    return read("divergence.csv")


def by_june(report, code):
    return report[report["june_code"] == code].squeeze()


def by_current(report, code):
    return report[report["current_code"] == code].squeeze()


def test_every_line_is_reported_once(report):
    # 494 rows in the June routes.txt; 501 distinct codes counted by the City Hall server.
    june = report.loc[report["june_code"] != "", "june_code"]
    current = report.loc[report["current_code"] != "", "current_code"]
    assert (len(june), june.nunique()) == (494, 494)
    assert (len(current), current.nunique()) == (501, 501)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        # Diário do Transporte, 2026-10-30.
        ("LECD134", "111"),
        ("LECD136", "164"),
        ("LECD133", "475"),
        ("LECD138", "536"),
        ("LECD150", "453"),
        # Diário do Rio, 2026-07-17, and Portal Flumibuss, 2026-07-19.
        ("SV391", "391"),
        ("LECD149", "SN552"),
    ],
)
def test_renamed_lines_are_matched(report, old, new):
    assert by_june(report, old)["current_code"] == new


@pytest.mark.parametrize("code", ["212", "454", "459"])
def test_lines_created_after_june_are_new(report, code):
    # Diário do Transporte, 2026-10-30: they were LECD155, 153 and 154, absent in June.
    assert by_current(report, code)["status"] == "new"


@pytest.mark.parametrize(
    "code", ["353", "SN353", "391", "796", "798", "799", "SN209", "SN265"]
)
def test_paths_changed_in_july_are_reported(report, code):
    # Diário do Transporte, 2026-07-20, and Diário do Rio, 2026-07-17 (391).
    assert by_current(report, code)["status"] == "path_changed"


STREET = LineString([(0, 0), (2000, 0)])


def detour(length, offset):
    return LineString(
        [
            (0, 0),
            (500, 0),
            (500, offset),
            (500 + length, offset),
            (500 + length, 0),
            (2000, 0),
        ]
    )


def test_long_detour_counts_as_a_change():
    # By hand: 100 + 300 + 100 m lie more than 50 m away from the street.
    distance = off_path_m(STREET, detour(300, 150))
    assert distance == pytest.approx(500, abs=1)
    assert distance > CHANGED_M


def test_short_detour_does_not_count_as_a_change():
    # By hand: 40 + 100 + 40 m.
    distance = off_path_m(STREET, detour(100, 90))
    assert distance == pytest.approx(180, abs=1)
    assert distance <= CHANGED_M


def test_same_street_drawn_40_m_apart_is_not_a_detour():
    assert off_path_m(STREET, LineString([(0, 40), (2000, 40)])) == 0


def test_brt_90_stops_in_order():
    # Confirmed by the maintainer, who knows the line.
    stops = read("line_stops.csv").merge(read("stops.csv"), on="stop_id")
    line = stops[(stops["code"] == "90") & (stops["direction"] == "0")]
    line = line.sort_values("sequence", key=lambda column: column.astype(int))
    names = [name.split(" :: ")[0].split(" - ")[0] for name in line["name"]]
    assert names == [
        "Terminal Aroldo Melodia",
        "Maré",
        "Baixa do Sapateiro",
        "Hospital de Bonsucesso",
        "Fiocruz",
        "Benfica",
        "Vasco da Gama",
        "INTO",
        "Terminal Gentileza",
    ]


@pytest.mark.parametrize(
    ("code", "length"),
    [("217", 11277), ("220", 10778), ("229", 10923), ("415", 25277)],
)
def test_distance_to_the_last_stop_matches_the_official_length(code, length):
    # SMTR, Plano Operacional Consolidado do SPPO, 2026-07-05, column "Ida(m)":
    # https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026/07/Plano-Operacional-Consolidado-do-SPPO-–-05-Julho-2026.pdf
    line = read("line_stops.csv").query("code == @code and direction == '0'")
    assert line["meters"].astype(int).max() == pytest.approx(length, abs=100)


@pytest.mark.parametrize(
    ("code", "note", "expected"),
    [
        # Resolução SMTR 3529/2022 (SN, SP, SV, SR) and 3756/2024 (LECD).
        ("355", "", ("355", "")),
        ("SN355", "", ("355", "Noturno")),
        ("SP485", "", ("485", "Parcial")),
        ("SV319", "", ("319", "Variante")),
        ("SR388", "", ("388", "Rápido")),
        # The number after LECD is only a sequence, so it must not be shown as the line.
        ("LECD126", "649", ("649", "Em teste")),
        ("LECD152", "", ("", "Em teste")),
    ],
)
def test_code_letters_become_words(code, note, expected):
    assert describe(code, note) == expected


def test_unknown_letters_are_an_error():
    with pytest.raises(ValueError, match="XY123"):
        describe("XY123", "")


@pytest.mark.parametrize("code", ["391", "796"])
def test_changed_line_is_on_the_map_but_not_in_the_search(code):
    # They changed in July 2026, so their June stops may be wrong: Diário do Rio,
    # 2026-07-17 (391), and Diário do Transporte, 2026-07-20 (796).
    assert code in set(gpd.read_file(PUBLISHED / "lines.geojson")["code"])
    assert code not in set(read("line_stops.csv")["code"])


def test_night_services_run_only_at_night():
    # Resolução SMTR 3529/2022: they start after 21:00 and end by 7:00.
    hours = read("line_hours.csv")
    night = hours[hours["code"].str.startswith("SN")]
    assert not night.empty

    def after_21h(column):
        time = night[column].str.split(":", expand=True).astype(int)
        return (time[0] * 60 + time[1] - 21 * 60) % (24 * 60)

    start, end = after_21h("start"), after_21h("end")
    assert (start < end).all()
    assert (end <= 10 * 60).all()


def test_two_departures_a_day_are_not_a_continuous_service():
    # Read by hand in the June GTFS: line 899, direction 0, leaves at 05:00 and 16:00 only.
    hours = read("line_hours.csv")
    line = hours[(hours["code"] == "899") & (hours["direction"] == "0")]
    line = line[line["day"] == "U"]
    assert line[["start", "end"]].to_numpy().tolist() == [
        ["05:00", "05:00"],
        ["16:00", "16:00"],
    ]


def test_swapped_direction_ids_are_not_a_change(report):
    # Line 696 to Praia do Dendê is direction 0 in June and 1 in the current layer.
    # Read by hand in both sources: same terminals and same length (30.8 and 33.3 km).
    assert by_current(report, "696")["status"] == "same"
    last = read("line_stops.csv").query("code == '696' and direction == '1'")
    last = last.iloc[last["sequence"].astype(int).argmax()]["stop_id"]
    names = read("stops.csv").set_index("stop_id")["name"]
    assert "Praia do Dendê" in names[last]


def test_overnight_brt_hours_belong_to_the_shorter_stop_pattern():
    # Read by hand in the June GTFS: BRT 60 to Gentileza leaves for 14 stops
    # from 00:06 to 03:56 and for 19 stops the rest of the day. The GTFS writes the hours
    # after midnight as 24:06 and 27:56.
    hours = read("line_hours.csv").query("code == '60' and direction == '0'")
    hours = hours[hours["day"] == "U"]
    stops = read("line_stops.csv").query("code == '60' and direction == '0'")
    served = stops.groupby("pattern").size()
    windows = {
        (start, end): served[pattern]
        for pattern, start, end in hours[["pattern", "start", "end"]].to_numpy()
    }
    assert windows == {("04:00", "24:06"): 19, ("24:06", "27:56"): 14}
