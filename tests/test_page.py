"""Opens the page in a browser and uses it like a person would.

The API, the address service and the map images are simulated, with made-up lines, so
the tests do not depend on them. Leaflet, the map library, is the real one, downloaded
from the same address as on the site. The cases and their expected results were approved
by the maintainer on 2026-12-27.
"""

import json
import re
from urllib.parse import parse_qs, unquote_plus

import pytest
from axe_playwright_python.sync_playwright import Axe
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
        "middle_stops": [
            {"stop": f"Primeira da {name} :: Pista Central", "bus_m": 2000},
            {"stop": f"Segunda da {name}", "bus_m": 5000},
        ],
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

# The same answer with two other places to get on. Only the line 902 stops near the second.
PLACES = ANSWER | {
    "boarding_places": [
        {
            "stop": "Praça Um",
            "at": {"lat": -22.924, "lon": -43.231},
            "crosses_water": False,
            "lines": ANSWER["lines"],
        },
        {
            "stop": "Praça Dois :: Norte",
            "at": {"lat": -22.930, "lon": -43.236},
            "crosses_water": False,
            "lines": [
                line("902", "Praia", board_at={"lat": -22.930, "lon": -43.236})
                | {"board": {"stop": "Praça Dois :: Norte", "walk_m": 640}}
            ],
        },
    ],
}
# Known places, in degrees. Niterói is another municipality, across the bay.
MARACANA = (-22.9121, -43.2302)
COPACABANA = (-22.9680, -43.1870)  # some streets from the beach
TIJUCA = (-22.9245, -43.2326)
NITEROI = (-22.8832, -43.1034)
ONLY_RIO = "Por enquanto, só na cidade do Rio"
PHONE = {"width": 375, "height": 812}

# Where a place is on the screen, in pixels.
ON_SCREEN = """async (place) => {
  const { map } = await import("/map.js");
  const { x, y } = map.latLngToContainerPoint(place);
  const box = map.getContainer().getBoundingClientRect();
  return [box.x + x, box.y + y];
}"""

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
        self.has_limit = True  # the file with the limit of the city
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
        elif url == f"{SITE}municipality.geojson" and not self.has_limit:
            route.abort()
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

    def open(self):
        """Open the page and wait until it is ready, with the limit of the city."""
        self.page.goto(SITE)
        expect(self.page.get_by_role("button", name="Buscar linhas")).to_be_enabled()

    def tap(self, place):
        self.page.mouse.click(*self.page.evaluate(ON_SCREEN, place))

    def open_text(self, name):
        """Open one of the texts of the menu."""
        self.page.get_by_role("button", name="Menu").click()
        self.page.get_by_role("button", name=name).click()

    def search(self, origin=ORIGIN["text"], destination=DESTINATION["text"]):
        self.page.goto(SITE, wait_until="domcontentloaded")
        self.page.get_by_label("Origem").fill(origin)
        self.page.get_by_label("Destino").fill(destination)
        self.page.get_by_role("button", name="Buscar linhas").click()

    def sent(self, text):
        """The requests with this text, in the address or in the body."""
        contents = [
            (r, unquote_plus(r.url + (r.post_data or ""))) for r in self.requests
        ]
        return [request for request, content in contents if text in content]

    @property
    def origin(self):
        return self.page.get_by_label("Origem")

    @property
    def destination(self):
        return self.page.get_by_label("Destino")

    @property
    def query(self):
        """What the last search sent to the API."""
        return [r for r in self.requests if r.url == f"{SITE}search"][-1].post_data_json

    @property
    def diagram(self):
        return self.page.get_by_role("region", name="Trajeto da linha")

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


def test_closing_the_diagram_keeps_the_list(site):
    site.search()
    # The lines that stand out come first: 901, 903 and then 902.
    site.items.nth(1).click()

    expect(site.diagram).to_contain_text("903")
    expect(site.diagram).to_contain_text("Embarque da 903")
    site.diagram.get_by_role("button", name="Fechar").click()

    expect(site.diagram).to_be_hidden()
    expect(site.items).to_have_count(3)
    expect(site.items.nth(1)).to_have_attribute("aria-pressed", "true")


def test_another_line_chosen_during_the_animation_replaces_the_first(site):
    site.search()
    site.items.nth(1).click()
    expect(site.page.locator(".flight")).to_have_count(1)
    site.items.nth(2).click()

    expect(site.page.locator(".flight")).to_have_count(1)
    expect(site.page.locator(".flight")).to_have_count(0)
    expect(site.diagram).to_contain_text("902")
    expect(site.diagram).to_contain_text("Segunda da 902")
    expect(site.diagram).not_to_contain_text("903")


