from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.grace_street_coffee import GraceStreetCoffeeScraper

FIXTURES = Path(__file__).parent / "fixtures" / "grace_street_coffee"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "coffee.html").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> GraceStreetCoffeeScraper:
    roaster = Roaster(
        name="Grace Street Coffee",
        slug="grace-street-coffee",
        website_url="https://www.gracestcoffee.com",
    )
    return GraceStreetCoffeeScraper(roaster, FixtureClient())


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://www.gracestcoffee.com/shop/p/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blends_gifts_and_roasters_choice_subscriptions():
    urls = scraper().discover_product_urls()
    assert len(urls) == 10
    assert any("finca-los-naranjos-gesha" in url for url in urls)
    assert not any("blend" in url for url in urls)
    assert not any("gift" in url for url in urls)
    assert not any("subscription" in url for url in urls)


def test_gesha_extracts_two_retail_sizes_and_source_metadata():
    result = scraper().parse_product(page("finca-los-naranjos-gesha"))
    assert result.country == "El Salvador"
    assert result.region == "Apaneca"
    assert result.farm_or_station == "Finca Los Naranjos"
    assert result.variety_text == ["Gesha"]
    assert result.process_text == "Natural"
    assert result.altitude_min_masl == 1750
    assert result.primary_flavor_text == ["Amaretto", "Dried Florals", "Vanilla"]
    assert [(p.mass_grams, p.price) for p in result.package_options] == [
        (340, Decimal("36.00")),
        (2268, Decimal("230.00")),
    ]
    assert all(package.available for package in result.package_options)
    assert result.package_options[0].external_variant_id == "efcb785d-32ef-4dd3-a2ac-fa24210c99d5"


def test_sumatra_maps_to_indonesia_and_preserves_multiple_varieties():
    result = scraper().parse_product(page("asman-gayo-mill-washed"))
    assert result.country == "Indonesia"
    assert result.region == "Aceh, Sumatra"
    assert result.farm_or_station == "Asman Gayo Mill"
    assert result.variety_text == ["Ateng", "Bor Bor", "Catimor", "Timor"]
    assert result.process_text == "Washed"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1300, 1650)


def test_dark_honey_and_unicode_region_are_retained():
    result = scraper().parse_product(page("dung-kno-dark-honey"))
    assert result.country == "Vietnam"
    assert result.region == "Đưng K'Nớ Commune, Lâm Đồng"
    assert result.variety_text == ["Catimor"]
    assert result.process_text == "Dark Honey"


def test_possible_farm_varieties_are_not_guessed_for_coferment():
    result = scraper().parse_product(page("sebastan-ramrez-cinnamon"))
    assert result.variety_text == []
    assert result.process_text == "Cinnamon Co-Fermented Honey"
    assert result.completeness_issues()[0]["field"] == "variety_text"


def test_missing_variety_is_flagged_without_discarding_other_complete_fields():
    result = scraper().parse_product(page("ayla-bombe-gr-1"))
    assert result.variety_text == []
    assert result.country == "Ethiopia"
    assert result.process_text == "Natural"
    assert result.completeness_issues()[0]["field"] == "variety_text"


def test_peach_coferment_does_not_require_tasting_notes():
    result = scraper().parse_product(page("sebastan-ramrez-peach"))
    assert result.country == "Colombia"
    assert result.farm_or_station == "Fincas El Placer"
    assert result.variety_text == ["Caturra"]
    assert result.process_text == "Black Honey / Co-Fermented"
    assert result.primary_flavor_text == []
    assert result.package_options[0].mass_grams is None
    assert result.completeness_issues()[0]["field"] == "package_options"
