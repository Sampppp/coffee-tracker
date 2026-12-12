from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.loudn import LoudnScraper

FIXTURES = Path(__file__).parent / "fixtures" / "loudn"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "wp-json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> LoudnScraper:
    roaster = Roaster(
        name="Loud'n Roasted Coffee Roasters",
        slug="loudn",
        website_url="https://loudnroasted.com",
    )
    item = LoudnScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://loudnroasted.com/product/{handle}/",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_selects_nine_single_origin_products():
    assert len(scraper().discover_product_urls()) == 9


def test_brazil_has_one_time_prices_for_both_sizes_and_all_grinds():
    result = scraper().parse_product(page("brazil"))
    assert result.country == "Brazil"
    assert result.region == "Mogiana"
    assert result.roast_level_text == "Dark"
    assert len(result.package_options) == 14
    one_pound = next(p for p in result.package_options if p.mass_grams == 454)
    five_pound = next(p for p in result.package_options if p.mass_grams == 2268)
    assert one_pound.price == Decimal("21.00")
    assert five_pound.price == Decimal("100.00")
    assert {p.grind_option for p in result.package_options} == {
        "Whole Bean",
        "Auto Drip",
        "Chemex",
        "Cold Brew",
        "Espresso",
        "French Press",
        "Pour Over",
    }


def test_indonesia_only_has_one_pound_options():
    result = scraper().parse_product(page("indonesia"))
    assert len(result.package_options) == 7
    assert all(p.mass_grams == 454 for p in result.package_options)
    assert result.process_text == "Wet Hulled"
    assert result.altitude_min_masl == 1400
    assert result.review_issues[0]["field"] == "roast_level"


def test_decaf_has_unresolved_base_process():
    result = scraper().parse_product(page("decaf-colombia-medium-roast"))
    assert result.country == "Colombia"
    assert result.region == "Aponte Village, Nariño"
    assert result.producer == "Inga Indigenous community"
    assert "decaffeination" in result.process_text
    assert result.review_issues[0]["field"] == "base_process"


def test_peru_conflicting_roast_is_null_and_flagged():
    result = scraper().parse_product(page("peru-medium-roast"))
    assert result.roast_level_text is None
    assert result.producer == "Ana Maria Farseque Chinguel"
    assert result.farm_or_station == "La Esperanza & El Laurel"
    assert result.review_issues[0]["values"] == ["Medium", "Light-Medium"]


def test_mexico_extracts_coop_process_altitude_and_roast():
    result = scraper().parse_product(page("mexico"))
    assert result.country == "Mexico"
    assert result.region == "Oaxaca"
    assert result.producer == "La Aurora"
    assert result.process_text == "Fully Washed / Patio Drying"
    assert result.roast_level_text == "Medium-Dark"
    assert result.altitude_min_masl == 1250


def test_tanzania_extracts_estate_and_metadata():
    result = scraper().parse_product(page("tanzanian"))
    assert result.country == "Tanzania"
    assert result.region == "Ngorongoro"
    assert result.producer == "Suhdir family"
    assert result.farm_or_station == "Nitin Estate"
    assert result.process_text == "Fully Washed / Sun Dried"
    assert result.roast_level_text == "Light-Medium"
    assert result.altitude_min_masl == 1600
