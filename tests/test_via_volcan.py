import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage, SkipProduct
from scrapers.roasters.via_volcan import ViaVolcanScraper

FIXTURES = Path(__file__).parent / "fixtures" / "via_volcan"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        if "/store-locations/" not in url:
            content = (FIXTURES / "products.json").read_text()
        else:
            product_id = url.split("/products/", 1)[1].split("/", 1)[0].split("?", 1)[0]
            payload = next(
                json.loads(path.read_text())
                for path in FIXTURES.glob("*.json")
                if path.name != "products.json"
                and json.loads(path.read_text())["product"]["id"] == product_id
            )
            content = json.dumps(
                {"data": payload["skus"] if "/skus" in url else payload["product"]}
            )
        return FetchResponse(url=url, status_code=200, html=content, fetched_at=datetime.now(UTC))


def scraper() -> ViaVolcanScraper:
    roaster = Roaster(
        name="Via Volcan Coffee",
        slug="via-volcan",
        website_url="https://www.viavolcan.com",
    )
    item = ViaVolcanScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    data = json.loads((FIXTURES / f"{handle}.json").read_text())
    return ProductPage(
        url=data["product"]["absolute_site_link"],
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_selects_all_current_single_origin_coffee_products():
    assert len(scraper().discover_product_urls()) == 3


def test_caturra_has_five_grinds_and_unknown_origin_and_process():
    result = scraper().parse_product(page("caturra-12-oz-bag"))
    assert result.country is None
    assert result.process_text is None
    assert result.altitude_min_masl == 1500
    assert result.variety_text == ["Caturra"]
    assert len(result.package_options) == 5
    assert all(p.mass_grams == 340 for p in result.package_options)
    assert result.package_options[0].grind_option == "Whole Bean"
    assert result.package_options[0].price == Decimal("21.75")


def test_geisha_has_five_eight_ounce_packages():
    result = scraper().parse_product(page("geisha-8-oz-bag"))
    assert result.variety_text == ["Geisha"]
    assert len(result.package_options) == 5
    assert all(p.mass_grams == 227 for p in result.package_options)
    assert all(p.price == Decimal("36") for p in result.package_options)


def test_geisha_natural_extracts_process_notes_and_regular_package():
    result = scraper().parse_product(page("geisha-natural-8-oz-bag"))
    assert result.process_text == "Natural"
    assert result.primary_flavor_text == ["honey", "jasmine"]
    assert len(result.package_options) == 1
    assert result.package_options[0].mass_grams == 227
    assert result.package_options[0].price == Decimal("38")
    assert result.country is None


def test_green_caturra_is_excluded_after_sharing_farm_altitude():
    with pytest.raises(SkipProduct, match="No current Square catalog record"):
        scraper().parse_product(page("green-unroasted-caturra-beans"))


def test_missing_roasted_origin_is_flagged_without_blocking_import():
    result = scraper().parse_product(page("geisha-natural-8-oz-bag"))
    assert result.completeness_issues() == [
        {"field": "country", "message": "Missing analytics-required field"}
    ]
