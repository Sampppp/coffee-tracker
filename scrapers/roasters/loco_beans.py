from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

COUNTRIES = {
    "kona-100": "United States",
    "brazilian-xmka2-y46lx": "Bolivia",
    "brazilian": "Brazil",
    "colombian": "Colombia",
    "ethiopian-yirgacheffe": "Ethiopia",
    "ethiopian-sidamo": "Ethiopia",
    "kenyan-thangathi": "Kenya",
    "sumatran-mandheling": "Indonesia",
}
REGIONS = {
    "kona-100": "Kona, Hawaii",
    "ethiopian-yirgacheffe": "Yirgacheffe",
    "ethiopian-sidamo": "Sidama Region",
    "sumatran-mandheling": "Sumatra",
}
PRODUCERS = {"brazilian": "Daterra"}
FARMS = {"kenyan-thangathi": "Thangathi"}
PROCESSES = {
    "kona-100": "Natural",
    "brazilian-xmka2-y46lx": "Natural",
    "ethiopian-sidamo": "Swiss Water decaffeination; base coffee process not stated",
}
FLAVORS = {
    "brazilian-xmka2-y46lx": ["Apricot", "Wine", "Spice", "Raisin", "Ripe plum"],
    "brazilian": ["Bittersweet chocolate", "Hazelnut", "Almond"],
    "colombian": ["Floral", "Cherry", "Red grape", "Brown sugar"],
    "ethiopian-yirgacheffe": ["Berry", "Floral"],
    "ethiopian-sidamo": ["Wine-like", "Fruity"],
    "kenyan-thangathi": ["Night flower", "Black currant", "Cedar"],
}


@register_scraper("loco-beans")
class LoCoBeansScraper(RoasterScraper):
    version = "1"
    request_delay_seconds = 5.0

    def discover_product_urls(self) -> list[str]:
        response = self.client.fetch(urljoin(self.roaster.website_url, "/shop"))
        soup = BeautifulSoup(response.html, "html.parser")
        urls = []
        for link in soup.select('a[href*="/shop/p/"]'):
            handle = link["href"].split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
            if handle not in COUNTRIES:
                continue
            url = urljoin(response.url, f"/shop/p/{handle}")
            if url not in urls:
                urls.append(url)
        return urls

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        if handle not in COUNTRIES:
            raise SkipProduct("Product is not an eligible current single-origin coffee")
        product = _product_data(page.html)
        mass = _mass_grams(product["title"])
        if mass is None:
            raise SkipProduct("No explicit retail package mass was found")
        review_issues = []
        if handle == "ethiopian-sidamo":
            review_issues.append(
                {
                    "field": "base_process",
                    "message": (
                        "Decaffeination is named but the coffee's base process is not stated"
                    ),
                }
            )
        packages = _packages(product.get("variants", []), mass)
        if not packages:
            raise SkipProduct("No current priced grind variants were found")
        description = clean_text(
            BeautifulSoup(product.get("description") or "", "html.parser").get_text(" ", strip=True)
        )
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/shop/p/{handle}"),
            external_product_id=product["id"],
            country=COUNTRIES[handle],
            region=REGIONS.get(handle),
            producer=PRODUCERS.get(handle),
            farm_or_station=FARMS.get(handle),
            variety_text=["Pacamara"] if handle == "brazilian-xmka2-y46lx" else [],
            process_text=PROCESSES.get(handle),
            package_options=packages,
            primary_flavor_text=FLAVORS.get(handle, []),
            general_notes=description,
            review_issues=review_issues,
        )


def _product_data(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    for element in soup.select("[data-context]"):
        try:
            data = json.loads(element["data-context"])
        except (TypeError, json.JSONDecodeError):
            continue
        product = data.get("product")
        if isinstance(product, dict) and product.get("variants"):
            return product
    raise SkipProduct("No embedded Squarespace product and variant data was found")


def _mass_grams(value: str) -> int | None:
    match = re.search(r"\b(\d+(?:\.\d+)?)\s*oz\b", value, re.I)
    return round(float(match.group(1)) * 28.349523125) if match else None


def _packages(variants: list[dict[str, Any]], mass: int) -> list[RawPackageOption]:
    packages = []
    for variant in variants:
        price = variant.get("price") or {}
        if price.get("value") is None:
            continue
        grind = (variant.get("attributes") or {}).get("Grind")
        packages.append(
            RawPackageOption(
                name=f"11 oz / {grind}" if grind else "11 oz",
                external_variant_id=variant.get("id"),
                mass_grams=mass,
                price=price["value"],
                currency=price.get("currency", "USD"),
                available=not variant.get("soldOut", False),
                grind_option=grind,
            )
        )
    return packages
