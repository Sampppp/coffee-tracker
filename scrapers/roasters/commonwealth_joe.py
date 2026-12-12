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
    "gunston-willows",
    "yorktown-french-roast",
    "shenandoah-spring",
    "humpback-hike-decaf",
    "tidewater-sunrise",
    "potomac-falls",
    "blue-ridge-bluff",
    "skyline-overlook",
}
COUNTRIES = {
    "gunston-willows": "Colombia",
    "yorktown-french-roast": "Brazil",
    "shenandoah-spring": "Honduras",
    "humpback-hike-decaf": "Nicaragua",
    "tidewater-sunrise": "Ethiopia",
    "potomac-falls": "Peru",
    "blue-ridge-bluff": "Indonesia",
    "skyline-overlook": "Nicaragua",
}
REGIONS = {
    "gunston-willows": (
        "Antioquia / Tolima / Caldas / Valle del Cauca / Huila / Cauca / Santander"
    ),
    "yorktown-french-roast": "Cerrado",
    "shenandoah-spring": "Marcala",
    "tidewater-sunrise": "Limu",
    "potomac-falls": "Rodriguez de Mendoza, Amazonas",
    "skyline-overlook": "San Juan Del Rio Coco, Madriz",
}
PROCESSES = {
    "gunston-willows": "Washed",
    "yorktown-french-roast": "Natural",
    "shenandoah-spring": "Fully Washed",
    "humpback-hike-decaf": "Decaf",
    "tidewater-sunrise": "Washed",
    "potomac-falls": "Fully Washed",
    "blue-ridge-bluff": "Wet Hulled",
    "skyline-overlook": "Fully Washed",
}
VARIETIES = {
    "gunston-willows": ["Caturra", "Typica", "Bourbom"],
    "yorktown-french-roast": ["Mundo Novo", "Yellow Catuai", "Red Catuai", "Acaia"],
    "shenandoah-spring": ["Bourbon", "Catuai", "Caturra", "Typica"],
    "humpback-hike-decaf": ["Bourbon", "Catuai", "Caturra"],
    "tidewater-sunrise": ["Heirloom"],
    "potomac-falls": ["Catimor", "Caturra", "Pache", "Typica"],
    "blue-ridge-bluff": ["Catimor", "Caturra", "Typica"],
    "skyline-overlook": ["Catuai", "Caturra"],
}
PRODUCERS = {
    "shenandoah-spring": "Cafe Organico Marcala, S.A. (COMSA)",
    "potomac-falls": "APROCCURMA",
    "skyline-overlook": "Cooperativa Agraria Fuente de Bendicion",
}
ALTITUDES = {
    "gunston-willows": (1200, 2000),
    "yorktown-french-roast": (915, None),
    "shenandoah-spring": (1220, None),
    "humpback-hike-decaf": (880, None),
    "tidewater-sunrise": (1100, 1800),
    "potomac-falls": (1500, 1800),
    "skyline-overlook": (1000, None),
}
ROASTS = {
    "gunston-willows": "Medium",
    "yorktown-french-roast": "Dark",
    "shenandoah-spring": "Medium",
    "humpback-hike-decaf": "Medium-Dark",
    "tidewater-sunrise": "Medium-Light",
    "potomac-falls": "Medium",
    "blue-ridge-bluff": "Dark",
    "skyline-overlook": "Medium",
}
FLAVORS = {
    "gunston-willows": ["Citric Fruits", "Caramel", "Milk Chocolate"],
    "yorktown-french-roast": ["dark chocolate", "molasses"],
    "shenandoah-spring": ["Red Apple", "Chocolate", "Cacao Powder", "Almond"],
    "humpback-hike-decaf": ["Honey", "Milk Chocolate", "Almond"],
    "tidewater-sunrise": ["Black Tea", "Citrus", "Floral"],
    "potomac-falls": ["Citrus", "Tangerine", "Green Apple"],
    "blue-ridge-bluff": ["Dried Fruits", "Black Licorice", "Bakers Chocolate"],
    "skyline-overlook": ["chocolate", "nuts", "fruit"],
}


@register_scraper("commonwealth-joe")
class CommonwealthJoeScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        self.client.fetch(urljoin(self.roaster.website_url, "/pages/shop-coffee-beans"))
        catalog_url = urljoin(self.roaster.website_url, "/products.json?limit=250")
        products = json.loads(self.client.fetch(catalog_url).html)["products"]
        self._products_by_handle = {
            product["handle"]: product
            for product in products
            if product["handle"] in ELIGIBLE_HANDLES
        }
        return [
            urljoin(self.roaster.website_url, f"/products/{handle}")
            for handle in ELIGIBLE_HANDLES
            if handle in self._products_by_handle
        ]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if product is None:
            raise SkipProduct("Product is not an eligible current single-origin coffee")
        description = clean_text(
            BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(" ", strip=True)
        )
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No priced retail variant with explicit mass was found")
        review_issues = []
        if handle == "humpback-hike-decaf":
            review_issues.append(
                {
                    "field": "base_process",
                    "message": (
                        "Decaf is stated but the base process and decaffeination method are unknown"
                    ),
                }
            )
        if handle == "blue-ridge-bluff":
            review_issues.append(
                {
                    "field": "region",
                    "message": "Conflicting written regions require human review",
                    "values": ["Kerinci, Gunung Tujuh", "Lake Toba, Sumatra"],
                }
            )
        altitude_min, altitude_max = ALTITUDES.get(handle, (None, None))
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=COUNTRIES[handle],
            region=REGIONS.get(handle),
            producer=PRODUCERS.get(handle),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=VARIETIES[handle],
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
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)\b", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
