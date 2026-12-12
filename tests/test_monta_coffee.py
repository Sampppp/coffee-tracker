from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage, SkipProduct, extract_json_ld
from scrapers.roasters.monta_coffee import MontaCoffeeScraper

FIXTURES = Path(__file__).parent / "fixtures" / "monta_coffee"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "coffee.html").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> MontaCoffeeScraper:
    roaster = Roaster(
        name="Monta Coffee Co.",
        slug="monta-coffee",
        website_url="https://montacoffeeco.com",
    )
    return MontaCoffeeScraper(roaster, FixtureClient())


def page(handle: str) -> ProductPage:
    html = (FIXTURES / f"{handle}.html").read_text()
    return ProductPage(
        url=f"https://montacoffeeco.com/products/{handle}",
        html=html,
        structured_data=extract_json_ld(html),
        fetched_at=datetime.now(UTC),
    )


def test_discovery_checks_both_coffee_sections_but_not_mystery_or_tea():
    urls = scraper().discover_product_urls()
    assert "https://montacoffeeco.com/products/pablo-eguiguren-gesha-washed" in urls
    assert "https://montacoffeeco.com/products/colombia-regional-1" in urls
    assert not any("mystery" in url for url in urls)
    assert not any("tea" in url for url in urls)
    assert len(urls) == len(set(urls))


def test_pablo_gesha_extraction_uses_coffee_mass_not_shipping_weight():
    result = scraper().parse_product(page("pablo-eguiguren-gesha-washed"))
    assert result.country == "Ecuador"
    assert result.region == "Loja"
    assert result.producer == "Pablo Eguiguren"
    assert result.farm_or_station == "El Aguacate"
    assert result.altitude_min_masl == 2100
    assert result.variety_text == ["Gesha"]
    assert result.process_text == "Washed"
    assert result.primary_flavor_text == ["Floral", "Apple", "Mandarine"]
    assert len(result.package_options) == 1
    package = result.package_options[0]
    assert package.mass_grams == 150
    assert package.price == Decimal("22.00")
    assert package.external_variant_id == "68892537651506"
    assert package.available
    assert result.general_notes.startswith("Roasted for: Filter\nOur dear friend")


def test_collaboration_does_not_use_country_as_producer():
    result = scraper().parse_product(page("monta-x-kinda-secret-coffee-club"))
    assert result.country == "Ecuador"
    assert result.producer is None
    assert result.farm_or_station == "La Noria"


def test_pink_bourbon_combines_country_metadata_with_written_region():
    result = scraper().parse_product(
        page("colombia-nestor-adrian-lasso-finca-el-diviso-pink-bourbon")
    )
    assert result.country == "Colombia"
    assert result.region == "Bruselas, Huila"
    assert result.producer == "Nestor & Adrian Lasso"
    assert result.farm_or_station == "El Diviso"
    assert result.altitude_min_masl == 1750
    assert result.process_text == "Anaerobic Washed"


def test_mystery_product_is_skipped_instead_of_importing_question_marks():
    with pytest.raises(SkipProduct, match="excluded"):
        scraper().parse_product(page("mystery-coffee-league"))


def test_conflicting_written_countries_are_imported_with_review_issue():
    result = scraper().parse_product(page("yessica-parra-geisha-wased"))
    assert result.country is None
    assert result.review_issues[0]["field"] == "origin_country"
    assert result.review_issues[0]["values"] == ["Ecuador", "Colombia"]


def test_regional_single_origin_is_included_with_varietal_alias_and_large_package():
    result = scraper().parse_product(page("colombia-regional-1"))
    assert result.country == "Colombia"
    assert result.region == "Huila"
    assert result.variety_text == ["Caturra", "Colombia", "Castillo"]
    assert result.producer is None
    assert {package.mass_grams for package in result.package_options} == {250, 2268}


def test_narrative_can_clarify_experimental_base_process():
    result = scraper().parse_product(page("ecuador-finca-aurum-sidra-experimental"))
    assert "Sidra Natural Experimental" in result.process_text
    assert not result.review_issues


def test_unresolved_base_process_is_retained_for_review():
    result = scraper().parse_product(page("colombia-oscar-hernandez-finca-nogales-tabi"))
    assert result.process_text == "Thermal Shock"
    assert result.review_issues[0]["field"] == "base_process"