@pytest.mark.parametrize("reason", ["less motion", "no route"])
def test_diagram_is_ready_at_once(site, reason):
    if reason == "less motion":
        site.page.emulate_media(reduced_motion="reduce")
    else:
        lines = [line | {"route": []} for line in ANSWER["lines"]]
        site.searches = [(200, ANSWER | {"lines": lines})]
    site.search()
    expect(site.items).to_have_count(3)
    # Read in the same task as the click, before any animation could end.
    texts = site.items.nth(1).evaluate("""(button) => {
      button.click();
      const flights = document.querySelectorAll(".flight").length;
      return [flights, document.getElementById("diagram").textContent];
    }""")

    assert texts[0] == 0
    assert "Segunda da 903" in texts[1]


def test_form_closes_after_the_search_and_opens_again_filled_in(site):
    site.search()
    expect(site.items).to_have_count(3)
    expect(site.page.get_by_label("Origem")).to_be_hidden()

    site.page.get_by_role("button", name="Alterar").click()
    for label, place in (("Origem", ORIGIN), ("Destino", DESTINATION)):
        expect(site.page.get_by_label(label)).to_be_visible()
        expect(site.page.get_by_label(label)).to_have_value(re.compile(place["text"]))


@pytest.mark.parametrize("width", [375, 1280])
def test_line_number_can_be_typed_after_a_failed_search(site, width):
    # The message of a slow or failed search sends people to the tab "Linhas".
    site.searches = [(500, None)]
    site.page.set_viewport_size({"width": width, "height": 800})
    site.search()
    expect(site.status).to_contain_text("não respondeu")
    site.page.get_by_role("button", name="Linhas", exact=True).click()
    site.page.get_by_label("Número da linha").fill("902")

    expect(site.items).to_have_count(1)
    expect(site.items).to_contain_text("902")


def test_missing_destination_opens_the_form(site):
    site.search(origin="uerj", destination="")
    site.items.first.click()

    expect(site.status).to_contain_text("Falta o destino")
    expect(site.page.get_by_label("Destino")).to_be_focused()


@pytest.mark.parametrize("width", [375, 1280])
@pytest.mark.parametrize(
    ("button", "text"),
    [
        ("Sobre a exposição registrada", "vínculo com o Fogo Cruzado ou a Prefeitura"),
        ("Fontes e datas", "Limite da cidade"),
        ("Privacidade", "enviado ao buscador de endereços da prefeitura"),
        ("Sobre o projeto", "hackathon"),
        ("Créditos", "Marcelo Rieke Borges"),
    ],
)
def test_menu_opens_each_text_in_full(site, width, button, text):
    site.page.set_viewport_size({"width": width, "height": 812})
    site.open()
    site.open_text(button)

    expect(site.page.get_by_role("dialog")).to_contain_text(text)
    site.page.keyboard.press("Escape")
    expect(site.page.get_by_role("dialog")).to_be_hidden()
    expect(site.page.get_by_role("button", name="Menu")).to_be_focused()


@pytest.mark.parametrize("width", [375, 1280])
def test_notice_is_on_the_page_before_and_after_a_search(site, width):
    site.page.set_viewport_size({"width": width, "height": 812})
    site.open()
    notice = site.page.get_by_text("Exposição registrada não indica segurança")
    expect(notice.filter(visible=True)).to_be_in_viewport()

    site.search()
    expect(site.items).to_have_count(3)
    expect(notice.filter(visible=True)).to_be_in_viewport()


def test_tap_outside_the_city_says_so_and_marks_nothing(site):
    site.open()
    site.tap(NITEROI)

    expect(site.page.get_by_text(ONLY_RIO)).to_be_visible()
    expect(site.origin).to_have_value("")
    expect(site.destination).to_have_value("")


def test_first_tap_is_the_origin_and_the_second_the_destination(site):
    site.open()
    site.tap(MARACANA)
    expect(site.origin).to_have_value("Ponto no mapa")
    expect(site.destination).to_have_value("")
    site.tap(COPACABANA)
    expect(site.destination).to_have_value("Ponto no mapa")
    expect(site.page.locator(".leaflet-popup")).to_have_count(0)

    site.page.get_by_role("button", name="Buscar linhas").click()
    expect(site.items).to_have_count(3)
    for side, (lat, lon) in (("origin", MARACANA), ("destination", COPACABANA)):
        # A pixel of the map of the whole city is some 100 m.
        assert site.query[side] == pytest.approx({"lat": lat, "lon": lon}, abs=0.002)


