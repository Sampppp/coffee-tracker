from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage, extract_json_ld
from scrapers.roasters.roasting_plant import RoastingPlantScraper

FIXTURES = Path(__file__).parent / "fixtures" / "roasting_plant"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> RoastingPlantScraper:
    roaster = Roaster(
        name="Roasting Plant Coffee",
        slug="roasting-plant",
        website_url="https://roastingplant.com",
    )
    item = RoastingPlantScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    html = (FIXTURES / f"{handle}.html").read_text()
    return ProductPage(
        url=f"https://roastingplant.com/products/{handle}",
        html=html,
        structured_data=extract_json_ld(html),
        fetched_at=datetime.now(UTC),
    )


def test_discovery_uses_single_origin_tag_and_excludes_blend_gift_and_merchandise():
    urls = scraper().discover_product_urls()
    assert len(urls) == 11
    assert any("pink-bourbon" in url for url in urls)
    assert not any("blend" in url for url in urls)
    assert not any("gift" in url for url in urls)
    assert not any("traveler" in url for url in urls)


def test_pink_bourbon_extracts_origin_process_producer_and_all_grind_variants():
    result = scraper().parse_product(page("guatemala-pink-bourbon-finca-el-aceituno"))
    assert result.country == "Guatemala"
    assert result.region.startswith("Jutiapa")
    assert result.producer == "Celeste Fumagalli"
    assert result.farm_or_station == "Finca El Aceituno"
    assert result.variety_text == ["Pink Bourbon"]
    assert result.process_text == "Anaerobic natural; sun-dried on benches"
    assert result.primary_flavor_text == [
        "Peach",
        "raspberry",
        "orange blossom",
        "cane sugar",
        "tea-like florals",
    ]
    assert len(result.package_options) == 21
    assert {package.mass_grams for package in result.package_options} == {227, 340, 454}
    whole_beans = [p for p in result.package_options if p.grind_option == "Whole Bean"]
    assert [(p.mass_grams, p.price) for p in whole_beans] == [
        (454, Decimal("68.00")),
        (340, Decimal("55.00")),
        (227, Decimal("38.00")),
    ]


def test_sumatra_uses_geographic_normalization_and_top_level_tasting_notes():
    result = scraper().parse_product(page("sumatra-dua-hati"))
    assert result.country == "Indonesia"
    assert result.region.startswith("Aceh")
    assert result.process_text == "Wet-hulled"
    assert result.primary_flavor_text == [
        "All Spice",
        "Toffee",
        "Kiwi",
        "Wild Strawberries",
        "Dark Chocolate",
    ]
    assert result.variety_text == []


def test_conflicting_washed_field_and_natural_narrative_requires_review():
    result = scraper().parse_product(
        page("jamaica-blue-mountain-appleton-rum-barrel-infused-natural")
    )
    assert result.country == "Jamaica"
    assert result.process_text is None
    issue = result.review_issues[0]
    assert issue["field"] == "base_process"
    assert "Fully-washed" in issue["process_field"]
    assert "processed it naturally" in issue["narrative"]


def test_fully_washed_hyphen_variant_is_recognized():
    result = scraper().parse_product(page("guatemala-cooperativa-el-sendero-women-producers"))
    assert result.country == "Guatemala"
    assert result.process_text == "Fully-washed, sun-dried"
    assert not result.review_issues
