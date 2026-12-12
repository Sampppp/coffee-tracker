from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.vigilante import VigilanteScraper

FIXTURES = Path(__file__).parent / "fixtures" / "vigilante"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        filename = "products.json" if "products.json" in url else "collection.html"
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / filename).read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> VigilanteScraper:
    roaster = Roaster(
        name="Vigilante Coffee Company",
        slug="vigilante",
        website_url="https://www.vigilantecoffee.com",
    )
    item = VigilanteScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://www.vigilantecoffee.com/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_selects_16_eligible_coffees():
    urls = scraper().discover_product_urls()
    assert len(urls) == 16
    assert not any("half-caff" in url or "fortunata" in url for url in urls)


def test_yemen_extracts_six_ounce_variants_and_mixed_availability():
    result = scraper().parse_product(page("yemen-haraz-creme-de-la-creme"))
    assert result.country == "Yemen"
    assert result.region == "Haraz"
    assert result.producer == "Hasan Alsalol"
    assert result.farm_or_station == "Dar Sha’al"
    assert result.variety_text == ["Jaadi"]
    assert result.process_text == "Natural"
    assert result.roast_level_text == "Light"
    assert result.altitude_min_masl == 2200
    assert len(result.package_options) == 4
    assert all(p.mass_grams == 170 for p in result.package_options)
    assert sum(p.available for p in result.package_options) == 2


def test_ethiopia_extracts_landrace_varieties_and_altitude_range():
    result = scraper().parse_product(page("ethiopia-dumerso"))
    assert result.country == "Ethiopia"
    assert result.region == "Yirgacheffe"
    assert result.farm_or_station == "Dumerso washing station"
    assert result.variety_text == ["Local Landrace Varietals"]
    assert result.process_text == "Washed"
    assert (result.altitude_min_masl, result.altitude_max_masl) == (1960, 2000)
    assert len(result.package_options) == 7


def test_tio_conejo_retains_anaerobic_detail_and_washed_base():
    result = scraper().parse_product(page("colombia-cafe-tio-conejo-anaerobic-washed-copy"))
    assert "Double Anaerobic Fermentation" in result.process_text
    assert result.process_text.endswith("washed and dried")
    assert result.variety_text == ["Typica"]
    assert result.roast_level_text == "Light"


def test_decaf_preserves_washed_and_ea_decaffeination():
    result = scraper().parse_product(page("las-flores-pink-bourbon-decaf"))
    assert result.country == "Colombia"
    assert result.region == "HUILA, PITALITO"
    assert result.variety_text == ["PINK BOURBON"]
    assert result.process_text == "ADVANCED WASHED, EA DECAFFEINATED"
    assert result.farm_or_station == "Finca Las Flores"
    assert all(p.mass_grams == 170 for p in result.package_options)


def test_umd_keeps_sparse_fields_for_review():
    result = scraper().parse_product(page("colombia-la-caturrita"))
    assert result.country == "Colombia"
    assert result.region is None
    assert result.process_text is None
    assert result.variety_text == []
    assert len(result.package_options) == 4


def test_regional_community_lots_remain_single_origin():
    mexico = scraper().parse_product(page("mexico-mazateca-blend"))
    peru = scraper().parse_product(page("peru-darkslide"))
    assert mexico.country == "Mexico"
    assert mexico.region == "Sierra Mazateca, Oaxaca"
    assert mexico.process_text == "Washed"
    assert peru.country == "Peru"
    assert peru.process_text == "Washed"


def test_bulk_packages_use_label_mass_not_shipping_weight():
    result = scraper().parse_product(page("peru-clever-catuai"))
    assert {p.mass_grams for p in result.package_options} == {340, 2268}
    assert result.package_options[0].price == Decimal("25.00")


def test_process_fields_exclude_certifications_and_product_name():
    natty = scraper().parse_product(page("natty-cheffe"))
    fuego = scraper().parse_product(page("colombia-el-fuego-a-dark-roast"))
    assert natty.process_text == "Natural"
    assert fuego.process_text == "Washed"
