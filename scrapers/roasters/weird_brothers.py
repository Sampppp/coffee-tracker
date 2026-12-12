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

ELIGIBLE_HANDLES = {"peru-copy", "costa-rica", "ethiopia-yirgacheffe", "bolivia", "tanzania"}
COUNTRIES = {
    "peru-copy": "Peru",
    "costa-rica": "Costa Rica",
    "ethiopia-yirgacheffe": "Ethiopia",
    "bolivia": "Bolivia",
    "tanzania": "Tanzania",
}
REGIONS = {
    "peru-copy": "Joen, Cajamarca",
    "costa-rica": "Moravia, Central Valley",
    "ethiopia-yirgacheffe": "Yirgacheffe",
    "bolivia": "Caranavi",
    "tanzania": "Southern Blend",
}
PROCESSES = {
    "peru-copy": "Washed",
    "costa-rica": "Honey",
    "ethiopia-yirgacheffe": "Natural",
    "bolivia": "Washed",
    "tanzania": "Washed",
}
ROASTS = {
    "peru-copy": "Light-Medium",
    "costa-rica": "Medium",
    "ethiopia-yirgacheffe": "Light-Medium",
    "bolivia": "Medium",
    "tanzania": "Light-Medium",
}
FLAVORS = {
    "peru-copy": ["Jasmine with Fresh Orange", "Stone Fruit", "Dried Floral Flavors"],
    "costa-rica": ["Cooked red grape", "cocoa", "clove", "fresh cranberry flavors"],
    "ethiopia-yirgacheffe": ["Jasmine", "black tea", "cooked blackberry"],
    "bolivia": ["Citrus zest", "hazelnut", "sweet caramel"],
    "tanzania": ["Praline", "malt", "mellow fresh fruit flavors"],
}


@register_scraper("weird-brothers")
class WeirdBrothersScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        collection_url = urljoin(self.roaster.website_url, "/collections/single-origin-coffee")
        collection = self.client.fetch(collection_url)
        soup = BeautifulSoup(collection.html, "html.parser")
        handles = []
        for link in soup.select('a[href*="/collections/single-origin-coffee/products/"]'):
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
        review_issues = []
        if handle == "ethiopia-yirgacheffe":
            review_issues.append(
                {
                    "field": "base_process",
                    "message": "Narrative says depulped before drying but the label says Natural",
                    "value": "Natural",
                }
            )
        if handle == "tanzania":
            review_issues.append(
                {
                    "field": "region",
                    "message": "Region is written only as 'Southern Blend' and needs clarification",
                    "value": "Southern Blend",
                }
            )
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=COUNTRIES[handle],
            region=REGIONS[handle],
            producer="Gilmer Mejia" if handle == "peru-copy" else None,
            farm_or_station=("Finca Ecológica Agua Colorada" if handle == "peru-copy" else None),
            variety_text=["Gesha"] if handle == "peru-copy" else [],
            process_text=PROCESSES[handle],
            roast_level_text=ROASTS[handle],
            package_options=packages,
            primary_flavor_text=FLAVORS[handle],
            general_notes=description,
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


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)", value.strip(), re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
