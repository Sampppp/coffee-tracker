import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.foundation import FoundationScraper

FIXTURES = Path(__file__).parent / "fixtures" / "foundation"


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


def scraper() -> FoundationScraper:
    roaster = Roaster(
        name="Foundation Coffee Roasters",
        slug="foundation",
        website_url="https://www.foundation-coffee.com",
    )
    item = FoundationScraper(roaster, FixtureClient())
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


def test_discovery_selects_seven_textually_identifiable_single_origins():
    urls = scraper().discover_product_urls()
    assert len(urls) == 7
    assert not any(
        ambiguous in url
        for url in urls
        for ambiguous in ("african-flower", "decaf", "blackbird", "foundation-12", "blend")
    )


def test_brazil_extracts_title_mass_current_price_and_availability():
    result = scraper().parse_product(page("brazil-12-oz"))
    package = result.package_options[0]
    assert result.country == "Brazil"
    assert package.mass_grams == 340
    assert package.price == Decimal("19.50")
    assert package.available is True
    assert result.completeness_issues() == [
        {"field": "variety_text", "message": "Missing analytics-required field"},
        {"field": "process_text", "message": "Missing analytics-required field"},
    ]


def test_sidamo_uses_explicit_region_and_natural_abbreviation():
    result = scraper().parse_product(page("ethiopia-sidamo-n-12-oz"))
    assert result.country == "Ethiopia"
    assert result.region == "Sidamo"
    assert result.process_text == "Natural"
    assert result.package_options[0].price == Decimal("24.50")


def test_anaerobic_colombia_preserves_process_without_inventing_base():
    result = scraper().parse_product(page("anarobic-colombia-8-oz"))
    assert result.country == "Colombia"
    assert result.process_text == "Anaerobic; base process not stated"
    assert result.package_options[0].mass_grams == 227
    assert {issue["field"] for issue in result.completeness_issues()} == {
        "base_process",
        "variety_text",
    }


def test_rwanda_blank_description_and_regular_sku_remain_importable():
    result = scraper().parse_product(page("rwanda-8-oz"))
    assert result.general_notes is None
    assert result.package_options[0].name == "Regular"
    assert result.package_options[0].price == Decimal("23.00")


def test_every_listing_requires_variety_review():
    item = scraper()
    for handle in (
        "brazil-12-oz",
        "rwanda-8-oz",
        "anarobic-ethiopia-8-oz",
        "ethiopia-sidamo-n-12-oz",
        "kenya-aa-12-oz",
        "burundi-8oz",
        "anarobic-colombia-8-oz",
    ):
        result = item.parse_product(page(handle))
        assert not result.variety_text
        assert any(issue["field"] == "variety_text" for issue in result.completeness_issues())
