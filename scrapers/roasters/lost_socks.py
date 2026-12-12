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

ELIGIBLE_HANDLES = {
    "gogogu-ethiopia-copy",
    "el-tempixque",
    "yabitu-koba-ethiopia",
    "yabitu-koba-ethiopia-copy",
    "madre-laura-decaf-10oz",
}
COUNTRIES = {
    "gogogu-ethiopia-copy": "Costa Rica",
    "el-tempixque": "Guatemala",
    "yabitu-koba-ethiopia": "Ethiopia",
    "yabitu-koba-ethiopia-copy": "Ethiopia",
    "madre-laura-decaf-10oz": "Colombia",
}
REGIONS = {
    "gogogu-ethiopia-copy": "Turrialba",
    "el-tempixque": "Antigua",
    "yabitu-koba-ethiopia": "Koba, Uraga, Guji",
    "yabitu-koba-ethiopia-copy": "Koba, Uraga, Guji",
    "madre-laura-decaf-10oz": "Huila",
}
PRODUCERS = {
    "gogogu-ethiopia-copy": "Diego Robelo",
    "el-tempixque": "The Falla Family",
    "yabitu-koba-ethiopia": "Small producers from Uraga",
    "yabitu-koba-ethiopia-copy": "Small producers from Uraga",
    "madre-laura-decaf-10oz": "Multi producer Lot",
}
FARMS = {
    "gogogu-ethiopia-copy": "Aquiares Estate",
    "el-tempixque": "Finca El Tempixque",
}
ALTITUDES = {
    "gogogu-ethiopia-copy": 1200,
    "el-tempixque": 1850,
    "yabitu-koba-ethiopia": 2300,
    "yabitu-koba-ethiopia-copy": 2300,
}
VARIETIES = {
    "gogogu-ethiopia-copy": ["Caturra"],
    "el-tempixque": ["Bourbon", "Caturra"],
    "yabitu-koba-ethiopia": ["Heirloom"],
    "yabitu-koba-ethiopia-copy": ["Heirloom"],
    "madre-laura-decaf-10oz": ["Caturra", "Castillo", "Colombia"],
}
PROCESSES = {
    "gogogu-ethiopia-copy": "Washed",
    "el-tempixque": "Washed",
    "yabitu-koba-ethiopia": "Washed",
    "yabitu-koba-ethiopia-copy": "Natural",
    "madre-laura-decaf-10oz": "Washed; Sugarcane decaffeination",
}
FLAVORS = {
    "gogogu-ethiopia-copy": ["Honey", "Walnut", "Raisin"],
    "el-tempixque": ["Date", "Bing Cherry", "Praline"],
    "yabitu-koba-ethiopia": ["Tamarind", "Oolong", "Clementine"],
    "yabitu-koba-ethiopia-copy": ["Fruit Punch", "Lime", "Kiwi"],
    "madre-laura-decaf-10oz": ["milk chocolate", "caramel", "orange", "tangerine"],
}


@register_scraper("lost-socks")
class LostSocksScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        collection_url = urljoin(self.roaster.website_url, "/collections/coffee")
        collection = self.client.fetch(collection_url)
        soup = BeautifulSoup(collection.html, "html.parser")
        handles = []
        for link in soup.select('a[href*="/collections/coffee/products/"]'):
            handle = urlparse(link["href"]).path.rstrip("/").split("/")[-1]
            if handle in ELIGIBLE_HANDLES:
                handles.append(handle)
        catalog = self.client.fetch(urljoin(self.roaster.website_url, "/products.json?limit=250"))
        products = json.loads(catalog.html)["products"]
        self._products_by_handle = {product["handle"]: product for product in products}
        return [
            urljoin(collection.url, f"/products/{handle}")
            for handle in dict.fromkeys(handles)
            if handle in self._products_by_handle
        ]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if product is None or handle not in ELIGIBLE_HANDLES:
            raise SkipProduct("Product is not an eligible current single-origin coffee")
        description = clean_text(
            BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(" ", strip=True)
        )
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No priced retail variant with explicit mass was found")
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=COUNTRIES[handle],
            region=REGIONS[handle],
            producer=PRODUCERS[handle],
            farm_or_station=FARMS.get(handle),
            altitude_min_masl=ALTITUDES.get(handle),
            variety_text=VARIETIES[handle],
            process_text=PROCESSES[handle],
            roast_level_text="Medium" if handle == "madre-laura-decaf-10oz" else None,
            package_options=packages,
            primary_flavor_text=FLAVORS[handle],
            general_notes=description,
        )

    @staticmethod
    def _packages(variants: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variant in variants:
            size = variant.get("option1") or ""
            mass = _mass_grams(size)
            price = variant.get("price")
            if mass is None or price is None:
                continue
            packages.append(
                RawPackageOption(
                    name=variant.get("title") or size,
                    external_variant_id=str(variant["id"]),
                    mass_grams=mass,
                    price=price,
                    compare_at_price=variant.get("compare_at_price"),
                    currency="USD",
                    available=bool(variant.get("available")),
                    grind_option=variant.get("option2"),
                )
            )
        return packages


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)", value.strip(), re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
