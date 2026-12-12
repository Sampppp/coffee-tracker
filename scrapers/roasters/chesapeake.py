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
    "limited-edition-bird-friendly-guatemala": "Guatemala",
    "bird-friendly-guatemala": "Guatemala",
    "bird-friendly-honduras": "Honduras",
    "nighthawk-decaf": "Honduras",
    "bird-friendly-mexico-1": "Mexico",
    "bird-friendly-ethiopia-non-organic": "Ethiopia",
    "dark-sumatra-1": "Indonesia",
    "bird-friendly-costa-rica": "Costa Rica",
}
PRODUCERS = {
    "limited-edition-bird-friendly-guatemala": "Finca Santa Isabel",
    "bird-friendly-guatemala": "Finca Ceylan y Anexos",
    "bird-friendly-honduras": "Cafe Organico Marcala S.A. (COMSA)",
    "nighthawk-decaf": "Cafe Organico Marcala S.A. (COMSA)",
    "bird-friendly-mexico-1": "Cerro Los Cuernos (CUERNO)",
    "bird-friendly-ethiopia-non-organic": "Asikana Cooperative",
    "dark-sumatra-1": "Arisarina Cooperative",
    "bird-friendly-costa-rica": "Roberto Montero",
}
FARMS = {
    "limited-edition-bird-friendly-guatemala": "Finca Santa Isabel",
    "bird-friendly-guatemala": "Finca Ceylan y Anexos",
    "bird-friendly-costa-rica": "Hacienda la Amistad",
}


@register_scraper("chesapeake")
class ChesapeakeScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        self.client.fetch(urljoin(self.roaster.website_url, "/collections/all-coffees"))
        catalog_url = urljoin(
            self.roaster.website_url,
            "/collections/all-coffees/products.json?limit=250",
        )
        products = json.loads(self.client.fetch(catalog_url).html)["products"]
        self._products_by_handle = {
            product["handle"]: product
            for product in products
            if "Single Origin" in product.get("tags", []) and product["handle"] in COUNTRIES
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
        soup = BeautifulSoup(page.html, "html.parser")
        main = soup.find("main")
        text = clean_text((main or soup).get_text(" ", strip=True)) or ""
        fields = {label: _field(text, label) for label in ("REGION", "PROCESSING", "ELEVATION")}
        process = fields["PROCESSING"]
        review_issues = []
        if handle == "nighthawk-decaf":
            process = "Swiss Water Process decaffeination; base coffee process not stated"
            review_issues.append(
                {
                    "field": "base_process",
                    "message": (
                        "Decaffeination is described but the coffee's base process is not stated"
                    ),
                }
            )
        altitude_min, altitude_max = _altitude(fields["ELEVATION"])
        packages = _packages(product["variants"])
        if not packages:
            raise SkipProduct("No retail package with explicit mass and price was found")
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=COUNTRIES[handle],
            region=_region(fields["REGION"]),
            producer=PRODUCERS.get(handle),
            farm_or_station=FARMS.get(handle),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            process_text=process,
            roast_level_text=_field(text, "Roast Profile"),
            package_options=packages,
            primary_flavor_text=_flavors(_field(text, "Tasting Notes")),
            general_notes=clean_text(
                BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(
                    " ", strip=True
                )
            ),
            review_issues=review_issues,
        )


def _field(text: str, label: str) -> str | None:
    labels = [
        "Roast Profile",
        "Tasting Notes",
        "Body",
        "Size",
        "REGION",
        "PROCESSING",
        "ELEVATION",
        "PRODUCER",
        "Featured Bird",
        "Sumatran Tiger",
    ]
    following = "|".join(re.escape(item) for item in labels if item != label)
    match = re.search(
        rf"\b{re.escape(label)}\s*\.?:?\s*(.*?)\s*(?=\b(?:{following})\s*\.?:?|$)",
        text,
        re.I,
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _region(value: str | None) -> str | None:
    if not value:
        return None
    value = re.sub(r",?\s*(?:Costa Rica,?\s*)?Central America$", "", value, flags=re.I)
    value = re.sub(r"^Indonesia,\s*", "", value, flags=re.I)
    return clean_text(value.strip(" ,;"))


def _altitude(value: str | None) -> tuple[int | None, int | None]:
    if not value:
        return None, None
    numbers = re.findall(r"[\d,]+", value)
    values = [int(number.replace(",", "")) for number in numbers[:2]]
    if not values:
        return None, None
    return values[0], values[1] if len(values) > 1 else None


def _flavors(value: str | None) -> list[str]:
    if not value:
        return []
    value = re.sub(r",?\s+and\s+", ", ", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lb)\b", value, re.I)
    if not match:
        return None
    multiplier = 28.349523125 if match.group(2).lower() == "oz" else 453.59237
    return round(float(match.group(1)) * multiplier)


def _packages(variants: list[dict[str, Any]]) -> list[RawPackageOption]:
    packages = []
    for variant in variants:
        mass = _mass_grams(variant.get("option1") or variant["title"])
        if mass is None:
            continue
        packages.append(
            RawPackageOption(
                name=variant["title"],
                external_variant_id=str(variant["id"]),
                mass_grams=mass,
                price=variant["price"],
                compare_at_price=variant.get("compare_at_price"),
                currency="USD",
                available=bool(variant.get("available")),
                grind_option=variant.get("option2"),
            )
        )
    return packages
