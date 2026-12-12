from datetime import UTC, datetime
from pathlib import Path

import pytest

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage, SkipProduct
from scrapers.roasters.harrar import HarrarScraper

FIXTURES = Path(__file__).parent / "fixtures" / "harrar"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "home.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> HarrarScraper:
    roaster = Roaster(
        name="Harrar Coffee & Roastery",
        slug="harrar",
        website_url="https://shop.harrarcoffeeroastery.com",
    )
    item = HarrarScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://shop.harrarcoffeeroastery.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_gift_card_and_sampler():
    urls = scraper().discover_product_urls()
    assert len(urls) == 17
    assert not any(url.endswith("/gift") or url.endswith("/3oz") for url in urls)


def test_harrar_dark_extracts_origin_process_altitude_and_packages():
    result = scraper().parse_product(page("ethiopia-harrar-dark"))
    assert result.country == "Ethiopia"
    assert result.region == "Harar"
    assert result.process_text == "Natural Sundried"
    assert result.roast_level_text == "Dark"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1510, 2120)
    assert len(result.package_options) == 12
    assert {p.mass_grams for p in result.package_options} == {340, 454}


def test_complementary_five_pound_page_is_excluded():
    with pytest.raises(SkipProduct, match="not an eligible roasted single-origin coffee"):
        scraper().parse_product(page("ethiopia-harrar-dark-1"))


def test_unroasted_page_is_excluded():
    with pytest.raises(SkipProduct, match="not in the current catalog"):
        scraper().parse_products(page("unroasted-coffee-beans"))


def test_colombia_decaf_extracts_varieties_and_sold_out_prices():
    result = scraper().parse_product(page("colombian-decaf"))
    assert result.country == "Colombia"
    assert result.variety_text == ["Typica", "castillo"]
    assert result.process_text == "Washed, patio-dried"
    assert all(not p.available for p in result.package_options)


def test_blank_colombia_decaf_page_keeps_unknown_fields_for_review():
    result = scraper().parse_product(page("16-oz-colombia-decaf"))
    assert result.country == "Colombia"
    assert result.process_text is None
    assert result.variety_text == []
    assert result.package_options[0].mass_grams == 454
    assert result.package_options[0].available is True


def test_special_roast_designation_is_preserved_and_flagged():
    result = scraper().parse_product(page("ethiopia-yirgacheffe-yirhama-12oz"))
    assert result.roast_level_text == "Special / Light"
    assert result.review_issues[0]["field"] == "roast_level"


def test_sidama_decaf_retains_natural_process_and_heirloom():
    result = scraper().parse_product(page("ethiopia-sidama-medium-decaf"))
    assert result.region == "Sidama"
    assert result.process_text == "Natural Sundried"
    assert result.variety_text == ["Heirloom"]
