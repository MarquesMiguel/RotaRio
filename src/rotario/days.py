"""Tell which kind of day a date is for the buses: weekday, Saturday or Sunday."""

from datetime import timedelta

NAMES = {"U": "dia útil", "S": "sábado", "D": "domingo"}
# Buses of the day before may still be running until this time.
NIGHT_END = "06:00"

# SMTR's June GTFS gives these holidays the service of a Sunday. The city had not
# published its 2027 calendar yet, so these are the same holidays on their 2027 dates.
# Add the next year before it starts.
HOLIDAYS = {
    "2026-12-25": "Natal",
    "2027-01-01": "Confraternização Universal",
    "2027-01-20": "São Sebastião",
    "2027-02-08": "Carnaval",
    "2027-02-09": "Carnaval",
    "2027-03-26": "Sexta-feira Santa",
    "2027-04-21": "Tiradentes",
    "2027-04-23": "São Jorge",
    "2027-05-01": "Dia do Trabalho",
    "2027-05-27": "Corpus Christi",
    "2027-09-07": "Independência do Brasil",
    "2027-10-12": "Nossa Senhora Aparecida",
    "2027-11-02": "Finados",
    "2027-11-15": "Proclamação da República",
    "2027-11-20": "Dia da Consciência Negra",
    "2027-12-25": "Natal",
}
# "Ponto facultativo", declared by the city each time: Decreto Rio 59.103, 2026-12-17.
# https://diariodorio.com/rio-de-janeiro/2026/12/18/servidores-municipais-do-rio-terao-dois-feriadoes-de-quatro-dias-no-natal-e-no-ano-novo.html
OPTIONAL_HOLIDAYS = {"2026-12-24", "2026-12-31"}


def day_type(date):
    """Return "U" for a weekday, "S" for a Saturday, "D" for a Sunday or a holiday."""
    if date.isoformat() in HOLIDAYS:
        return "D"
    return {5: "S", 6: "D"}.get(date.weekday(), "U")


def days_around(date):
    """Return the kinds of the day before, the day itself and the day after."""
    return tuple(day_type(date + timedelta(days)) for days in (-1, 0, 1))


def describe_day(date, time):
    """Say in words which hours a search uses, to show them to the person."""
    before, today, _ = days_around(date)
    return {
        "hours": NAMES[today],
        "holiday": HOLIDAYS.get(date.isoformat(), ""),
        "optional": date.isoformat() in OPTIONAL_HOLIDAYS,
        "night_of": NAMES[before] if time < NIGHT_END and before != today else "",
    }
