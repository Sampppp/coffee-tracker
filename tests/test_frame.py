from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.frame import FrameScraper

FIXTURES = Path(__file__).parent / "fixtures" / "frame"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "shop.html").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> FrameScraper:
    roaster = Roaster(
        name="Frame Coffee Roasters",
        slug="frame",
        website_url="https://www.framecoffeeroasters.com",
    )
    item = FrameScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://www.framecoffeeroasters.com/shop/p/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blends_and_tote():
    urls = scraper().discover_product_urls()
    assert len(urls) == 4
    assert not any("blend" in url or "tote" in url for url in urls)


def test_ethiopia_extracts_natural_altitude_and_250g_package():
    result = scraper().parse_product(page("spring-bowl-rltkk-4a48k-eyjbm-p6d6b"))
    assert result.country == "Ethiopia"
    assert result.region == "Gedeb, Yirgacheffe"
    assert result.producer == "Worka Chelchele farming community"
    assert result.farm_or_station == "Worka Chelchele washing station"
    assert result.process_text == "Natural"
    assert result.roast_level_text == "light-Medium"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1900, 2300)
    assert result.primary_flavor_text == ["Blood Orange", "Cane Sugar", "Stone Fruit"]
    assert result.package_options[0].mass_grams == 250
    assert result.package_options[0].price == Decimal("24.00")


def test_honduras_extracts_producers_farm_varieties_and_process():
    result = scraper().parse_product(page("spring-bowl-rltkk-4a48k-eyjbm-zcx84"))
    assert result.country == "Honduras"
    assert result.region == "Pacavita"
    assert result.producer == "Silvestre Vasquez and Joel Lopez"
    assert result.farm_or_station == "Los Lesquines"
    assert result.variety_text == ["Bourbon", "Caturra", "Catuai"]
    assert result.process_text == "washed"


def test_sold_out_colombia_retains_price_and_availability():
    result = scraper().parse_product(page("spring-bowl-rltkk-4a48k-eyjbm"))
    assert result.country == "Colombia"
    assert result.region == "Huila"
    assert result.package_options[0].available is False
    assert result.package_options[0].price == Decimal("23.00")


def test_decaf_process_is_normalized_without_losing_decaffeination():
    result = scraper().parse_product(page("golden-mist-cup-weny8-tys2x-3ppgt"))
    assert result.country == "Colombia"
    assert result.region == "Valle del Cauca"
    assert result.process_text == "Washed; decaffeination"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1700, 2100)
    assert result.primary_flavor_text == ["chocolate", "roasted almond", "sugarcane"]


def test_unknown_variety_is_left_for_review():
    result = scraper().parse_product(page("spring-bowl-rltkk-4a48k-eyjbm"))
    assert result.variety_text == []
    assert result.completeness_issues() == [
        {"field": "variety_text", "message": "Missing analytics-required field"}
    ]
