from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from coffee_tracker.models import Roaster
from scrapers.base import FetchResponse, ProductPage
from scrapers.roasters.loco_beans import LoCoBeansScraper

FIXTURES = Path(__file__).parent / "fixtures" / "loco_beans"


class FixtureClient:
    def fetch(self, url: str) -> FetchResponse:
        return FetchResponse(
            url=url,
            status_code=200,
            html=(FIXTURES / "shop.html").read_text(),
            fetched_at=datetime.now(UTC),
        )


def scraper() -> LoCoBeansScraper:
    roaster = Roaster(
        name="LoCo Beans Coffee",
        slug="loco-beans",
        website_url="https://locobeanscoffee.com",
    )
    return LoCoBeansScraper(roaster, FixtureClient())


def page(handle: str) -> ProductPage:
    return ProductPage(
        url=f"https://locobeanscoffee.com/shop/p/{handle}",
        html=(FIXTURES / f"{handle}.html").read_text(),
        structured_data=[],
        fetched_at=datetime.now(UTC),
    )


def test_discovery_selects_eight_and_excludes_blends_and_unclear_named_roasts():
    urls = scraper().discover_product_urls()
    assert len(urls) == 8
    assert not any(
        excluded in url
        for url in urls
        for excluded in ("blend", "vietnamese", "espresso-grande", "masters-roast")
    )


def test_bolivia_extracts_pacamara_natural_process_and_seven_grinds():
    result = scraper().parse_product(page("brazilian-xmka2-y46lx"))
    assert result.country == "Bolivia"
    assert result.variety_text == ["Pacamara"]
    assert result.process_text == "Natural"
    assert result.completeness_issues() == []
    assert len(result.package_options) == 7
    assert {p.mass_grams for p in result.package_options} == {312}
    assert result.package_options[0].price == Decimal("15.00")
    assert result.package_options[-1].grind_option == "Espresso"


def test_kona_uses_retail_mass_not_shipping_weight():
    result = scraper().parse_product(page("kona-100"))
    assert result.country == "United States"
    assert result.region == "Kona, Hawaii"
    assert result.process_text == "Natural"
    assert result.package_options[0].mass_grams == 312
    assert result.package_options[0].price == Decimal("39.00")


def test_ethiopian_regions_come_from_product_text():
    yirgacheffe = scraper().parse_product(page("ethiopian-yirgacheffe"))
    sidamo = scraper().parse_product(page("ethiopian-sidamo"))
    assert yirgacheffe.region == "Yirgacheffe"
    assert sidamo.region == "Sidama Region"
    assert sidamo.review_issues[0]["field"] == "base_process"


def test_brazil_daterra_and_kenya_thangathi_are_preserved():
    brazil = scraper().parse_product(page("brazilian"))
    kenya = scraper().parse_product(page("kenyan-thangathi"))
    assert brazil.producer == "Daterra"
    assert brazil.package_options[0].price == Decimal("12.75")
    assert kenya.farm_or_station == "Thangathi"
    assert kenya.primary_flavor_text == ["Night flower", "Black currant", "Cedar"]


def test_unknown_process_and_variety_are_flagged_without_blocking_import():
    result = scraper().parse_product(page("sumatran-mandheling"))
    assert result.country == "Indonesia"
    assert result.region == "Sumatra"
    assert {issue["field"] for issue in result.completeness_issues()} == {
        "variety_text",
        "process_text",
    }
    assert all(package.available for package in result.package_options)
