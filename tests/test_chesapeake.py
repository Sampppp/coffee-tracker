from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.chesapeake import ChesapeakeScraper

FIXTURES = Path(__file__).parent / "fixtures" / "chesapeake"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> ChesapeakeScraper:
    roaster = Roaster(
        name="Chesapeake Coffee Roasters",
        slug="chesapeake",
        website_url="https://chesapeake.coffee",
    )
    item = ChesapeakeScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://chesapeake.coffee/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_selects_eight_single_origins_and_excludes_blends_and_flavored():
    urls = scraper().discover_product_urls()
    assert len(urls) == 8
    assert not any("blend" in url or "vanilla" in url or "pumpkin" in url for url in urls)


def test_natural_guatemala_extracts_detailed_origin_process_and_four_packages():
    result = scraper().parse_product(page("limited-edition-bird-friendly-guatemala"))
    assert result.country == "Guatemala"
    assert result.region == "Santa Rosa. Municipality: Pueblo Nuevo Viñas"
    assert result.producer == "Finca Santa Isabel"
    assert result.process_text.startswith("Natural Hand-picked, anaerobic fermentation")
    assert result.roast_level_text == "Light-Medium and Light"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1100, 1300)
    assert len(result.package_options) == 4
    assert [p.mass_grams for p in result.package_options] == [340, 340, 998, 998]
    assert result.package_options[0].price == Decimal("22.00")
    assert result.package_options[-1].grind_option == "Ground"


def test_honduras_extracts_washed_process_producer_and_tasting_notes():
    result = scraper().parse_product(page("bird-friendly-honduras"))
    assert result.country == "Honduras"
    assert result.region == "La Paz, Marcala"
    assert result.process_text.startswith("Washed.")
    assert result.producer == "Cafe Organico Marcala S.A. (COMSA)"
    assert result.primary_flavor_text == ["Dark Chocolate", "Cherry", "Honey"]
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1300, 1700)


def test_nighthawk_decaf_retains_honduras_origin_without_inventing_base_process():
    result = scraper().parse_product(page("nighthawk-decaf"))
    assert result.country == "Honduras"
    assert result.region == "La Paz, Marcala"
    assert (
        result.process_text == "Swiss Water Process decaffeination; base coffee process not stated"
    )
    assert result.review_issues[0]["field"] == "base_process"


def test_sumatra_uses_country_and_region_from_written_origin():
    result = scraper().parse_product(page("dark-sumatra-1"))
    assert result.country == "Indonesia"
    assert result.region == "Sumatra, Aceh Province, Gayo Highlands"
    assert result.process_text == "Semi-Washed (Wet Hulled)"
    assert result.package_options[-1].price == Decimal("37.90")


def test_costa_rica_sold_out_variants_keep_last_prices():
    result = scraper().parse_product(page("bird-friendly-costa-rica"))
    assert result.country == "Costa Rica"
    assert result.region == "Puntarenas"
    assert result.process_text == "Fully Washed, Mechanical Dryer"
    assert all(not package.available for package in result.package_options)
    assert [package.price for package in result.package_options] == [
        Decimal("22.00"),
        Decimal("22.00"),
        Decimal("42.40"),
        Decimal("42.40"),
    ]


def test_every_listing_requires_missing_variety_review():
    item = scraper()
    for handle in (
        "limited-edition-bird-friendly-guatemala",
        "bird-friendly-guatemala",
        "bird-friendly-honduras",
        "nighthawk-decaf",
        "bird-friendly-mexico-1",
        "bird-friendly-ethiopia-non-organic",
        "dark-sumatra-1",
        "bird-friendly-costa-rica",
    ):
        result = item.parse_product(page(handle))
        assert result.variety_text == []
        assert any(issue["field"] == "variety_text" for issue in result.completeness_issues())
