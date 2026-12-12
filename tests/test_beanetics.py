from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.beanetics import BeaneticsScraper

FIXTURES = Path(__file__).parent / "fixtures" / "beanetics"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> BeaneticsScraper:
    roaster = Roaster(
        name="Beanetics Coffee Roasters",
        slug="beanetics",
        website_url="https://beaneticscoffee.com",
    )
    item = BeaneticsScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://beaneticscoffee.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blends_and_navigation_products():
    urls = scraper().discover_product_urls()
    assert len(urls) == 17
    assert not any("roasters-tour" in url or "blend" in url for url in urls)


def test_costa_rica_extracts_detailed_metadata_and_40_variants():
    result = scraper().parse_product(page("costa-rican"))
    assert result.country == "Costa Rica"
    assert result.region == "Tarrazu or Central Valley"
    assert result.variety_text == ["Caturra", "Catuai", "Villa Sarchi"]
    assert result.process_text.startswith("Washed")
    assert result.roast_level_text == "Medium"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1400, 1900)
    assert len(result.package_options) == 40
    assert {p.mass_grams for p in result.package_options} == {255, 454, 907, 2268}
    whole_bean = next(p for p in result.package_options if p.grind_option == "Whole Bean")
    assert whole_bean.price == Decimal("25.95")
    assert whole_bean.compare_at_price == Decimal("29.95")


def test_reserve_has_one_twelve_ounce_whole_bean_variant():
    result = scraper().parse_product(page("ethiopian-natural-anaerobic-micro-lot-series"))
    assert result.country == "Ethiopia"
    assert result.process_text == "Natural anaerobic fermentation"
    assert result.primary_flavor_text == ["Blueberry", "tropical punch", "red wine"]
    assert len(result.package_options) == 1
    assert result.package_options[0].mass_grams == 340
    assert result.package_options[0].grind_option == "Whole Bean"


def test_sold_out_jamaica_retains_all_grind_prices():
    result = scraper().parse_product(page("jamaican-blue-mountain"))
    assert result.country == "Jamaica"
    assert result.region == "Blue Mountain"
    assert len(result.package_options) == 10
    assert all(p.mass_grams == 227 for p in result.package_options)
    assert all(not p.available for p in result.package_options)


def test_brazil_conflicting_roast_and_ambiguous_process_are_flagged():
    result = scraper().parse_product(page("brazilian-roast"))
    assert result.roast_level_text is None
    assert result.process_text == "Natural or pulped natural"
    assert {issue["field"] for issue in result.review_issues} == {
        "roast_level",
        "base_process",
    }


def test_sumatra_conflicting_roast_is_null_but_process_is_preserved():
    result = scraper().parse_product(page("sumatra-mandhling"))
    assert result.roast_level_text is None
    assert result.process_text == "Wet-hulled (Giling Basah)"
    assert result.review_issues[0]["values"] == ["Medium-Dark", "Dark"]


def test_sulawesi_drying_description_does_not_become_conclusive_process():
    result = scraper().parse_product(page("sulawesi-organically-grown-1"))
    assert result.process_text == "sun-dry method"
    assert result.review_issues[0]["field"] == "base_process"


def test_decafs_keep_distinct_base_and_decaffeination_information():
    ethiopia = scraper().parse_product(page("decaffeinated-ethiopian"))
    mexico = scraper().parse_product(page("decaffeinated-mayan"))
    sumatra = scraper().parse_product(page("decaffeinated-sumatra"))
    assert ethiopia.process_text == "Natural; decaffeinated"
    assert mexico.process_text == "Washed; Mountain Water Process decaffeination"
    assert sumatra.process_text is None
