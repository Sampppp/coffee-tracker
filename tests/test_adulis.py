from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage, SkipProduct
from scrapers.roasters.adulis import AdulisScraper

FIXTURES = Path(__file__).parent / "fixtures" / "adulis"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> AdulisScraper:
    roaster = Roaster(
        name="Adulis Coffee & Roastery",
        slug="adulis",
        website_url="https://adulisstore.com",
    )
    item = AdulisScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://adulisstore.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_gift_card_and_composite_sets():
    urls = scraper().discover_product_urls()
    assert len(urls) == 17
    assert not any("gift-card" in url or "trio" in url or "explorer" in url for url in urls)


def test_house_coffee_is_explicit_single_origin_yirgacheffe():
    result = scraper().parse_product(page("adulis-coffee-house-coffee-whole-bean"))
    assert result.country == "Ethiopia"
    assert result.region == "Yirgacheffe, Gedeo Zone"
    assert result.process_text == "Washed"
    assert result.roast_level_text == "Medium"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1750, 2200)
    assert result.package_options[0].mass_grams == 454
    assert result.package_options[0].price == Decimal("21.99")


def test_espresso_roast_is_single_origin_sidamo_not_excluded_as_blend():
    result = scraper().parse_product(page("adulis-coffee-espresso-roast-whole-bean"))
    assert result.country == "Ethiopia"
    assert result.region == "Sidamo (Sidama)"
    assert result.process_text == "Washed"
    assert result.roast_level_text == "Dark"


def test_five_pound_listing_is_excluded_in_favor_of_one_pound_listing():
    with pytest.raises(SkipProduct, match="not an eligible current single-origin coffee"):
        scraper().parse_product(page("ethiopian-premium-medium-roast-harrar-whole-bean-5-lb"))


def test_guji_light_extracts_flavors_and_altitude():
    result = scraper().parse_product(page("adulis-coffee-guji-light-roast-whole-bean"))
    assert result.region == "Guji Zone"
    assert result.primary_flavor_text == ["Peach", "tangerine", "strawberry"]
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1800, 2300)


def test_unknown_variety_is_flagged_without_blocking_import():
    result = scraper().parse_product(page("adulis-coffee-limmu-dark-roast-whole-bean"))
    assert result.variety_text == []
    assert result.completeness_issues() == [
        {"field": "variety_text", "message": "Missing analytics-required field"}
    ]
