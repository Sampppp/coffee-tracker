from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

API_ROOT = (
    "https://cdn5.editmysite.com/app/store/api/v28/editor/users/130512256/sites/327558691562240739"
)
LOCATION_ID = "VJNDCEGZFG41R"
PRODUCT_PATTERN = re.compile(r"\b(?:Caturra|Geisha)\b", re.I)
GREEN_PATTERN = re.compile(r"\b(?:green|unroasted|raw)\b", re.I)
FARM_ALTITUDE_MASL = 1500


@register_scraper("via-volcan")
class ViaVolcanScraper(RoasterScraper):
    version = "2"
    request_delay_seconds = 5.0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products: dict[str, dict[str, Any]] = {}
        self._skus: dict[str, list[dict[str, Any]]] = {}

    def discover_product_urls(self) -> list[str]:
        catalog_url = (
            f"{API_ROOT}/products?per_page=120&sort_by=popularity_score"
            "&sort_order=desc&excluded_fulfillment=dine_in"
        )
        products = json.loads(self.client.fetch(catalog_url).html)["data"]
        urls = []
        for summary in products:
            if not PRODUCT_PATTERN.search(summary["name"]) or GREEN_PATTERN.search(summary["name"]):
                continue
            product_id = summary["id"]
            api_url = f"{API_ROOT}/store-locations/{LOCATION_ID}/products/{product_id}"
            product = json.loads(self.client.fetch(api_url).html)["data"]
            skus = json.loads(self.client.fetch(f"{api_url}/skus?per_page=100").html)["data"]
            for key in {product_id, product["site_product_id"]}:
                self._products[key] = product
                self._skus[key] = skus
            urls.append(product["absolute_site_link"])
        return urls

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        product_id = urlparse(page.url).path.rstrip("/").rsplit("/", 1)[-1]
        product = self._products.get(product_id)
        if product is None:
            raise SkipProduct("No current Square catalog record was found")
        title = product["name"]
        description = (
            clean_text(
                BeautifulSoup(product.get("short_description") or "", "html.parser").get_text(
                    " ", strip=True
                )
            )
            or ""
        )
        mass = _mass_grams(title)
        packages = self._packages(product_id, title, mass)
        if not packages:
            raise SkipProduct("No priced retail package was found")
        variety = "Caturra" if re.search(r"\bCaturra\b", title, re.I) else "Geisha"
        return RawCoffeeProduct(
            name=title,
            product_url=product["absolute_site_link"],
            external_product_id=product["id"],
            country="Panama"
            if re.search(r"\bfrom our farm in Panama\b", description, re.I)
            else None,
            altitude_min_masl=_altitude(description) or FARM_ALTITUDE_MASL,
            variety_text=[variety],
            process_text=_process(description),
            package_options=packages,
            primary_flavor_text=_flavors(description),
            general_notes=description or None,
        )

    def _packages(
        self, product_id: str, title: str, title_mass: int | None
    ) -> list[RawPackageOption]:
        packages = []
        for sku in self._skus.get(product_id, []):
            sku_name = sku.get("name") or "Regular"
            mass = title_mass or _mass_grams(sku_name)
            price = (sku.get("price") or {}).get("current_subunits")
            if mass is None or price is None:
                continue
            grind = sku_name if sku_name.endswith("Grind") or sku_name == "Whole Bean" else None
            name = f"{title} / {grind}" if grind else (title if sku_name == "Regular" else sku_name)
            packages.append(
                RawPackageOption(
                    name=name,
                    external_variant_id=sku.get("id"),
                    mass_grams=mass,
                    price=str(price / 100),
                    currency="USD",
                    available=not sku.get("sold_out", False),
                    grind_option=grind,
                )
            )
        return packages


def _process(description: str) -> str | None:
    if re.search(r"\bWashed process\b", description, re.I):
        return "Washed"
    if re.search(r"\bNaturally processed\b", description, re.I):
        return "Natural"
    return None


def _altitude(description: str) -> int | None:
    match = re.search(r"Average altitude:\s*([\d,]+) meters", description, re.I)
    return int(match.group(1).replace(",", "")) if match else None


def _flavors(description: str) -> list[str]:
    match = re.search(r"notes of ([^,]+) and ([^,]+),", description, re.I)
    return [clean_text(match.group(1)), clean_text(match.group(2))] if match else []


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)\s+bag\b", value, re.I)
    if match:
        amount = float(match.group(1))
        multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
        return round(amount * multiplier)
    match = re.search(r"\b1\s*lb\b", value, re.I)
    return 454 if match else None
