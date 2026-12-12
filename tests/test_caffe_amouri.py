import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.caffe_amouri import CaffeAmouriScraper

FIXTURES = Path(__file__).parent / "fixtures" / "caffe_amouri"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        if "/store-locations/" not in url:
            filename = "products-page2.json" if "page=2" in url else "products.json"
            content = (FIXTURES / filename).read_text()
        else:
            product_id = url.split("/products/", 1)[1].split("/", 1)[0].split("?", 1)[0]
            payload = next(
                json.loads(path.read_text())
                for path in FIXTURES.glob("*.json")
                if not path.name.startswith("products")
                and json.loads(path.read_text())["product"]["id"] == product_id
            )
            content = json.dumps(
                {"data": payload["skus"] if "/skus" in url else payload["product"]}
            )
        return FetchResponse(url=url, status_code=200, html=content, fetched_at=datetime.now(UTC))


def scraper() -> CaffeAmouriScraper:
    roaster = Roaster(
        name="Caffe Amouri",
        slug="caffe-amouri",
        website_url="https://caffeamourionline.square.site",
    )
    item = CaffeAmouriScraper(roaster, FixtureClient())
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


def test_discovery_selects_15_current_single_origins():
    urls = scraper().discover_product_urls()
    assert len(urls) == 15
    assert not any("blend" in url or "sunset-select" in url for url in urls)


def test_guatemala_extracts_complete_metadata_and_two_sizes():
    result = scraper().parse_product(page("guatemala-fair-trade-organic"))
    assert result.country == "Guatemala"
    assert result.region == "Various municipalities"
    assert result.producer == "ASPROCDEGUA"
    assert result.variety_text == ["Bourbon", "Caturra", "Catuai", "Pache"]
    assert result.process_text == "Washed"
    assert result.roast_level_text == "Medium"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1600, 2200)
    assert [p.mass_grams for p in result.package_options] == [454, 227]
    assert result.package_options[0].price == Decimal("23.74")


def test_jamaica_has_three_sizes_and_typical_light_medium_roast():
    result = scraper().parse_product(page("adventure-jamaica-blue-mountain"))
    assert result.country == "Jamaica"
    assert result.roast_level_text == "Light-Medium"
    assert result.variety_text == ["Gesha", "Typica", "Blue Mountain"]
    assert [p.mass_grams for p in result.package_options] == [454, 227, 113]
    assert result.package_options[-1].price == Decimal("25.53")


def test_brazil_decaf_retains_natural_and_water_decaffeination():
    result = scraper().parse_product(page("decaf-brazil-water-process"))
    assert result.process_text == "Natural, water process decaffeinated"
    assert result.country == "Brazil"


def test_mexico_decaf_appends_written_water_process():
    result = scraper().parse_product(page("decaf-mexico-water-process"))
    assert result.process_text == "Washed; water-process decaffeination"


def test_monsooned_malabar_flags_nonstandard_base_process():
    result = scraper().parse_product(page("adventure-monsooned-malabar"))
    assert result.country == "India"
    assert "monsoon winds" in result.process_text
    assert result.review_issues[0]["field"] == "base_process"
    assert result.variety_text == []


def test_colombia_extracts_family_farm_and_variety():
    result = scraper().parse_product(page("colombia-direct-trade"))
    assert result.country == "Colombia"
    assert result.region == "Southwestern Antioquia – Amaga"
    assert result.producer == "Taborda Rojas family"
    assert result.farm_or_station == "Finca La Vega"
    assert result.variety_text == ["Castillo Rosario"]


def test_adventure_ethiopia_missing_variety_remains_for_review():
    result = scraper().parse_product(page("adventure-ethiopia-anaerobic-natural-process-organic"))
    assert result.country == "Ethiopia"
    assert result.region == "Guji"
    assert result.variety_text == []
    assert (result.altitude_min_masl, result.altitude_max_masl) == (2000, 2400)