def test_double_tap_zooms_and_marks_nothing(site):
    site.open()
    site.page.mouse.dblclick(*site.page.evaluate(ON_SCREEN, MARACANA))
    site.page.wait_for_timeout(1_000)  # longer than the page waits for a second tap

    expect(site.origin).to_have_value("")
    expect(site.destination).to_have_value("")


def test_third_tap_asks_which_place_to_change(site):
    site.open()
    site.tap(MARACANA)
    site.tap(COPACABANA)
    site.tap(TIJUCA)
    site.page.get_by_role("button", name="Trocar a origem").click()
    site.page.get_by_role("button", name="Buscar linhas").click()

    expect(site.items).to_have_count(3)
    for side, (lat, lon) in (("origin", TIJUCA), ("destination", COPACABANA)):
        assert site.query[side] == pytest.approx({"lat": lat, "lon": lon}, abs=0.002)


def test_tap_keeps_an_origin_that_was_only_typed(site):
    site.open()
    site.origin.fill("Madureira")
    site.tap(COPACABANA)

    expect(site.origin).to_have_value("Madureira")
    expect(site.destination).to_have_value("Ponto no mapa")


def test_location_outside_the_city_says_so(site):
    lat, lon = NITEROI
    site.page.add_init_script(
        f"""Object.defineProperty(navigator, "geolocation", {{ value: {{
          getCurrentPosition: (found) => found({{
            coords: {{ latitude: {lat}, longitude: {lon}, accuracy: 10 }} }}),
        }} }});"""
    )
    site.open()
    site.page.get_by_role("button", name="Usar minha localização").click()

    expect(site.status).to_contain_text(ONLY_RIO)
    expect(site.origin).to_have_value("")


def test_map_works_without_the_limit_of_the_city(site):
    message = "A origem fica fora da cidade do Rio de Janeiro."
    site.has_limit = False
    site.searches = [(422, {"detail": message})]
    site.open()
    site.tap(NITEROI)
    expect(site.origin).to_have_value("Ponto no mapa")
    site.tap(COPACABANA)
    expect(site.destination).to_have_value("Ponto no mapa")
    site.page.get_by_role("button", name="Buscar linhas").click()

    expect(site.status).to_have_text(message)


@pytest.mark.parametrize("where", ["list", "map"])
@pytest.mark.parametrize("width", [375, 1280])
def test_another_place_to_get_on_shows_only_its_lines(site, width, where):
    site.page.set_viewport_size({"width": width, "height": 812})
    site.searches = [(200, PLACES)]
    site.search()
    site.page.get_by_role("button", name="Embarcar em outro lugar").click()
    expect(site.items).to_have_count(2)
    expect(site.items.nth(1)).to_contain_text("Praça Dois, Norte")
    expect(site.items.nth(1)).to_contain_text("640 m")
    if where == "list":
        site.items.nth(1).click()
    else:
        site.tap((-22.930, -43.236))

    expect(site.items).to_have_count(1)
    expect(site.items.first).to_contain_text("902")
    site.page.get_by_role("button", name="Ver todas as linhas").click()
    expect(site.items).to_have_count(3)


def test_no_other_place_to_get_on_means_no_button(site):
    site.search()

    expect(site.items).to_have_count(3)
    button = site.page.get_by_role("button", name="Embarcar em outro lugar")
    expect(button).to_have_count(0)


def test_drawer_of_a_phone_opens_and_closes(site):
    site.page.set_viewport_size(PHONE)
    site.open()
    handle = site.page.get_by_role("button", name="Painel")
    expect(site.origin).to_be_visible()
    handle.click()
    expect(site.origin).to_be_hidden()
    handle.press("Enter")
    expect(site.origin).to_be_visible()

    site.tap(MARACANA)
    expect(site.origin).to_be_hidden()
    expect(site.page.get_by_text("Agora, toque no destino")).to_be_visible()
    site.tap(COPACABANA)
    expect(site.destination).to_be_visible()
    expect(site.destination).to_have_value("Ponto no mapa")


def test_drawer_of_a_phone_follows_the_finger(site):
    site.page.set_viewport_size(PHONE)
    site.open()
    box = site.page.get_by_role("button", name="Painel").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    site.page.mouse.move(x, y)
    site.page.mouse.down()
    site.page.mouse.move(x, 700, steps=5)
    site.page.mouse.move(x, 800, steps=5)
    site.page.mouse.up()
    expect(site.origin).to_be_hidden()

    # A finger, unlike a mouse, sends no click after it moves. The next one is of a key.
    handle = site.page.locator("#handle")
    for kind, at in (("pointerdown", 700), ("pointermove", 400), ("pointerup", 400)):
        handle.dispatch_event(kind, {"pointerId": 1, "clientY": at})
    expect(site.origin).to_be_visible()
    handle.press("Enter")
    expect(site.origin).to_be_hidden()


