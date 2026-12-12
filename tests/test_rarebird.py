from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.rarebird import RareBirdScraper

FIXTURES = Path(__file__).parent / "fixtures" / "rarebird"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "coffee.html").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> RareBirdScraper:
    roaster = Roaster(
        name="Rare Bird Coffee Roasters",
        slug="rarebird",
        website_url="https://www.rarebirdcoffee.com",
    )
    item = RareBirdScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://www.rarebirdcoffee.com/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blends_and_instant_coffee():
    urls = scraper().discover_product_urls()
    assert len(urls) == 4
    assert not any("blend" in url or "instant" in url for url in urls)


def test_colombia_extracts_varieties_region_and_actual_variant_records():
    result = scraper().parse_product(page("colombia-la-muralla"))
    assert result.country == "Colombia"
    assert result.region == "San Agustin, Huila"
    assert result.variety_text == ["Caturra", "Castillo", "Colombia", "Pink Bourbon"]
    assert result.process_text == "Washed"
    assert len(result.package_options) == 16
    assert {p.mass_grams for p in result.package_options} == {340, 2268}
    assert not any(p.name.startswith("4.5oz") for p in result.package_options)
    assert result.package_options[0].price == Decimal("23.14")
    assert result.package_options[0].grind_option == "Whole Bean"


def test_india_extracts_chandragiri_and_anaerobic_natural():
    result = scraper().parse_product(page("india-ratnagiri"))
    assert result.country == "India"
    assert result.region == "Karnataka"
    assert result.variety_text == ["Chandragiri"]
    assert result.process_text == "Anaerobic Natural"
    assert result.package_options[0].price == Decimal("25.37")


def test_ethiopia_blank_variety_remains_for_review():
    result = scraper().parse_product(page("ethiopia-tima"))
    assert result.country == "Ethiopia"
    assert result.region == "Tima"
    assert result.variety_text == []
    assert result.process_text == "Washed"


def test_decaf_mountain_water_has_unresolved_base_process():
    result = scraper().parse_product(page("decaf-fortune"))
    assert result.country == "Mexico"
    assert result.region == "Amatenango"
    assert result.process_text == "Mountain Water Decaf"
    assert result.review_issues[0]["field"] == "base_process"
    assert len(result.package_options) == 16
