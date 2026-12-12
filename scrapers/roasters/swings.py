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
    "ethiopia-bombe",
    "flores-komodo-dragon",
    "papua-new-guinea-okapa",
    "nicaragua-jinotega",
    "colombia-50-50-copy",
    "decaf-colombia",
    "decaf-espresso",
}
COUNTRIES = {
    "ethiopia-bombe": "Ethiopia",
    "flores-komodo-dragon": "Indonesia",
    "papua-new-guinea-okapa": "Papua New Guinea",
    "nicaragua-jinotega": "Nicaragua",
    "colombia-50-50-copy": "Brazil",
    "decaf-colombia": "Colombia",
    "decaf-espresso": "Colombia",
}
REGIONS = {
    "ethiopia-bombe": "Bensa Woreda",
    "flores-komodo-dragon": "Ngada Regency",
    "papua-new-guinea-okapa": "Okapa",
    "nicaragua-jinotega": "Jinotega",
    "colombia-50-50-copy": "Minas Gerais",
    "decaf-colombia": "Risaralda",
}
PROCESSES = {
    "ethiopia-bombe": "Natural",
    "flores-komodo-dragon": "Wet-Hulled",
    "nicaragua-jinotega": "Washed",
    "colombia-50-50-copy": "Natural",
    "decaf-colombia": "Sugar Cane Decaf",
    "decaf-espresso": "Sugar Cane Decaf",
}
ALTITUDES = {
    "ethiopia-bombe": (2050, None),
    "flores-komodo-dragon": (2100, None),
    "nicaragua-jinotega": (1600, None),
    "colombia-50-50-copy": (1050, 1250),
    "decaf-colombia": (1400, 1800),
}
FLAVORS = {
    "ethiopia-bombe": ["Strawberry", "Kiwi", "Lemon creme"],
    "flores-komodo-dragon": ["Cedar", "Sourdough", "Milk Chocolate"],
    "papua-new-guinea-okapa": ["milk chocolate", "blackberry"],
    "nicaragua-jinotega": ["Cream", "Apple", "Fudge"],
    "colombia-50-50-copy": ["Nutty", "Savory", "Milk Chocolate"],
    "decaf-colombia": ["Panela", "Milk Chocolate"],
    "decaf-espresso": ["Panela", "Milk Chocolate"],
}


@register_scraper("swings")
class SwingsScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        collection_url = urljoin(self.roaster.website_url, "/collections/all-coffee")
        collection = self.client.fetch(collection_url)
        soup = BeautifulSoup(collection.html, "html.parser")
        handles = []
        for link in soup.select('a[href*="/collections/all-coffee/products/"]'):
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
        soup = BeautifulSoup(page.html, "html.parser")
        main = soup.select_one("main") or soup
        page_text = clean_text(main.get_text(" ", strip=True)) or ""
        body = clean_text(
            BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(" ", strip=True)
        )
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No priced retail variant with explicit mass was found")
        review_issues = []
        if handle in {"decaf-colombia", "decaf-espresso"}:
            review_issues.append(
                {
                    "field": "base_process",
                    "message": "Decaffeination is stated but the base process is unknown",
                }
            )
        if handle == "decaf-espresso":
            review_issues.append(
                {
                    "field": "region",
                    "message": "Conflicting written regions require human review",
                    "values": ["Jerico, Huila", "Risaralda"],
                }
            )
        altitude_min, altitude_max = ALTITUDES.get(handle, (None, None))
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=COUNTRIES[handle],
            region=REGIONS.get(handle),
            producer=_producer(handle),
            farm_or_station="Kontama mill" if handle == "ethiopia-bombe" else None,
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            process_text=PROCESSES.get(handle),
            roast_level_text="Medium" if handle == "flores-komodo-dragon" else None,
            package_options=packages,
            primary_flavor_text=FLAVORS.get(handle, []),
            general_notes=body or page_text.split("Learn how to brew", 1)[0],
            review_issues=review_issues,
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


def _producer(handle: str) -> str | None:
    if handle == "ethiopia-bombe":
        return "Daye Bensa Coffee"
    if handle == "nicaragua-jinotega":
        return "19 small producers in Jinotega"
    return None


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)", value.strip(), re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