def test_turning_the_phone_keeps_what_matters_in_sight(site):
    # From the west to the east of the city, and its beaches in the south.
    sepetiba, pavuna, prainha = (-22.97, -43.70), (-22.81, -43.36), (-23.04, -43.50)

    def assert_in_sight(*places):
        site.page.wait_for_timeout(500)
        top = site.page.locator("#top").bounding_box()
        drawer = site.page.locator("#drawer").bounding_box()
        for x, y in (site.page.evaluate(ON_SCREEN, place) for place in places):
            assert drawer["x"] + drawer["width"] < x < 812
            assert top["y"] + top["height"] < y < 375

    site.page.set_viewport_size(PHONE)
    site.open()
    site.page.set_viewport_size({"width": 812, "height": 375})
    assert_in_sight(sepetiba, pavuna, prainha, COPACABANA)

    site.page.set_viewport_size(PHONE)
    site.search()
    expect(site.items).to_have_count(3)
    site.page.set_viewport_size({"width": 812, "height": 375})
    assert_in_sight(*((place["lat"], place["lon"]) for place in (ORIGIN, DESTINATION)))


def test_day_and_time_of_a_phone_can_be_changed(site):
    site.page.clock.set_fixed_time("2026-12-27T17:36:00-03:00")
    site.page.set_viewport_size(PHONE)
    site.open()
    expect(site.page.get_by_text("Hoje, 17:36")).to_be_visible()
    expect(site.page.get_by_label("Dia")).to_be_hidden()
    site.page.get_by_role("button", name="Mudar").click()
    site.page.get_by_label("Dia").fill("2026-12-28")
    site.page.get_by_label("Horário").fill("10:00")
    expect(site.page.get_by_text("28/12, 10:00")).to_be_visible()

    site.origin.fill(ORIGIN["text"])
    site.destination.fill(DESTINATION["text"])
    site.page.get_by_role("button", name="Buscar linhas").click()
    expect(site.items).to_have_count(3)
    assert (site.query["date"], site.query["time"]) == ("2026-12-28", "10:00")


def test_every_source_shows_its_credit_and_date(site):
    sources = json.loads((PUBLISHED / "sources.json").read_text())
    site.open()
    site.open_text("Fontes e datas")

    dialog = site.page.get_by_role("dialog")
    for source in sources.values():
        date = source.get("data_date", source["retrieved"])
        expect(dialog).to_contain_text(source["credit"])
        expect(dialog).to_contain_text("/".join(reversed(date.split("-"))))
        expect(dialog).to_contain_text(source["changes"])


def test_first_line_is_on_the_first_screen_of_a_phone(site):
    site.page.set_viewport_size({"width": 375, "height": 812})
    site.search()

    expect(site.items.first).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize("width", [375, 1280])
def test_accessibility_rules(site, width):
    """Automatic rules only: they do not replace a test with a screen reader."""
    site.page.set_viewport_size({"width": width, "height": 812})
    site.page.emulate_media(reduced_motion="reduce")
    site.searches = [(200, PLACES)]
    rules = {"runOnly": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]}

    def check(state):
        results = Axe().run(site.page, options=rules)
        assert not results.response["violations"], state

    site.open()
    check("start")
    site.page.get_by_role("button", name="Menu").click()
    check("menu")
    site.page.get_by_role("button", name="Fontes e datas").click()
    check("sources")
    site.page.keyboard.press("Escape")
    site.tap(NITEROI)
    check("outside the city")
    site.tap(MARACANA)
    check("one place marked")
    site.tap(COPACABANA)
    site.tap(TIJUCA)
    check("which place to change")
    site.search(origin="uerj")
    expect(site.items).to_have_count(2)
    check("choosing a place")
    site.search()
    expect(site.items).to_have_count(3)
    check("list")
    site.page.get_by_role("button", name="Embarcar em outro lugar").click()
    check("places to get on")
    site.page.get_by_role("button", name="Voltar às linhas").click()
    expect(site.items).to_have_count(3)
    site.items.nth(1).click()
    expect(site.diagram).to_be_visible()
    check("line open")
    if width == 375:
        site.diagram.get_by_role("button", name="Fechar").click()
        site.page.get_by_role("button", name="Alterar").click()
    site.page.get_by_role("button", name="Linhas", exact=True).click()
    expect(site.page.get_by_label("Origem")).to_be_hidden()
    expect(site.page.get_by_role("button", name="Alterar")).to_be_hidden()
    check("all the lines")
