from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage, extract_json_ld
from scrapers.roasters.warka_coffee import WarkaCoffeeScraper

FIXTURES = Path(__file__).parent / "fixtures" / "warka_coffee"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "shop.html").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> WarkaCoffeeScraper:
    roaster = Roaster(
        name="Warka Coffee",
        slug="warka-coffee",
        website_url="https://www.warkacoffee.com",
    )
    return WarkaCoffeeScraper(roaster, FixtureClient())


def page(handle: str) -> ProductPage:
    html = (FIXTURES / f"{handle}.html").read_text()
    return ProductPage(
        url=f"https://www.warkacoffee.com/products/{handle}",
        html=html,
        structured_data=extract_json_ld(html),
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blends_sets_espresso_and_green_coffee():
    urls = scraper().discover_product_urls()
    assert len(urls) == 4
    assert {url.rsplit("/", 1)[-1] for url in urls} == {
        "yirgacheffe-washed",
        "sidama-washed",
        "guji-natural",
        "limu-jimma-washed",
    }


def test_guji_expands_processes_with_independent_prices():
    products = scraper().parse_products(page("guji-natural"))
    assert [product.name for product in products] == ["Guji (Natural)", "Guji (Washed)"]
    natural, washed = products
    assert natural.country == "Ethiopia"
    assert natural.region == "Guji, Hambela"
    assert natural.process_text == "Natural; Natural, extended raised-bed drying"
    assert natural.variety_text == ["Indigenous Ethiopian landraces"]
    assert natural.primary_flavor_text == ["Blueberry", "Ripe strawberry", "Cocoa nib"]
    assert natural.roast_level_text == "Light"
    assert natural.product_url.endswith("?process=natural")
    assert washed.product_url.endswith("?process=washed")
    assert [p.price for p in natural.package_options] == [
        Decimal("19.99"),
        Decimal("22.99"),
        Decimal("111.95"),
    ]
    assert [p.price for p in washed.package_options] == [
        Decimal("17.99"),
        Decimal("21.99"),
        Decimal("99.95"),
    ]
    assert {p.mass_grams for p in natural.package_options} == {340, 454, 2268}


def test_yirgacheffe_has_two_processes_and_four_sizes_each():
    products = scraper().parse_products(page("yirgacheffe-washed"))
    assert len(products) == 2
    assert all(len(product.package_options) == 4 for product in products)
    assert {p.mass_grams for p in products[0].package_options} == {340, 454, 907, 2268}
    assert products[0].variety_text == ["Indigenous Ethiopian landraces"]


def test_single_process_product_stays_one_release():
    products = scraper().parse_products(page("limu-jimma-washed"))
    assert len(products) == 1
    assert products[0].name == "Limu Jimma (Washed)"
    assert products[0].roast_level_text == "Medium"


def test_sidama_retains_74_series_as_a_separate_written_varietal():
    products = scraper().parse_products(page("sidama-washed"))
    assert products[0].variety_text == ["Indigenous Ethiopian landraces", "74 series"]
    assert products[0].roast_level_text == "Light–Medium"
