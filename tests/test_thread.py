from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.thread import ThreadScraper

FIXTURES = Path(__file__).parent / "fixtures" / "thread"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "products.json").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> ThreadScraper:
    roaster = Roaster(
        name="Thread Coffee Roasters",
        slug="thread",
        website_url="https://threadcoffee.com",
    )
    item = ThreadScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://threadcoffee.com/product/{handle}/",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_five_blends_and_non_coffee_products():
    urls = scraper().discover_product_urls()
    assert len(urls) == 10
    assert not any("blend" in url or "subscription" in url for url in urls)


def test_banko_extracts_all_size_and_grind_combinations():
    result = scraper().parse_product(page("guji-washed-ethiopian-light-medium-roast-organic"))
    assert result.country == "Ethiopia"
    assert result.region == "Guji"
    assert result.producer == "Banko Michicha Cooperative"
    assert result.process_text == "Washed"
    assert result.roast_level_text == "Light"
    assert result.primary_flavor_text == ["Fresh Plum", "Black Tea Body", "Smooth"]
    assert len(result.package_options) == 16
    assert result.package_options[0].mass_grams == 340
    assert result.package_options[0].price == Decimal("26")
    assert result.package_options[0].grind_option == "Whole Bean"
    assert result.package_options[1].mass_grams == 2268


def test_telamo_uses_narrative_natural_process_over_unrelated_tags():
    result = scraper().parse_product(page("telamo-ethiopia"))
    assert result.country == "Ethiopia"
    assert result.region == "Sidama"
    assert result.producer == "Telamo Cooperative"
    assert result.process_text == "Natural"


def test_decaf_preserves_altitude_and_flags_unknown_base_process():
    result = scraper().parse_product(page("decaf-honduras-marcala-comsa"))
    assert result.country == "Honduras"
    assert result.region == "Marcala"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1200, 1600)
    assert result.process_text == "Mountain Water Process"
    assert result.review_issues[0]["field"] == "base_process"


def test_anei_preserves_distinct_variant_price_without_inventing_a_sale():
    result = scraper().parse_product(page("anei-medium-roast-columbian-coffee-organic-women-owned"))
    discounted = next(
        p
        for p in result.package_options
        if p.mass_grams == 2268 and p.grind_option == "Extra Fine [Turkish]"
    )
    assert discounted.price == Decimal("124")
    assert discounted.compare_at_price is None


def test_kodukak_extracts_explicit_bourbon_and_flavor_delimiters():
    result = scraper().parse_product(page("kodukak-rwanda"))
    assert result.country == "Rwanda"
    assert result.region == "Lake Kivu highlands"
    assert result.variety_text == ["Bourbon"]
    assert result.primary_flavor_text == ["Tropical Fruit", "Blackberry", "Honey"]
    assert result.process_text is None


def test_unknown_process_and_variety_are_left_for_review():
    result = scraper().parse_product(page("hingakawa-volcanic-soil-coffee-rwanda"))
    assert result.country == "Rwanda"
    assert result.process_text is None
    assert result.variety_text == []
    assert {issue["field"] for issue in result.completeness_issues()} == {
        "process_text",
        "variety_text",
    }
