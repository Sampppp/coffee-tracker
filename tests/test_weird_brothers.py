from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.weird_brothers import ELIGIBLE_HANDLES, WeirdBrothersScraper

FIXTURES = Path(__file__).parent / "fixtures" / "weird_brothers"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> WeirdBrothersScraper:
    roaster = Roaster(
        name="Weird Brothers Coffee",
        slug="weird-brothers",
        website_url="https://weirdbrothers.com",
    )
    item = WeirdBrothersScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://weirdbrothers.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_sampler_box():
    urls = scraper().discover_product_urls()
    assert len(urls) == 5
    assert not any("sampler" in url for url in urls)


def test_peru_extracts_producer_farm_variety_and_six_packages():
    result = scraper().parse_product(page("peru-copy"))
    assert result.country == "Peru"
    assert result.region == "Joen, Cajamarca"
    assert result.producer == "Gilmer Mejia"
    assert result.farm_or_station == "Finca Ecológica Agua Colorada"
    assert result.variety_text == ["Gesha"]
    assert result.process_text == "Washed"
    assert result.roast_level_text == "Light-Medium"
    assert len(result.package_options) == 6
    assert all(p.mass_grams == 340 for p in result.package_options)
    assert result.package_options[0].price == Decimal("29.95")


def test_costa_rica_has_three_sizes_across_six_grinds():
    result = scraper().parse_product(page("costa-rica"))
    assert result.country == "Costa Rica"
    assert result.region == "Moravia, Central Valley"
    assert result.process_text == "Honey"
    assert len(result.package_options) == 18
    assert {p.mass_grams for p in result.package_options} == {340, 907, 2268}
    assert result.variety_text == []


def test_ethiopia_process_conflict_is_preserved_and_flagged():
    result = scraper().parse_product(page("ethiopia-yirgacheffe"))
    assert result.process_text == "Natural"
    assert result.review_issues[0]["field"] == "base_process"
    assert "depulped" in result.review_issues[0]["message"]


def test_tanzania_southern_blend_is_not_treated_as_botanical_variety():
    result = scraper().parse_product(page("tanzania"))
    assert result.region == "Southern Blend"
    assert result.variety_text == []
    assert result.process_text == "Washed"
    assert result.review_issues[0]["field"] == "region"


def test_bolivia_extracts_written_roast_process_and_flavors():
    result = scraper().parse_product(page("bolivia"))
    assert result.country == "Bolivia"
    assert result.region == "Caranavi"
    assert result.process_text == "Washed"
    assert result.roast_level_text == "Medium"
    assert result.primary_flavor_text == ["Citrus zest", "hazelnut", "sweet caramel"]


def test_all_variants_are_currently_available():
    for handle in ELIGIBLE_HANDLES:
        result = scraper().parse_product(page(handle))
        assert all(p.available for p in result.package_options)
