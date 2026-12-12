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

EXCLUDED_HANDLES = {"gift", "3oz", "unroasted-coffee-beans"}
MAX_RETAIL_MASS_GRAMS = 1000


@register_scraper("harrar")
class HarrarScraper(RoasterScraper):
    version = "2"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        self.client.fetch(self.roaster.website_url)
        catalog_url = urljoin(self.roaster.website_url, "/products.json?limit=250")
        products = json.loads(self.client.fetch(catalog_url).html)["products"]
        self._products_by_handle = {
            product["handle"]: product
            for product in products
            if product["handle"] not in EXCLUDED_HANDLES and _has_small_retail_package(product)
        }
        return [
            urljoin(self.roaster.website_url, f"/products/{handle}")
            for handle in self._products_by_handle
        ]

    def parse_products(self, page: ProductPage) -> list[RawCoffeeProduct]:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if product is None:
            raise SkipProduct("Product is not in the current catalog")
        return [self.parse_product(page)]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if product is None:
            raise SkipProduct("Product is not an eligible roasted single-origin coffee")
        description = (
            clean_text(
                BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(
                    " ", strip=True
                )
            )
            or ""
        )
        country_text = _field(description, "Country")
        country = "Colombia" if "Colombia" in f"{product['title']} {country_text}" else "Ethiopia"
        region = _region(country_text, country)
        altitude_min, altitude_max = _altitude(description)
        process = _field(description, "Milling Process") or _field(description, "Process")
        roast = _field(description, "Roast")
        review_issues = []
        if roast and roast.startswith("Special"):
            review_issues.append(
                {
                    "field": "roast_level",
                    "message": f"Nonstandard roast designation {roast!r} requires review",
                }
            )
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=country,
            region=region,
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=_varieties(description),
            process_text=process,
            roast_level_text=roast,
            package_options=_packages(product),
            primary_flavor_text=_flavors(description),
            general_notes=description or None,
            review_issues=review_issues,
        )


def _has_small_retail_package(product: dict[str, Any]) -> bool:
    return any(
        package.mass_grams is not None and package.mass_grams <= MAX_RETAIL_MASS_GRAMS
        for package in _packages(product)
    )


def _field(description: str, label: str) -> str | None:
    labels = [
        "Flavors",
        "Body",
        "Acidity",
        "Roast",
        "Country",
        "Elevation",
        "Arabica Variety",
        "Milling Process",
        "Process",
        "Harvest",
        "Drying",
        "Export",
    ]
    following = "|".join(re.escape(item) for item in labels if item != label)
    match = re.search(
        rf"\b{re.escape(label)}\s*:\s*(.*?)\s*(?=\b(?:{following})\s*:|$)",
        description,
        re.I,
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _region(country_text: str | None, country: str) -> str | None:
    if not country_text:
        return None
    value = re.sub(country, "", country_text, flags=re.I)
    value = re.sub(r"\bDecaf\b", "", value, flags=re.I)
    return clean_text(value.strip(" ,;")) or None


def _altitude(description: str) -> tuple[int | None, int | None]:
    value = _field(description, "Elevation")
    if not value:
        return None, None
    match = re.search(r"(\d{3,4})(?:\s*-\s*(\d{3,4}))?", value)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2)) if match.group(2) else None


def _varieties(description: str) -> list[str]:
    value = _field(description, "Arabica Variety")
    if not value:
        return []
    value = re.sub(r"\s+varieties$", "", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _flavors(description: str) -> list[str]:
    value = _field(description, "Flavors")
    if not value:
        return []
    value = re.sub(r",?\s+and\s+", ",", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _packages(product: dict[str, Any]) -> list[RawPackageOption]:
    packages = []
    for variant in product.get("variants", []):
        title = variant.get("title") or "Package"
        size = title.rsplit("/", 1)[-1] if "/" in title else product["title"]
        mass = _mass_grams(size)
        if mass is None:
            mass = _mass_grams(title)
        price = variant.get("price")
        if mass is None or price is None:
            continue
        grind = title.rsplit("/", 1)[0].strip() if "/" in title else None
        packages.append(
            RawPackageOption(
                name=title,
                external_variant_id=str(variant["id"]),
                mass_grams=mass,
                price=price,
                compare_at_price=variant.get("compare_at_price"),
                currency="USD",
                available=bool(variant.get("available")),
                grind_option=grind,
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
