from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.lost_socks import LostSocksScraper

FIXTURES = Path(__file__).parent / "fixtures" / "lost_socks"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> LostSocksScraper:
    roaster = Roaster(
        name="Lost Socks Coffee Roasters",
        slug="lost-socks",
        website_url="https://lostsockroasters.com",
    )
    item = LostSocksScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://lostsockroasters.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blends():
    urls = scraper().discover_product_urls()
    assert len(urls) == 5
    assert not any("blend" in url for url in urls)


def test_aquiares_extracts_complete_metadata_and_ten_packages():
    result = scraper().parse_product(page("gogogu-ethiopia-copy"))
    assert result.country == "Costa Rica"
    assert result.region == "Turrialba"
    assert result.producer == "Diego Robelo"
    assert result.farm_or_station == "Aquiares Estate"
    assert result.variety_text == ["Caturra"]
    assert result.process_text == "Washed"
    assert result.altitude_min_masl == 1200
    assert len(result.package_options) == 10
    assert {p.mass_grams for p in result.package_options} == {283, 2268}
    assert result.package_options[0].price == Decimal("21.00")
    assert all(p.available for p in result.package_options)


def test_el_tempixque_extracts_family_farm_and_varieties():
    result = scraper().parse_product(page("el-tempixque"))
    assert result.country == "Guatemala"
    assert result.region == "Antigua"
    assert result.producer == "The Falla Family"
    assert result.farm_or_station == "Finca El Tempixque"
    assert result.variety_text == ["Bourbon", "Caturra"]
    assert result.altitude_min_masl == 1850


def test_yabitu_washed_and_natural_are_distinct_releases():
    washed = scraper().parse_product(page("yabitu-koba-ethiopia"))
    natural = scraper().parse_product(page("yabitu-koba-ethiopia-copy"))
    assert washed.process_text == "Washed"
    assert natural.process_text == "Natural"
    assert washed.name != natural.name
    assert washed.primary_flavor_text == ["Tamarind", "Oolong", "Clementine"]
    assert natural.primary_flavor_text == ["Fruit Punch", "Lime", "Kiwi"]


def test_decaf_retains_washed_and_sugarcane_decaffeination():
    result = scraper().parse_product(page("madre-laura-decaf-10oz"))
    assert result.country == "Colombia"
    assert result.process_text == "Washed; Sugarcane decaffeination"
    assert result.roast_level_text == "Medium"
    assert result.variety_text == ["Caturra", "Castillo", "Colombia"]


def test_grind_options_are_preserved():
    result = scraper().parse_product(page("yabitu-koba-ethiopia"))
    assert {p.grind_option for p in result.package_options} == {
        "Whole Bean",
        "Espresso",
        "Pour Over",
        "Drip",
        "French Press",
    }
