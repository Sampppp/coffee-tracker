from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.ceremony import CeremonyScraper

FIXTURES = Path(__file__).parent / "fixtures" / "ceremony"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> CeremonyScraper:
    roaster = Roaster(
        name="Ceremony Coffee Roasters",
        slug="ceremony",
        website_url="https://ceremonycoffee.com",
    )
    item = CeremonyScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://ceremonycoffee.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_rotating_roasters_choice():
    urls = scraper().discover_product_urls()
    assert len(urls) == 6
    assert not any("roasters-choice" in url for url in urls)


def test_uganda_extracts_metadata_altitude_range_and_individual_packages():
    result = scraper().parse_product(page("uganda-sironko-honey"))
    assert result.country == "Uganda"
    assert result.region == "Mount Elgon"
    assert result.farm_or_station == "Sironko washing station"
    assert result.variety_text == ["Nyasaland", "SL-14", "SL-28"]
    assert result.process_text == "Honey"
    assert result.roast_level_text == "Light"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1600, 2200)
    assert result.primary_flavor_text == ["Stone Fruit", "Candied Orange", "Cola"]
    assert [p.name for p in result.package_options] == ["12oz", "2lb", "5lb"]
    assert [p.mass_grams for p in result.package_options] == [340, 907, 2268]
    assert result.package_options[0].price == Decimal("27.00")
    assert all(p.available for p in result.package_options)


def test_jose_martinez_retains_unresolved_base_process_for_review():
    result = scraper().parse_product(page("colombia-jose-martinez"))
    assert result.country == "Colombia"
    assert result.region == "Palestina, Huila"
    assert result.producer == "José Elcias Martínez Guzman"
    assert result.farm_or_station == "Finca El Casino"
    assert result.variety_text == ["Pink Bourbon"]
    assert result.process_text == "prolonged anaerobic fermentation"
    assert result.review_issues[0]["field"] == "base_process"


def test_ethiopia_keramo_extracts_station_and_minimum_elevation():
    result = scraper().parse_product(page("ethiopia-keramo-1"))
    assert result.country == "Ethiopia"
    assert result.region == "Sidama"
    assert result.farm_or_station == "Keramo Adara Washing Station"
    assert result.variety_text == ["JARC 74112"]
    assert result.altitude_min_masl == 2300
    assert result.altitude_max_masl is None


def test_mexico_splits_plus_separated_varieties_and_producer_group():
    result = scraper().parse_product(page("mexico-las-tejedoras"))
    assert result.country == "Mexico"
    assert result.region == "Chiapas"
    assert result.producer == "Las Tejedoras"
    assert result.variety_text == ["Bourbon", "Typica"]
    assert result.process_text == "Washed"


def test_othosololo_extracts_range_station_and_multiple_varieties():
    result = scraper().parse_product(page("ethiopia-othosololo"))
    assert result.region == "Guji"
    assert result.farm_or_station == "Osolo Station"
    assert result.variety_text == ["JARC 74158", "JARC 74112", "JARC 74110"]
    assert (result.altitude_min_masl, result.altitude_max_masl) == (2240, 2280)
    assert result.process_text == "Honey"
