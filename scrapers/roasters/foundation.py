from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

API_ROOT = (
    "https://cdn5.editmysite.com/app/store/api/v28/editor/users/154229239/sites/314621876518290207"
)
LOCATION_ID = "LF7ANJ0N7V8Y0"
ELIGIBLE_PRODUCTS = {
    "Brazil - 12 oz": "Brazil",
    "Rwanda 8 oz": "Rwanda",
    "Anarobic Ethiopia - 8 oz": "Ethiopia",
    "Ethiopia Sidamo (n) - 12 oz": "Ethiopia",
    "Kenya AA - 12 oz": "Kenya",
    "Burundi - 8oz": "Burundi",
    "Anarobic Colombia - 8 oz": "Colombia",
}


@register_scraper("foundation")
class FoundationScraper(RoasterScraper):
    version = "1"
    request_delay_seconds = 5.0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products: dict[str, dict[str, Any]] = {}
        self._skus: dict[str, list[dict[str, Any]]] = {}

    def discover_product_urls(self) -> list[str]:
        catalog_url = (
            f"{API_ROOT}/products?per_page=200&sort_by=popularity_score"
            "&sort_order=desc&excluded_fulfillment=dine_in"
        )
        products = json.loads(self.client.fetch(catalog_url).html)["data"]
        urls = []
        for summary in products:
            if summary["name"] not in ELIGIBLE_PRODUCTS:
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
            raise SkipProduct("No current eligible Square catalog record was found")
        title = product["name"]
        mass = _mass_grams(title)
        if mass is None:
            raise SkipProduct("No explicit retail package mass was found in the listing title")
        description = clean_text(
            BeautifulSoup(product.get("short_description") or "", "html.parser").get_text(
                " ", strip=True
            )
        )
        review_issues = []
        process = None
        if title == "Ethiopia Sidamo (n) - 12 oz":
            process = "Natural"
        elif title.startswith("Anarobic "):
            process = "Anaerobic; base process not stated"
            review_issues.append(
                {
                    "field": "base_process",
                    "message": (
                        "Anaerobic processing is named but no standard base process is stated"
                    ),
                }
            )
        packages = self._packages(product_id, mass)
        if not packages:
            raise SkipProduct("No current priced SKU was found")
        return RawCoffeeProduct(
            name=title,
            product_url=product["absolute_site_link"],
            external_product_id=product["id"],
            country=ELIGIBLE_PRODUCTS[title],
            region="Sidamo" if "Sidamo" in title else None,
            process_text=process,
            package_options=packages,
            general_notes=description,
            review_issues=review_issues,
        )

    def _packages(self, product_id: str, mass: int) -> list[RawPackageOption]:
        packages = []
        for sku in self._skus.get(product_id, []):
            price = sku.get("price") or {}
            current = price.get("current_subunits")
            if current is None:
                continue
            regular = price.get("regular_subunits")
            compare_at = (
                Decimal(regular) / 100 if regular is not None and regular > current else None
            )
            packages.append(
                RawPackageOption(
                    name=sku.get("name") or f"{mass} g",
                    external_variant_id=sku.get("id"),
                    mass_grams=mass,
                    price=str(Decimal(current) / 100),
                    compare_at_price=compare_at,
                    currency="USD",
                    available=not sku.get("sold_out", False),
                )
            )
        return packages


def _mass_grams(value: str) -> int | None:
    match = re.search(r"\b(\d+(?:\.\d+)?)\s*oz\b", value, re.I)
    return round(float(match.group(1)) * 28.349523125) if match else None
