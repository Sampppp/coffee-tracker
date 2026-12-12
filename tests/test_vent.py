import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.vent import VentScraper

FIXTURES = Path(__file__).parent / "fixtures" / "vent"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        if "/store-locations/" not in url:
            content = (FIXTURES / "products.json").read_text()
        else:
            product_id = url.split("/products/", 1)[1].split("/", 1)[0].split("?", 1)[0]
            payload = _payload(product_id)
            content = json.dumps(
                {"data": payload["skus"] if "/skus" in url else payload["product"]}
            )
        return FetchResponse(url=url, status_code=200, html=content, fetched_at=datetime.now(UTC))


def _payload(product_id: str) -> dict:
    return next(
        json.loads(path.read_text())
        for path in FIXTURES.glob("*.json")
        if path.name != "products.json"
        and json.loads(path.read_text())["product"]["id"] == product_id
    )


def scraper() -> VentScraper:
    roaster = Roaster(
        name="Vent Coffee Roasters",
        slug="vent",
        website_url="https://ventcoffee.square.site",
    )
    item = VentScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    data = json.loads((FIXTURES / f"{handle}.json").read_text())
    return ProductPage(
        url=data["product"]["absolute_site_link"],
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_selects_current_single_origins_and_excludes_blends():
    urls = scraper().discover_product_urls()
    assert len(urls) == 11
    assert not any("blend" in url or "camp-vibes" in url for url in urls)


def test_west_java_extracts_three_bags_and_description_metadata():
    result = scraper().parse_product(page("west-java-frinsa-collective-bandung-highlands"))
    assert result.country == "Indonesia"
    assert result.region == "Bandung Highlands"
    assert result.producer == "Frinsa Collective"
    assert result.process_text == "Natural"
    assert result.primary_flavor_text == ["blueberry cobbler", "currants"]
    assert [p.mass_grams for p in result.package_options] == [340, 907, 2268]
    assert result.package_options[0].price == Decimal("24")


def test_yeppo_extracts_producer_varieties_and_altitude_range():
    result = scraper().parse_product(page("ethiopia-yeppo-masha-sheka-zone"))
    assert result.country == "Ethiopia"
    assert result.region == "Yeppo, Masha, Sheka Zone"
    assert result.producer == "Haile Gebreselassie"
    assert result.variety_text == ["Arabica Heirloom"]
    assert result.process_text == "Natural (Sundried)"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1680, 1875)


def test_sold_out_nicaragua_retains_all_package_prices():
    result = scraper().parse_product(page("nicaragua-mierisch-family-finca-la-huella"))
    assert result.country == "Nicaragua"
    assert result.producer == "Mierisch Family"
    assert result.farm_or_station == "Finca La Huella"
    assert result.process_text == "Natural"
    assert len(result.package_options) == 3
    assert all(not p.available for p in result.package_options)


def test_decaf_preserves_natural_and_decaffeination_processes():
    result = scraper().parse_product(page("decaf-ethiopia-mirado-bensa"))
    assert result.country == "Ethiopia"
    assert result.region == "Bensa"
    assert result.farm_or_station == "Mirado"
    assert "Natural" in result.process_text
    assert "UVWV 'American' process decaffeination" in result.process_text


def test_conflicting_barrel_aged_origin_is_null_and_flagged():
    result = scraper().parse_product(page("whiskey-aged-venezuela"))
    assert result.country is None
    assert result.region is None
    assert result.farm_or_station == "Finca La Curva"
    assert result.process_text == "Washed"
    assert result.package_options[0].mass_grams == 113
    assert result.package_options[0].available is False
    assert result.review_issues[0]["field"] == "origin_country"
    assert result.review_issues[0]["values"] == ["Ethiopia", "Venezuela"]


def test_el_salvador_barrel_aged_release_has_explicit_origin_and_region():
    result = scraper().parse_product(page("barrel-aged-el-salvador"))
    assert result.country == "El Salvador"
    assert result.region == "Monte Verde, Santa Ana"
    assert result.process_text == "Natural"
    assert result.package_options[0].mass_grams == 113


def test_sugarcane_decaf_without_base_process_is_flagged():
    result = scraper().parse_product(page("decaf-colombia-huila-pitalito"))
    assert result.producer is None
    assert result.variety_text == []
    assert result.process_text == "EA Sugarcane"
    assert result.review_issues[0]["field"] == "base_process"


def test_empty_variety_label_does_not_capture_the_next_label():
    result = scraper().parse_product(page("mexico-finca-la-laja-huatusco"))
    assert result.producer == "Sampieri Family"
    assert result.variety_text == []
