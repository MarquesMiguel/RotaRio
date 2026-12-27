"""Opens the page in a browser and uses it like a person would.

The API, the address service and the map images are simulated, with made-up lines, so
the tests do not depend on them. Leaflet, the map library, is the real one, downloaded
from the same address as on the site. The cases and their expected results were approved
by the maintainer on 2026-12-27.
"""

import re
from urllib.parse import parse_qs, unquote_plus

import pytest
from playwright.sync_api import expect, sync_playwright

from rotario.published import PUBLISHED, ROOT

SITE = "http://rotario.test/"
# What the page is allowed to load and to talk to, as on the site.
[POLICY] = re.findall(
    r"value: \"(default-src .*)\"", (ROOT / "render.yaml").read_text()
)
ORIGIN = {"text": "Rua Conde de Bonfim, 100", "lat": -22.925312, "lon": -43.232512}
DESTINATION = {"text": "Avenida Rio Branco, 156", "lat": -22.906812, "lon": -43.177012}
# The real answer of the city's service on 2026-12-27: the same street in two places.
AVENIDA = {"text": "Avenida Maracanã", "type": "StreetName"}
STREETS = [
    AVENIDA | {"area": "Maracanã", "lat": -22.91785, "lon": -43.23142},
    AVENIDA | {"area": "Tijuca", "lat": -22.93360, "lon": -43.24315},
]


def path(number, destination, points):
    properties = {"code": number, "number": number, "service": "", "type": "regular"}
    properties |= {"operator": "", "direction": "0", "destination": destination}
    return {
        "type": "Feature",
        "properties": properties | {"day": "U", "status": "same"},
        "geometry": {"type": "LineString", "coordinates": points},
    }


# Each line goes on well beyond the trip, which is only its middle part.
PATHS = {
    "type": "FeatureCollection",
    "features": [
        path("901", "Centro", [[-43.26, -22.94], [-43.23, -22.92], [-43.16, -22.90]]),
        path("902", "Praia", [[-43.26, -22.95], [-43.23, -22.93], [-43.16, -22.91]]),
        path("903", "Porto", [[-43.26, -22.93], [-43.23, -22.91], [-43.16, -22.89]]),
    ],
}


def line(name, destination, **marks):
    board, alight = {"lat": -22.924, "lon": -43.231}, {"lat": -22.907, "lon": -43.178}
    return {
        "name": name,
        "destination": destination,
        "departures": {"start": "05:00", "end": "23:00"},
        "near_start": False,
        "near_end": False,
        "long_walk": False,
        "board": {"stop": f"Embarque da {name}", "walk_m": 120},
        "alight": {"stop": f"Desembarque da {name}", "walk_m": 80},
        "board_at": board,
        "alight_at": alight,
        "route": [[*board.values()], [*alight.values()]],
        "bus_m": 7000,
        "crosses_water": False,
        "also": [],
        "band": 2,
        "lowest": False,
        "shortest": False,
    } | marks


ANSWER = {
    "walk_limit_m": 1000,
    "boarding_radius_m": None,
    "order": "",
    "lines": [
        line("901", "Centro", band=1, lowest=True),
        line("902", "Praia"),
        line("903", "Porto", shortest=True),
    ],
    "boarding_places": [],
    "unchecked_lines": [],
    "day": {"hours": "dia útil", "holiday": "", "optional": False, "night_of": ""},
}


