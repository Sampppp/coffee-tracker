from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

API_ROOT = (
    "https://cdn5.editmysite.com/app/store/api/v28/editor/users/124848388/sites/447159923311700374"
)
LOCATION_ID = "ERMNJBZANYH54"
BAG_URL_PATTERN = re.compile(r"/product/[^/]*8-?oz-bag/", re.IGNORECASE)
COUNTRY_PREFIXES = {
    "BI": "Burundi",
    "CO": "Colombia",
    "ET": "Ethiopia",
    "HN": "Honduras",
    "ID": "Indonesia",
    "RW": "Rwanda",
}


@register_scraper("nagadi")
class NagadiScraper(RoasterScraper):
    version = "1"
    request_delay_seconds = 5.0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products: dict[str, dict[str, Any]] = {}
        self._skus: dict[str, list[dict[str, Any]]] = {}

    def discover_product_urls(self) -> list[str]:
        sitemap_url = urljoin(self.roaster.website_url, "/sitemap.xml")
        response = self.client.fetch(sitemap_url)
        urls = re.findall(r"<loc>(.*?)</loc>", response.html)
        product_urls = [url for url in urls if BAG_URL_PATTERN.search(url)]
        for url in product_urls:
            product_id = url.rstrip("/").rsplit("/", 1)[-1]
            api_url = f"{API_ROOT}/store-locations/{LOCATION_ID}/products/{product_id}"
            product = json.loads(self.client.fetch(api_url).html)["data"]
            skus = json.loads(self.client.fetch(f"{api_url}/skus?per_page=100").html)["data"]
            self._products[product_id] = product
            self._skus[product_id] = skus
        return list(dict.fromkeys(product_urls))

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        product_id = urlparse(page.url).path.rstrip("/").rsplit("/", 1)[-1]
        product = self._products.get(product_id)
        if product is None:
            raise SkipProduct("No current Square catalog record was found")
        title = product["name"]
        mass_grams = _mass_grams(title)
        if mass_grams is None:
            raise SkipProduct("No retail package mass was found in the product title")
        packages = self._packages(product_id, mass_grams)
        if not packages:
            raise SkipProduct("No priced retail package was found")

        return RawCoffeeProduct(
            name=title,
            product_url=product["absolute_site_link"],
            external_product_id=product_id,
            country=_country(title),
            region=_region(title),
            farm_or_station=_farm(title),
            variety_text=["Chiroso"] if re.search(r"\bChiroso\b", title, re.I) else [],
            package_options=packages,
        )

    def _packages(self, product_id: str, mass_grams: int) -> list[RawPackageOption]:
        packages = []
        for sku in self._skus.get(product_id, []):
            price = (sku.get("price") or {}).get("current_subunits")
            if price is None:
                continue
            name = "8 oz bag" if sku.get("name") == "Regular" else sku["name"]
            packages.append(
                RawPackageOption(
                    name=name,
                    external_variant_id=sku.get("id"),
                    mass_grams=mass_grams,
                    price=str(price / 100),
                    currency="USD",
                    available=not sku.get("sold_out", False),
                )
            )
        return packages


def _country(title: str) -> str | None:
    match = re.match(r"([A-Z]{2})-", title)
    return COUNTRY_PREFIXES.get(match.group(1)) if match else None


def _region(title: str) -> str | None:
    for place in ("Chelchele", "Takengon"):
        if re.search(rf"\b{place}\b", title, re.I):
            return place
    return None


def _farm(title: str) -> str | None:
    match = re.search(r"\b(Finca Loma Verde|Gera Estate|Butare Farm)\b", title, re.I)
    return clean_text(match.group(1)) if match else None


def _mass_grams(title: str) -> int | None:
    match = re.search(r"\b8\s*oz\.?\s+bag\b", title, re.I)
    return 227 if match else None
