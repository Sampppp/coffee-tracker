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
    "https://cdn5.editmysite.com/app/store/api/v28/editor/users/131808023/sites/870866401611116260"
)
LOCATION_ID = "5TCJYTS0A7S17"
ELIGIBLE_NAMES = {
    "Guatemala - Fair Trade Organic",
    "Decaf Brazil - Water Process",
    "Brazil",
    "Adventure Monsooned Malabar",
    "Papua New Guinea",
    "Ethiopia Yirgacheffe Natural",
    "Colombia - Direct Trade",
    "Costa Rica Honey Process",
    "Decaf Mexico - Water Process",
    "Kenya",
    "Adventure Jamaica Blue Mountain",
    "Adventure El Salvador Anaerobic Natural",
    "Adventure Yemen",
    "Adventure Java Anaerobic Natural",
    "Adventure Ethiopia Anaerobic Natural Process - Organic",
}
COUNTRIES = {
    "Guatemala - Fair Trade Organic": "Guatemala",
    "Decaf Brazil - Water Process": "Brazil",
    "Brazil": "Brazil",
    "Adventure Monsooned Malabar": "India",
    "Papua New Guinea": "Papua New Guinea",
    "Ethiopia Yirgacheffe Natural": "Ethiopia",
    "Colombia - Direct Trade": "Colombia",
    "Costa Rica Honey Process": "Costa Rica",
    "Decaf Mexico - Water Process": "Mexico",
    "Kenya": "Kenya",
    "Adventure Jamaica Blue Mountain": "Jamaica",
    "Adventure El Salvador Anaerobic Natural": "El Salvador",
    "Adventure Yemen": "Yemen",
    "Adventure Java Anaerobic Natural": "Indonesia",
    "Adventure Ethiopia Anaerobic Natural Process - Organic": "Ethiopia",
}
PRODUCERS = {
    "Guatemala - Fair Trade Organic": "ASPROCDEGUA",
    "Decaf Brazil - Water Process": "Various smallholders",
    "Papua New Guinea": "Various smallholder farmers",
    "Colombia - Direct Trade": "Taborda Rojas family",
    "Costa Rica Honey Process": "Eduardo Navarro Jiminez and Juan Carlos Navarro Ceciliano",
    "Adventure Jamaica Blue Mountain": "Trumpet Tree Coffee Factory",
    "Adventure Yemen": "About 100 farmers",
}
FARMS = {
    "Papua New Guinea": "Kenta Plantation Mill",
    "Ethiopia Yirgacheffe Natural": "Chelchele washing station",
    "Colombia - Direct Trade": "Finca La Vega",
    "Costa Rica Honey Process": "Coffee NACE Micromill",
}
LABELS = [
    "ROAST",
    "THE ROAST",
    "THE CUP",
    "ORIGIN",
    "COUNTRY",
    "REGION",
    "Region",
    "FARM",
    "VARIETAL",
    "VARIETY",
    "ALTITUDE",
    "PROCESS",
    "THE STORY",
]


@register_scraper("caffe-amouri")
class CaffeAmouriScraper(RoasterScraper):
    version = "1"
    request_delay_seconds = 5.0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products: dict[str, dict[str, Any]] = {}
        self._skus: dict[str, list[dict[str, Any]]] = {}

    def discover_product_urls(self) -> list[str]:
        products = []
        for page_number in (1, 2):
            catalog_url = (
                f"{API_ROOT}/products?page={page_number}&per_page=120&sort_by=popularity_score"
                "&sort_order=desc&excluded_fulfillment=dine_in"
            )
            products.extend(json.loads(self.client.fetch(catalog_url).html)["data"])
        urls = []
        for summary in products:
            if summary["name"] not in ELIGIBLE_NAMES:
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
        fields = {label: _field(description, label) for label in LABELS}
        process = fields["PROCESS"]
        if title == "Decaf Mexico - Water Process":
            process = f"{process}; water-process decaffeination"
        review_issues = []
        if title == "Adventure Monsooned Malabar":
            review_issues.append(
                {
                    "field": "base_process",
                    "message": "Monsoon curing is described but no standard base process is stated",
                }
            )
        packages = self._packages(product_id)
        if not packages:
            raise SkipProduct("No priced retail package with explicit mass was found")
        altitude_min, altitude_max = _altitude(fields["ALTITUDE"])
        roast = fields["ROAST"] or fields["THE ROAST"]
        if roast == "Light to Medium":
            roast = "Light-Medium"
        return RawCoffeeProduct(
            name=title,
            product_url=product["absolute_site_link"],
            external_product_id=product["id"],
            country=COUNTRIES[title],
            region=fields["REGION"] or fields["Region"],
            producer=PRODUCERS.get(title),
            farm_or_station=FARMS.get(title),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=_varieties(fields["VARIETAL"] or fields["VARIETY"]),
            process_text=process,
            roast_level_text=roast,
            package_options=packages,
            primary_flavor_text=_flavors(fields["THE CUP"]),
            general_notes=description,
            review_issues=review_issues,
        )

    def _packages(self, product_id: str) -> list[RawPackageOption]:
        packages = []
        for sku in self._skus.get(product_id, []):
            mass = _mass_grams(sku.get("name") or "")
            price = (sku.get("price") or {}).get("current_subunits")
            if mass is None or price is None:
                continue
            packages.append(
                RawPackageOption(
                    name=sku["name"],
                    external_variant_id=sku.get("id"),
                    mass_grams=mass,
                    price=str(price / 100),
                    currency="USD",
                    available=not sku.get("sold_out", False),
                )
            )
        return packages


def _field(description: str, label: str) -> str | None:
    following = "|".join(re.escape(item) for item in LABELS if item != label)
    match = re.search(
        rf"\b{re.escape(label)}\s*:\s*(.*?)\s*(?=\b(?:{following})\s*:|$)",
        description,
        re.I,
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _varieties(value: str | None) -> list[str]:
    if not value:
        return []
    value = re.sub(r"\s+(?:varietals|cultivars)$", "", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _altitude(value: str | None) -> tuple[int | None, int | None]:
    if not value:
        return None, None
    match = re.search(r"([\d,]+)(?:[–-]([\d,]+))?", value)
    if not match:
        return None, None
    return (
        int(match.group(1).replace(",", "")),
        int(match.group(2).replace(",", "")) if match.group(2) else None,
    )


def _flavors(value: str | None) -> list[str]:
    if not value:
        return []
    value = re.sub(r"^Our darker roasted decaf\.\s*", "", value, flags=re.I)
    value = re.sub(r"^The lightest of our dark roasts\.\s*", "", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*oz", value.strip(), re.I)
    return round(float(match.group(1)) * 28.349523125) if match else None
