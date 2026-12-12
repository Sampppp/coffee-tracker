from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.swings import SwingsScraper

FIXTURES = Path(__file__).parent / "fixtures" / "swings"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> SwingsScraper:
    roaster = Roaster(
        name="Swing's Coffee Roasters",
        slug="swings",
        website_url="https://www.swingscoffee.com",
    )
    item = SwingsScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://www.swingscoffee.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_selects_seven_origins_and_excludes_half_caf_blend():
    urls = scraper().discover_product_urls()
    assert len(urls) == 7
    assert not any(url.endswith("/colombia") for url in urls)
    assert not any("blend" in url for url in urls)


def test_ethiopia_extracts_html_process_producer_mill_and_elevation():
    result = scraper().parse_product(page("ethiopia-bombe"))
    assert result.country == "Ethiopia"
    assert result.region == "Bensa Woreda"
    assert result.producer == "Daye Bensa Coffee"
    assert result.farm_or_station == "Kontama mill"
    assert result.process_text == "Natural"
    assert result.altitude_min_masl == 2050
    assert result.primary_flavor_text == ["Strawberry", "Kiwi", "Lemon creme"]


def test_each_product_has_two_sizes_across_four_grinds():
    result = scraper().parse_product(page("ethiopia-bombe"))
    assert len(result.package_options) == 8
    assert {p.mass_grams for p in result.package_options} == {340, 2268}
    assert {p.grind_option for p in result.package_options} == {
        "Whole Bean",
        "Coarse",
        "Drip",
        "Fine",
    }
    assert result.package_options[0].price == Decimal("23.00")


def test_brazil_regional_blend_remains_single_country_with_natural_process():
    result = scraper().parse_product(page("colombia-50-50-copy"))
    assert result.country == "Brazil"
    assert result.region == "Minas Gerais"
    assert result.process_text == "Natural"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1050, 1250)


def test_flores_extracts_wet_hulled_process_and_medium_roast():
    result = scraper().parse_product(page("flores-komodo-dragon"))
    assert result.country == "Indonesia"
    assert result.region == "Ngada Regency"
    assert result.process_text == "Wet-Hulled"
    assert result.roast_level_text == "Medium"


def test_decaf_colombia_retains_decaffeination_and_flags_base_process():
    result = scraper().parse_product(page("decaf-colombia"))
    assert result.country == "Colombia"
    assert result.region == "Risaralda"
    assert result.process_text == "Sugar Cane Decaf"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1400, 1800)
    assert result.review_issues[0]["field"] == "base_process"


def test_decaf_espresso_conflicting_regions_are_null_and_flagged():
    result = scraper().parse_product(page("decaf-espresso"))
    assert result.country == "Colombia"
    assert result.region is None
    assert result.altitude_min_masl is None
    assert result.altitude_max_masl is None
    assert {issue["field"] for issue in result.review_issues} == {
        "base_process",
        "region",
    }


def test_png_unknown_process_and_variety_remain_for_review():
    result = scraper().parse_product(page("papua-new-guinea-okapa"))
    assert result.country == "Papua New Guinea"
    assert result.region == "Okapa"
    assert result.process_text is None
    assert result.variety_text == []
