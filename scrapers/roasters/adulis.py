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

MAX_RETAIL_MASS_GRAMS = 1000


@register_scraper("adulis")
class AdulisScraper(RoasterScraper):
    version = "2"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        self.client.fetch(urljoin(self.roaster.website_url, "/collections/all"))
        catalog_url = urljoin(self.roaster.website_url, "/products.json?limit=250")
        products = json.loads(self.client.fetch(catalog_url).html)["products"]
        self._products_by_handle = {
            product["handle"]: product
            for product in products
            if product.get("product_type") == "Roasted Ethiopian Coffee"
            and "Bundle" not in product.get("tags", [])
            and _has_small_retail_package(product)
        }
        return [
            urljoin(self.roaster.website_url, f"/products/{handle}")
            for handle in self._products_by_handle
        ]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if product is None:
            raise SkipProduct("Product is not an eligible current single-origin coffee")
        description = (
            clean_text(
                BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(
                    " ", strip=True
                )
            )
            or ""
        )
        mass = _mass_grams(description)
        price = product["variants"][0]["price"]
        if mass is None:
            raise SkipProduct("No explicit retail package mass was found")
        altitude_min, altitude_max = _altitude(description)
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country="Ethiopia",
            region=_region(description),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            process_text=_field(description, "Process"),
            roast_level_text=_field(description, "Roast"),
            package_options=[
                RawPackageOption(
                    name=f"{mass} g / Whole Bean",
                    external_variant_id=str(product["variants"][0]["id"]),
                    mass_grams=mass,
                    price=price,
                    compare_at_price=product["variants"][0].get("compare_at_price"),
                    currency="USD",
                    available=bool(product["variants"][0].get("available")),
                    grind_option="Whole Bean",
                )
            ],
            primary_flavor_text=_flavors(description),
            general_notes=description,
        )


def _has_small_retail_package(product: dict[str, Any]) -> bool:
    description = clean_text(
        BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(" ", strip=True)
    )
    mass = _mass_grams(description or "")
    return mass is not None and mass <= MAX_RETAIL_MASS_GRAMS


def _field(description: str, label: str) -> str | None:
    labels = [
        "Tasting notes",
        "Origin",
        "Altitude",
        "Process",
        "Grade",
        "Roast",
        "Format",
        "Net weight",
        "Brew guide",
    ]
    following = "|".join(re.escape(item) for item in labels if item != label)
    match = re.search(
        rf"\b{re.escape(label)}:\s*(.*?)\s*(?=\b(?:{following})\s*:|$)", description, re.I
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _region(description: str) -> str | None:
    value = _field(description, "Origin")
    if not value:
        return None
    value = re.sub(
        r",?\s*(?:southern|southwest|eastern highlands of)\s+Ethiopia$", "", value, flags=re.I
    )
    return clean_text(value.strip(" ,;"))


def _altitude(description: str) -> tuple[int | None, int | None]:
    value = _field(description, "Altitude")
    if not value:
        return None, None
    match = re.search(r"([\d,]+)[–-]([\d,]+)\s*m\b", value)
    if not match:
        return None, None
    return int(match.group(1).replace(",", "")), int(match.group(2).replace(",", ""))


def _flavors(description: str) -> list[str]:
    value = _field(description, "Tasting notes")
    if not value:
        return []
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _mass_grams(description: str) -> int | None:
    value = _field(description, "Net weight")
    if not value:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)\s*oz\b", value, re.I)
    return round(float(match.group(1)) * 28.349523125) if match else None
