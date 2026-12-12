import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from httpx import HTTPStatusError, Request, Response

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.celtic_cup import CATEGORY_IDS, CelticCupScraper

FIXTURES = Path(__file__).parent / "fixtures" / "celtic_cup"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        if "/categories/" in url:
            category_id = next(category for category in CATEGORY_IDS if category in url)
            content = (FIXTURES / f"category-{category_id}.json").read_text()
        else:
            product_id = url.split("/products/", 1)[1].split("/", 1)[0].split("?", 1)[0]
            try:
                handle = next(
                    path.stem
                    for path in FIXTURES.glob("*.json")
                    if path.stem.startswith(
                        ("colombia", "costa", "ethiopia", "kenya", "nicaragua", "sumatra")
                    )
                    and json.loads(path.read_text())["product"]["id"] == product_id
                )
            except StopIteration:
                request = Request("GET", url)
                raise HTTPStatusError(
                    "Not Found", request=request, response=Response(404, request=request)
                ) from None
            payload = json.loads((FIXTURES / f"{handle}.json").read_text())
            content = json.dumps(
                {"data": payload["skus"] if "/skus" in url else payload["product"]}
            )
        return FetchResponse(url=url, status_code=200, html=content, fetched_at=datetime.now(UTC))


def scraper() -> CelticCupScraper:
    roaster = Roaster(
        name="Celtic Cup Coffee Roasting",
        slug="celtic-cup",
        website_url="https://celtic-cup-coffee.square.site",
    )
    item = CelticCupScraper(roaster, FixtureClient())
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


def test_discovery_uses_current_categories_and_skips_stale_products():
    urls = scraper().discover_product_urls()
    assert len(urls) == 6
    assert not any("tanzania" in url for url in urls)


def test_colombia_extracts_source_metadata_and_one_pound_package():
    result = scraper().parse_product(page("colombia-la-primavera-natural"))
    assert result.country == "Colombia"
    assert result.region == "Huila"
    assert result.producer == "Molina Galindez family"
    assert result.farm_or_station == "La Primavera"
    assert result.variety_text == ["caturra"]
    assert result.process_text == "Natural; fermented for 100 hours"
    assert result.altitude_min_masl == 1650
    assert result.primary_flavor_text == ["fruit pulp", "plum", "sugar cane", "raisin"]
    assert len(result.package_options) == 1
    assert result.package_options[0].mass_grams == 454
    assert result.package_options[0].price == Decimal("26.25")
    assert "Extra Light" in result.general_notes


def test_kenya_extracts_varieties_and_altitude_range():
    result = scraper().parse_product(page("kenya-ab-mukangu-factory-washed"))
    assert result.country == "Kenya"
    assert result.variety_text == ["SL28", "SL34", "Ruiru 11", "Batian"]
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1650, 1850)
    assert result.process_text == "Washed"


def test_natural_decaf_preserves_decaffeination_process():
    result = scraper().parse_product(page("ethiopia-sidamo-swp"))
    assert result.country == "Ethiopia"
    assert result.region == "Sidamo"
    assert result.process_text == "natural process lot; Swiss Water Process decaffeination"
    assert result.primary_flavor_text == ["raisin", "milk chocolate", "brown sugar"]


def test_nicaragua_unknown_process_is_retained_for_review():
    result = scraper().parse_product(page("nicaragua-yesenia-s-perseverance"))
    assert result.country == "Nicaragua"
    assert result.region == "Jinotega"
    assert result.process_text is None
    assert result.variety_text == ["Red Catuai", "Catuai Estrella", "Caturra"]


def test_costa_rica_and_sumatra_geography_and_process():
    costa = scraper().parse_product(page("costa-rica-la-amistad-organic-washed"))
    assert costa.country == "Costa Rica"
    assert costa.region == "Puntarenas"
    assert costa.farm_or_station == "Hacienda la Amistad"
    sumatra = scraper().parse_product(page("sumatra-mandheling-g1-tp-wet-hulled"))
    assert sumatra.country == "Indonesia"
    assert sumatra.region == "Aceh"
    assert sumatra.process_text == "Wet-Hulled"
