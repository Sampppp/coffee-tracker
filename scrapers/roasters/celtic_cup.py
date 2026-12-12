from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from httpx import HTTPStatusError

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

API_ROOT = (
    "https://cdn5.editmysite.com/app/store/api/v28/editor/users/138516200/sites/609518660606172193"
)
LOCATION_ID = "LAS4WZHKBMJEM"
CATEGORY_IDS = ["BRNZPUVRB44U3TTZDFUP3CQM", "S7VSSYBNCIWWJAAFRLSKAY3D"]
COUNTRY_PATTERNS = [
    (r"^Colombia\b", "Colombia"),
    (r"^Costa Rica\b", "Costa Rica"),
    (r"^Ethiopia\b", "Ethiopia"),
    (r"^Kenya\b", "Kenya"),
    (r"^Nicaragua\b", "Nicaragua"),
    (r"^Sumatra\b", "Indonesia"),
    (r"^Tanzania\b", "Tanzania"),
]


@register_scraper("celtic-cup")
class CelticCupScraper(RoasterScraper):
    version = "1"
    request_delay_seconds = 5.0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products: dict[str, dict[str, Any]] = {}
        self._skus: dict[str, list[dict[str, Any]]] = {}

    def discover_product_urls(self) -> list[str]:
        product_ids = []
        for category_id in CATEGORY_IDS:
            response = self.client.fetch(f"{API_ROOT}/categories/{category_id}")
            category = json.loads(response.html)["data"]
            product_ids.extend(category.get("preferred_order_product_ids", []))

        urls = []
        for product_id in dict.fromkeys(product_ids):
            try:
                product_url = f"{API_ROOT}/store-locations/{LOCATION_ID}/products/{product_id}"
                product = json.loads(self.client.fetch(product_url).html)["data"]
                skus = json.loads(self.client.fetch(f"{product_url}/skus?per_page=100").html)[
                    "data"
                ]
            except HTTPStatusError as error:
                if error.response.status_code == 404:
                    continue
                raise
            self._products[product_id] = product
            self._skus[product_id] = skus
            urls.append(product["absolute_site_link"])
        return urls

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        product_id = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products.get(product_id)
        if product is None:
            raise SkipProduct("No current Square catalog record was found")
        description = clean_text(
            BeautifulSoup(product.get("short_description") or "", "html.parser").get_text(
                " ", strip=True
            )
        )
        title = product["name"]
        country = next(
            (
                country
                for pattern, country in COUNTRY_PATTERNS
                if re.search(pattern, title, re.IGNORECASE)
            ),
            None,
        )
        process = _process(title, description or "")
        altitude_min, altitude_max = _altitude(description or "")
        roast_options = [sku["name"] for sku in self._skus.get(product_id, [])]
        price = product.get("price", {}).get("low")
        if price is None:
            raise SkipProduct("No current retail price was found")

        return RawCoffeeProduct(
            name=title,
            product_url=product["absolute_site_link"],
            external_product_id=product_id,
            country=country,
            region=_region(description or "", title),
            producer=_producer(description or ""),
            farm_or_station=_farm(description or ""),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=_varieties(description or ""),
            process_text=process,
            package_options=[
                RawPackageOption(
                    name="1 lb",
                    external_variant_id=f"square:{product_id}:1lb",
                    mass_grams=454,
                    price=str(price),
                    currency="USD",
                    available=not product.get("badges", {}).get("out_of_stock", False),
                )
            ],
            primary_flavor_text=_flavors(description or ""),
            general_notes="\n".join(
                value
                for value in [
                    description,
                    f"Roast options: {', '.join(roast_options)}" if roast_options else None,
                ]
                if value
            ),
        )


def _process(title: str, description: str) -> str | None:
    if re.search(r"wet[-\s]+hulled", title, re.I):
        return "Wet-Hulled"
    if re.search(r"\bwashed\b", title, re.I):
        return "Washed"
    if re.search(r"\bnatural\b", title, re.I):
        match = re.search(r"natural lot.*?fermented for (\d+) hours", description, re.I)
        return f"Natural; fermented for {match.group(1)} hours" if match else "Natural"
    match = re.search(
        r"This is a (natural process lot).*?subsequently decaffeinated with the "
        r"(Swiss Water Process)",
        description,
        re.I,
    )
    if match:
        return f"{match.group(1)}; {match.group(2)} decaffeination"
    if re.search(r"natural process lot", description, re.I):
        return "Natural"
    return None


def _altitude(description: str) -> tuple[int | None, int | None]:
    match = re.search(r"(\d{3,4})(?:-(\d{3,4}))? meters above sea level", description, re.I)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2)) if match.group(2) else None


def _region(description: str, title: str) -> str | None:
    patterns = [
        r"Colombia’s ([\w ]+?) region",
        r"in ([\w ]+?) Province",
        r"in the ([\w ]+?) province",
        r"Kenya’s ([\w ]+?),",
        r"in (Jinotega)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, description, re.I)
        if match:
            return clean_text(re.sub(r"^the\s+", "", match.group(1), flags=re.I))
    if title.casefold().startswith("ethiopia sidamo"):
        return "Sidamo"
    return None


def _producer(description: str) -> str | None:
    match = re.search(r"operated by the ([^,]+?) in Colombia", description, re.I)
    if match:
        return clean_text(match.group(1))
    match = re.search(r"comes from powerhouse ([^.]+)\.", description, re.I)
    return clean_text(match.group(1)) if match else None


def _farm(description: str) -> str | None:
    match = re.search(
        r"\b(La Primavera|Hacienda la Amistad|Mukangu Factory|El Miraflor)\b", description
    )
    return match.group(1) if match else None


def _varieties(description: str) -> list[str]:
    match = re.search(r"(?:includes the|made up of) (.*?) varietals?\.", description, re.I)
    if match:
        return _split_list(match.group(1))
    match = re.search(r"100% ([\w-]+) variety", description, re.I)
    return [match.group(1)] if match else []


def _flavors(description: str) -> list[str]:
    patterns = [
        r"(?:features|flavor) notes of (.*?)(?: with | and great |\.$)",
        r"flavors of (.*?)(?: with |\.$)",
        r"yields (.*?) notes with",
    ]
    for pattern in patterns:
        match = re.search(pattern, description, re.I)
        if match:
            return _split_list(match.group(1))
    return []


def _split_list(value: str) -> list[str]:
    value = re.sub(r",?\s+and\s+", ",", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]
