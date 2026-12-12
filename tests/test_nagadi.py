import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.nagadi import NagadiScraper

FIXTURES = Path(__file__).parent / "fixtures" / "nagadi"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        if url.endswith("/sitemap.xml"):
            content = (FIXTURES / "sitemap.xml").read_text()
        else:
            product_id = url.split("/products/", 1)[1].split("/", 1)[0].split("?", 1)[0]
            payload = _payload(product_id)
            content = json.dumps(
                {"data": payload["skus"] if "/skus" in url else payload["product"]}
            )
        return FetchResponse(url=url, status_code=200, html=content, fetched_at=datetime.now(UTC))


def _payload(product_id: str) -> dict:
    return next(
        json.loads(path.read_text())
        for path in FIXTURES.glob("*.json")
        if json.loads(path.read_text())["product"]["site_product_id"] == product_id
    )


def scraper() -> NagadiScraper:
    roaster = Roaster(
        name="Nagadi Coffee",
        slug="nagadi",
        website_url="https://www.nagadicoffee.com",
    )
    item = NagadiScraper(roaster, FixtureClient())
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


def test_discovery_selects_only_individual_eight_ounce_bags():
    urls = scraper().discover_product_urls()
    assert len(urls) == 9
    assert not any("darjeeling" in url or "cappuccino" in url for url in urls)


def test_colombia_extracts_explicit_title_metadata_and_available_package():
    result = scraper().parse_product(page("co-finca-loma-verde-chiroso-8-oz-bag"))
    assert result.country == "Colombia"
    assert result.farm_or_station == "Finca Loma Verde"
    assert result.variety_text == ["Chiroso"]
    assert result.process_text is None
    assert result.package_options[0].mass_grams == 227
    assert result.package_options[0].price == Decimal("17.85")
    assert result.package_options[0].available is True


def test_sold_out_package_retains_price():
    result = scraper().parse_product(page("et-chelchele-8oz-bag"))
    assert result.country == "Ethiopia"
    assert result.region == "Chelchele"
    assert result.package_options[0].price == Decimal("18.75")
    assert result.package_options[0].available is False
    assert result.package_options[0].name == "8 oz bag"


def test_origin_prefixes_and_explicit_farms():
    burundi = scraper().parse_product(page("bi-busasa-8oz-bag"))
    honduras = scraper().parse_product(page("hn-lennon-diaz-8-oz-bag"))
    indonesia = scraper().parse_product(page("id-sumatra-takengon-8-oz-bag"))
    rwanda = scraper().parse_product(page("rw-butare-farm-8-oz-bag"))
    assert burundi.country == "Burundi"
    assert honduras.country == "Honduras"
    assert indonesia.country == "Indonesia"
    assert indonesia.region == "Takengon"
    assert rwanda.country == "Rwanda"
    assert rwanda.farm_or_station == "Butare Farm"


def test_unknown_origin_and_variety_remain_for_review():
    result = scraper().parse_product(page("caravela-8-oz-bag"))
    assert result.country is None
    assert result.variety_text == []
    assert result.process_text is None
    issues = result.completeness_issues()
    assert {issue["field"] for issue in issues} == {
        "country",
        "variety_text",
        "process_text",
    }
