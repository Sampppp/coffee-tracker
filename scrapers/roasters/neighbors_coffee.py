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

COUNTRIES = [
    "Brazil",
    "Colombia",
    "Costa Rica",
    "Ecuador",
    "El Salvador",
    "Ethiopia",
    "Guatemala",
    "Honduras",
    "Kenya",
    "Nicaragua",
    "Panama",
    "Peru",
]


@register_scraper("neighbors-coffee")
class NeighborsCoffeeScraper(RoasterScraper):
    version = "2"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        response = self.client.fetch(urljoin(self.roaster.website_url, "/products.json?limit=250"))
        products = json.loads(response.html)["products"]
        eligible = [
            product
            for product in products
            if product.get("product_type") == "Coffee Beans"
            and "single origin" in product["title"].casefold()
            and not re.search(r"\bblend\b", product["title"], re.I)
        ]
        self._products_by_handle = {product["handle"]: product for product in eligible}
        return [urljoin(response.url, f"/products/{product['handle']}") for product in eligible]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if product is None:
            raise SkipProduct("Product is not an eligible individually sold single-origin coffee")
        soup = BeautifulSoup(page.html, "html.parser")
        details = _details(soup)
        origin = details.get("Origin")
        country = _country(origin or "")
        variety_text = details.get("Varietals") or details.get("Varietal")
        process = details.get("Process")
        review_issues = []
        if process and not re.search(
            r"\b(?:washed|natural|honey|pulped\s+natural|wet[-\s]+hulled)\b", process, re.I
        ):
            review_issues.append(
                {"field": "base_process", "message": f"No conclusive base process in {process!r}"}
            )
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No priced retail packages were found")
        description = BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(
            " ", strip=True
        )

        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=country,
            region=_region(origin, country),
            producer=details.get("Producers") or details.get("Producer"),
            farm_or_station=details.get("Farm") or details.get("Estate") or details.get("Station"),
            altitude_min_masl=_altitude(details.get("Altitude") or details.get("Elevation")),
            variety_text=_split_varietals(variety_text),
            process_text=process,
            roast_level_text=details.get("Roast") or details.get("Roast Level"),
            package_options=packages,
            primary_flavor_text=_split_list(details.get("Notes") or details.get("Tasting Notes")),
            general_notes=clean_text(description),
            review_issues=review_issues,
        )

    def _packages(self, variants: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variant in variants:
            size = variant.get("option1") or variant.get("title") or ""
            if variant.get("price") is None:
                continue
            packages.append(
                RawPackageOption(
                    name=variant.get("title") or size,
                    external_variant_id=str(variant["id"]),
                    mass_grams=_mass_grams(size),
                    price=variant["price"],
                    compare_at_price=variant.get("compare_at_price"),
                    available=bool(variant.get("available")),
                )
            )
        return packages


def _details(soup: BeautifulSoup) -> dict[str, str]:
    values = {}
    for label in soup.select(".details .label"):
        value = label.find_next_sibling(class_="value")
        if value:
            text = clean_text(value.get_text(" ", strip=True))
            if text:
                values[clean_text(label.get_text(" ", strip=True))] = text
    return values


def _country(origin: str) -> str | None:
    return next(
        (
            country
            for country in COUNTRIES
            if re.search(rf"\b{re.escape(country)}\b", origin, re.IGNORECASE)
        ),
        None,
    )


def _region(origin: str | None, country: str | None) -> str | None:
    if not origin:
        return None
    if not country:
        return clean_text(origin)
    return clean_text(re.sub(rf"\b{re.escape(country)}\b", "", origin, flags=re.I).strip(" ,;"))


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    value = value.replace("•", ",")
    value = re.sub(r",\s*and\s+", ",", value)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _split_varietals(value: str | None) -> list[str]:
    if not value:
        return []
    # Codes enclosed together are separate cultivars, not one long variety name.
    value = re.sub(r"\(([^)]*[•,][^)]*)\)", r"• \1", value)
    return _split_list(value)


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?|kg|g)\b", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).casefold()
    multiplier = {"oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237, "kg": 1000, "g": 1}
    return round(amount * multiplier[unit])


def _altitude(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"(\d{3,4})", value)
    return int(match.group(1)) if match else None
