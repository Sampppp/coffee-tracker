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
    "https://cdn5.editmysite.com/app/store/api/v28/editor/users/124456925/sites/904868214454713832"
)
LOCATION_ID = "ZDMCR9PQW464V"
COUNTRY_PATTERN = re.compile(r"\b(Ethiopia|Colombia)\b", re.I)


@register_scraper("do-coffee")
class DoCoffeeScraper(RoasterScraper):
    version = "1"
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
            if not COUNTRY_PATTERN.search(summary["name"]) or re.search(
                r"\bblend\b", summary["name"], re.I
            ):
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
        description = clean_text(
            BeautifulSoup(product.get("short_description") or "", "html.parser").get_text(
                " ", strip=True
            )
        )
        country_match = COUNTRY_PATTERN.search(title)
        packages = self._packages(product_id)
        if not packages:
            raise SkipProduct("No priced retail bag with explicit mass was found")
        return RawCoffeeProduct(
            name=title,
            product_url=product["absolute_site_link"],
            external_product_id=product["id"],
            country=country_match.group(1).title() if country_match else None,
            region="Guji" if title.casefold().startswith("guji ") else None,
            process_text=_process(description or ""),
            package_options=packages,
            primary_flavor_text=_flavors(description or ""),
            general_notes=description,
        )

    def _packages(self, product_id: str) -> list[RawPackageOption]:
        packages = []
        for sku in self._skus.get(product_id, []):
            name = sku.get("name") or "Bag"
            mass = _mass_grams(name)
            price_data = sku.get("price") or {}
            price = price_data.get("current_subunits")
            regular = price_data.get("regular_subunits")
            if mass is None or price is None:
                continue
            packages.append(
                RawPackageOption(
                    name=name,
                    external_variant_id=sku.get("id"),
                    mass_grams=mass,
                    price=str(price / 100),
                    compare_at_price=(
                        str(regular / 100) if regular is not None and regular > price else None
                    ),
                    currency="USD",
                    available=not sku.get("sold_out", False),
                )
            )
        return packages


def _process(description: str) -> str | None:
    match = re.search(
        r"\bProcess\s*:\s*(Washed|Natural|Honey|Wet[-\s]+Hulled)\b", description, re.I
    )
    return match.group(1).title() if match else None


def _flavors(description: str) -> list[str]:
    match = re.search(r"\bNotes?\s*:\s*(.+)$", description, re.I)
    if not match:
        return []
    value = re.sub(r"\s+with\s+.*?(?:acidity|body).*$", "", match.group(1), flags=re.I)
    value = re.sub(r",?\s+(?:and|&)\s+", ",", value, flags=re.I)
    flavors = []
    for part in value.split(","):
        note = clean_text(part.strip(" ."))
        if note and not re.search(r"\bacidity\b|\bbody\b", note, re.I):
            flavors.append(note)
    return flavors


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)(?:\s+bag)?", value.strip(), re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
