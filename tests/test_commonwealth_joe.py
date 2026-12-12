from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.commonwealth_joe import CommonwealthJoeScraper

FIXTURES = Path(__file__).parent / "fixtures" / "commonwealth_joe"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> CommonwealthJoeScraper:
    roaster = Roaster(
        name="Commonwealth Joe Coffee Roasters",
        slug="commonwealth-joe",
        website_url="https://commonwealthjoe.com",
    )
    item = CommonwealthJoeScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://commonwealthjoe.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blends_roasters_choice_and_merchandise():
    urls = scraper().discover_product_urls()
    assert len(urls) == 8
    assert not any("roasters-pick" in url or "blend" in url for url in urls)


def test_shenandoah_has_complete_source_metadata_and_18_variants():
    result = scraper().parse_product(page("shenandoah-spring"))
    assert result.country == "Honduras"
    assert result.region == "Marcala"
    assert result.producer == "Cafe Organico Marcala, S.A. (COMSA)"
    assert result.process_text == "Fully Washed"
    assert result.roast_level_text == "Medium"
    assert result.variety_text == ["Bourbon", "Catuai", "Caturra", "Typica"]
    assert result.altitude_min_masl == 1220
    assert len(result.package_options) == 18
    assert {p.mass_grams for p in result.package_options} == {340, 907, 2268}
    assert result.package_options[0].price == Decimal("18.99")
    assert all(p.available for p in result.package_options)


def test_potomac_extracts_cooperative_region_altitude_and_varieties():
    result = scraper().parse_product(page("potomac-falls"))
    assert result.country == "Peru"
    assert result.region == "Rodriguez de Mendoza, Amazonas"
    assert result.producer == "APROCCURMA"
    assert result.variety_text == ["Catimor", "Caturra", "Pache", "Typica"]
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1500, 1800)


def test_decaf_without_base_process_is_flagged_not_discarded():
    result = scraper().parse_product(page("humpback-hike-decaf"))
    assert result.country == "Nicaragua"
    assert result.process_text == "Decaf"
    assert result.review_issues[0]["field"] == "base_process"
    assert result.variety_text == ["Bourbon", "Catuai", "Caturra"]


def test_blue_ridge_conflicting_regions_and_altitude_are_null():
    result = scraper().parse_product(page("blue-ridge-bluff"))
    assert result.country == "Indonesia"
    assert result.region is None
    assert result.altitude_min_masl is None
    assert result.altitude_max_masl is None
    assert result.process_text == "Wet Hulled"
    assert result.review_issues[0]["values"] == [
        "Kerinci, Gunung Tujuh",
        "Lake Toba, Sumatra",
    ]


def test_gunston_preserves_multi_region_text_and_raw_bourbom_spelling():
    result = scraper().parse_product(page("gunston-willows"))
    assert result.country == "Colombia"
    assert "Antioquia" in result.region and "Santander" in result.region
    assert result.variety_text == ["Caturra", "Typica", "Bourbom"]


def test_yorktown_and_skyline_extract_roast_and_flavors():
    yorktown = scraper().parse_product(page("yorktown-french-roast"))
    skyline = scraper().parse_product(page("skyline-overlook"))
    assert yorktown.roast_level_text == "Dark"
    assert yorktown.primary_flavor_text == ["dark chocolate", "molasses"]
    assert skyline.roast_level_text == "Medium"
    assert skyline.primary_flavor_text == ["chocolate", "nuts", "fruit"]
