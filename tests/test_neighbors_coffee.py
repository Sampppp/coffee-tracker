from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.neighbors_coffee import NeighborsCoffeeScraper, _split_varietals

FIXTURES = Path(__file__).parent / "fixtures" / "neighbors_coffee"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "products.json").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> NeighborsCoffeeScraper:
    roaster = Roaster(
        name="Neighbors Coffee Roasters",
        slug="neighbors-coffee",
        website_url="https://neighborscoffee.shop",
    )
    item = NeighborsCoffeeScraper(roaster, FixtureClient())
    item.discover_product_urls()
    return item


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://neighborscoffee.shop/products/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_excludes_blend_and_boxed_coffee():
    urls = scraper().discover_product_urls()
    assert len(urls) == 12
    assert not any("decaf" in url for url in urls)
    assert not any("boxed" in url for url in urls)


def test_dragon_fruit_geisha_extracts_metafields_and_retail_package():
    result = scraper().parse_product(page("dragon-fruit-natural-geisha-coffee-beans-200g"))
    assert result.country == "Colombia"
    assert result.region == "Quindío"
    assert result.producer == "Jairo Arcila"
    assert result.variety_text == ["Geisha"]
    assert result.process_text == "Natural dragon fruit co-ferment"
    assert result.primary_flavor_text == ["Dragon fruit", "Candy", "Tea-like finish"]
    assert result.package_options[0].mass_grams == 100
    assert result.package_options[0].price == Decimal("39.00")


def test_empty_shopify_description_still_has_complete_metafields():
    result = scraper().parse_product(
        page("natural-passion-fruit-co-ferment-premium-single-origin-coffee-beans")
    )
    assert result.country == "Colombia"
    assert result.variety_text == ["Castillo"]
    assert result.process_text == "Natural Passion Fruit Co-ferment"
    assert result.primary_flavor_text == ["Passion fruit candy", "Tea/citrus-like finish"]
    assert not result.completeness_issues()


def test_multiple_varieties_and_mixed_size_formats():
    result = scraper().parse_product(page("jinotega-single-origin-coffee-beans"))
    assert result.country == "Nicaragua"
    assert result.variety_text == [
        "Red and Yellow Caturra",
        "Red and Yellow Catuai",
        "Bourbon",
        "Pache",
    ]
    assert [(p.mass_grams, p.price) for p in result.package_options] == [
        (340, Decimal("22.00")),
        (680, Decimal("42.00")),
    ]


def test_house_single_origin_is_not_mistaken_for_a_blend():
    result = scraper().parse_product(page("pitalito"))
    assert result.country == "Colombia"
    assert result.variety_text == ["Castillo", "Colombia", "Caturra", "Cenicafé"]
    assert result.process_text == "Traditional washed"
    assert len(result.package_options) == 2


def test_variety_split_preserves_color_pairs_and_separates_cultivar_codes():
    assert _split_varietals("Red & Yellow Castillo") == ["Red & Yellow Castillo"]
    for value in ["Ethiopian Heirloom (74112 • 74165)", "Ethiopian Heirloom (74112, 74165)"]:
        assert _split_varietals(value) == [
            "Ethiopian Heirloom",
            "74112",
            "74165",
        ]