# The number of points drawn on the map, once it is over a limit.
DRAWN = """(limit) => {
  let drawn = 0;
  for (const canvas of document.querySelectorAll("#map canvas")) {
    const size = [canvas.width, canvas.height];
    const { data } = canvas.getContext("2d").getImageData(0, 0, ...size);
    drawn += data.filter((value, i) => i % 4 === 3 && value).length;
  }
  return drawn > limit && drawn;
}"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        yield playwright.chromium.launch()


class Site:
    """The page open in a browser, with every other service simulated."""

    def __init__(self, page):
        self.page = page
        self.requests = []
        self.searches = [(200, ANSWER)]  # the last one repeats
        self.paths = "ready"  # or "late" or "missing"
        self.waiting = []
        self.blocked = []  # by the policy above
        page.on("console", self.keep_blocked)
        page.route("**/*", self.answer)

    def answer(self, route):
        request = route.request
        self.requests.append(request)
        url = request.url
        if url.startswith("https://unpkg.com/"):
            route.continue_()
        elif not url.startswith(SITE):
            if "findAddressCandidates" in url:
                route.fulfill(json=self.find_address(request))
            else:
                route.abort()  # images of the map
        elif url == f"{SITE}search":
            more = len(self.searches) > 1
            status, body = self.searches.pop(0) if more else self.searches[0]
            route.fulfill(status=status, json=body)
        elif url == f"{SITE}health":
            route.fulfill(json=None)
        elif url == f"{SITE}lines.geojson":
            if self.paths == "late":
                self.waiting.append(route)
            elif self.paths == "missing":
                route.abort()
            else:
                route.fulfill(json=PATHS)
        else:
            file = PUBLISHED / (url.removeprefix(SITE) or "index.html")
            route.fulfill(path=file, headers={"Content-Security-Policy": POLICY})

    def keep_blocked(self, message):
        if "Content Security Policy" in message.text:
            self.blocked.append(message.text)

    def find_address(self, request):
        [text] = parse_qs(request.post_data)["SingleLine"]
        candidates = []
        for place in (ORIGIN, DESTINATION, *STREETS):
            if place["text"] == text:
                attributes = {"Addr_type": place.get("type", "PointAddress")}
                attributes |= {"StAddr": text, "Nbrhd": place.get("area", "Bairro")}
                location = {"x": place["lon"], "y": place["lat"]}
                candidates.append({"attributes": attributes, "location": location})
        return {"candidates": candidates}

    def search(self, origin=ORIGIN["text"]):
        self.page.goto(SITE, wait_until="domcontentloaded")
        self.page.get_by_label("Origem").fill(origin)
        self.page.get_by_label("Destino").fill(DESTINATION["text"])
        self.page.get_by_role("button", name="Buscar linhas").click()

    def sent(self, text):
        """The requests with this text, in the address or in the body."""
        contents = [
            (r, unquote_plus(r.url + (r.post_data or ""))) for r in self.requests
        ]
        return [request for request, content in contents if text in content]

    @property
    def items(self):
        return self.page.locator("#list button")

    @property
    def status(self):
        return self.page.get_by_role("status")

    def wait_until_drawn(self, more_than=0):
        """Wait for the map to have more points drawn on it, and return how many."""
        return self.page.wait_for_function(DRAWN, arg=more_than).json_value()


@pytest.fixture
def site(browser):
    page = browser.new_page()
    page.set_default_timeout(10_000)
    site = Site(page)
    yield site
    page.close()
    assert not site.blocked


def test_list_starts_with_the_lowest_recorded_exposure(site):
    site.search()

    expect(site.items).to_have_count(3)
    expect(site.items.first).to_contain_text("901")
    expect(site.items.first).to_contain_text("Menor exposição registrada")
    expect(site.items.first).to_have_attribute("aria-pressed", "true")


def test_only_the_line_chosen_is_marked(site):
    site.search()
    site.items.nth(1).click()

    expect(site.items.nth(1)).to_have_attribute("aria-pressed", "true")
    expect(site.page.locator("#list [aria-pressed=true]")).to_have_count(1)


def test_search_tries_again_while_the_api_wakes_up(site):
    site.searches = [(503, None), (200, ANSWER)]
    site.search()

    expect(site.items).to_have_count(3, timeout=10_000)


def test_error_of_the_api_is_explained(site):
    site.searches = [(500, None)]
    site.search()

    expect(site.status).to_contain_text(
        "A busca de linhas não respondeu. Tente de novo."
    )
    expect(site.items).to_have_count(0)


def test_place_outside_the_city_shows_the_message_of_the_api(site):
    message = "A origem fica fora da cidade do Rio de Janeiro."
    site.searches = [(422, {"detail": message})]
    site.search()

    expect(site.status).to_have_text(message)
    expect(site.items).to_have_count(0)


def test_phone_does_not_scroll_sideways(site):
    site.page.set_viewport_size({"width": 375, "height": 812})
    site.search()

    expect(site.items).to_have_count(3)
    widths = "e => [e.scrollWidth, e.clientWidth]"
    for selector in ("html", "#panel"):
        content, visible = site.page.locator(selector).evaluate(widths)
        assert content <= visible, selector


def test_addresses_and_places_are_never_in_a_url(site):
    site.search()
    expect(site.items).to_have_count(3)

    urls = [unquote_plus(request.url) for request in site.requests]
    for place in (ORIGIN, DESTINATION):
        for private in (place["text"], str(place["lat"]), str(place["lon"])):
            assert not [url for url in urls if private in url]
    [sent] = [r.post_data_json for r in site.requests if r.url == f"{SITE}search"]
    for side, place in (("origin", ORIGIN), ("destination", DESTINATION)):
        assert sent[side] == {"lat": place["lat"], "lon": place["lon"]}


def test_search_works_before_the_paths_of_the_lines_arrive(site):
    site.paths = "late"
    site.search()

    expect(site.items).to_have_count(3)
    expect(site.items.first).to_have_attribute("aria-pressed", "true")
    trip_only = site.wait_until_drawn()

    [route] = site.waiting
    route.fulfill(json=PATHS)
    expect(site.page.get_by_label("Número da linha")).to_be_enabled()
    # The rest of the line chosen, before and after the trip, is now on the map.
    site.wait_until_drawn(more_than=trip_only)
    expect(site.items).to_have_count(3)


def test_search_works_without_the_paths_of_the_lines(site):
    site.paths = "missing"
    site.search()

    expect(site.items).to_have_count(3)
    site.page.get_by_role("button", name="Linhas", exact=True).click()
    expect(site.status).to_have_text(
        "Não foi possível carregar o mapa das linhas. Recarregue a página."
    )


def test_street_without_a_number_goes_to_the_address_service(site):
    site.search(origin="Avenida Maracanã")

    expect(site.items).to_have_count(2)
    expect(site.items.nth(0)).to_contain_text("Maracanã")
    expect(site.items.nth(1)).to_contain_text("Tijuca")
    assert len(site.sent("Avenida Maracanã")) == 1


def test_the_only_place_with_a_name_is_confirmed_before_the_search(site):
    site.search(origin="uerj")

    expect(site.items).to_have_count(2)  # the stop and the search for an address
    expect(site.items.first).to_contain_text("Maracanã")
    assert not [r for r in site.requests if r.url == f"{SITE}search"]
    site.items.first.click()

    expect(site.items.first).to_contain_text("Menor exposição registrada")


def test_name_not_found_goes_to_the_address_service(site):
    site.search(origin="xyzabc")

    expect(site.items).to_have_count(1)
    expect(site.items.first).to_contain_text("Procurar no Photon")
    assert len(site.sent("xyzabc")) == 1


def test_very_short_text_asks_for_more_letters(site):
    site.search(origin="ma")

    expect(site.status).to_contain_text("pelo menos 3 letras")
    expect(site.items).to_have_count(0)
    assert not [r for r in site.requests if "findAddressCandidates" in r.url]


def test_text_of_a_name_found_leaves_the_browser_only_if_asked(site):
    site.search(origin="Madureira")

    expect(site.items.first).to_contain_text("Ponto aproximado do bairro")
    expect(site.items.last).to_contain_text("Procurar como endereço")
    assert not site.sent("Madureira")
    site.items.last.click()

    expect(site.items.first).to_contain_text("Procurar no Photon")
    [request] = site.sent("Madureira")
    assert "findAddressCandidates" in request.url
