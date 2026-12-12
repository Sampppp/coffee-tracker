import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.do_coffee import DoCoffeeScraper

FIXTURES = Path(__file__).parent / "fixtures" / "do_coffee"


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


def scraper() -> DoCoffeeScraper:
    roaster = Roaster(
        name="Do Coffee Roasters",
        slug="do-coffee",
        website_url="https://www.onedocoffee.com",
    )
    item = DoCoffeeScraper(roaster, FixtureClient())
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


def test_discovery_excludes_blends_and_merchandise():
    urls = scraper().discover_product_urls()
    assert len(urls) == 2
    assert any("guji-ethiopia" in url for url in urls)
    assert any("la-primavera-colombia" in url for url in urls)


def test_guji_extracts_process_notes_and_two_retail_sizes():
    result = scraper().parse_product(page("guji-ethiopia"))
    assert result.country == "Ethiopia"
    assert result.region == "Guji"
    assert result.process_text == "Washed"
    assert result.primary_flavor_text == ["Peach", "Cocoa", "Lemon Candy", "Black Tea"]
    assert [p.mass_grams for p in result.package_options] == [340, 2268]
    assert [p.price for p in result.package_options] == [Decimal("20"), Decimal("81")]
    assert result.variety_text == []


def test_la_primavera_preserves_natural_process_without_false_compare_price():
    result = scraper().parse_product(page("la-primavera-colombia"))
    assert result.country == "Colombia"
    assert result.process_text == "Natural"
    assert result.primary_flavor_text == ["White Peach", "Hazelnut", "Vanilla", "Orange Peel"]
    assert [p.price for p in result.package_options] == [Decimal("27"), Decimal("85")]
    assert all(p.compare_at_price is None for p in result.package_options)


def test_missing_variety_is_flagged_for_review():
    result = scraper().parse_product(page("guji-ethiopia"))
    assert result.completeness_issues() == [
        {"field": "variety_text", "message": "Missing analytics-required field"}
    ]
