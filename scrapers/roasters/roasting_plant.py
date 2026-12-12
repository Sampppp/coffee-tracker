from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct, product_json_ld
from scrapers.registry import register_scraper

LABELS = [
    "Tasting notes",
    "Estate",
    "Farm",
    "Cooperative",
    "Producer",
    "Producers",
    "Variety",
    "Varieties",
    "Altitude",
    "Elevation",
    "Category",
]
BASE_PROCESS_PATTERN = re.compile(r"fully[-\s]+washed|washed|natural|honey|wet[-\s]+hull", re.I)
COUNTRY_PATTERNS = [
    (r"\bGuatemala\b", "Guatemala"),
    (r"\bColombia", "Colombia"),
    (r"\bEthiopia\b", "Ethiopia"),
    (r"\bJamaica\b", "Jamaica"),
    (r"\bPeru\b", "Peru"),
    (r"\bIndia\b", "India"),
    (r"\bBrazil\b", "Brazil"),
    (r"\bSumatra\b", "Indonesia"),
    (r"\bHawaii\b|\bUSA\b|\bUnited States\b", "United States"),
]


@register_scraper("roasting-plant")
class RoastingPlantScraper(RoasterScraper):
    version = "2"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_id: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        collection = self.client.fetch(urljoin(self.roaster.website_url, "/collections/shop"))
        soup = BeautifulSoup(collection.html, "html.parser")
        handles = []
        for link in soup.select('a[href*="/products/"]'):
            handle = urlparse(link["href"]).path.rstrip("/").split("/")[-1]
            if handle:
                handles.append(handle)

        catalog = self.client.fetch(urljoin(self.roaster.website_url, "/products.json?limit=250"))
        products = json.loads(catalog.html)["products"]
        self._products_by_id = {str(product["id"]): product for product in products}
        eligible = {
            product["handle"]
            for product in products
            if product.get("product_type") == "Coffee"
            and "Single Origin" in product.get("tags", [])
            and not re.search(r"\bblend\b", f"{product['title']} {product['handle']}", re.I)
        }
        return [
            urljoin(collection.url, f"/products/{handle}")
            for handle in dict.fromkeys(handles)
            if handle in eligible
        ]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        data = product_json_ld(page) or {}
        product = self._products_by_id.get(str(data.get("productID", "")))
        if product is None:
            # This theme's JSON-LD omits productID, so match the canonical handle.
            handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
            product = next(
                (item for item in self._products_by_id.values() if item["handle"] == handle), None
            )
        if product is None:
            raise SkipProduct("Product was not present in the Shopify catalog response")
        if "Single Origin" not in product.get("tags", []) or re.search(
            r"\bblend\b", f"{product['title']} {product['handle']}", re.I
        ):
            raise SkipProduct("Product is not an eligible individually sold single-origin coffee")

        soup = BeautifulSoup(page.html, "html.parser")
        description_node = soup.select_one(".product-description")
        description = (
            clean_text(description_node.get_text(" ", strip=True)) if description_node else ""
        )
        fields = {label: _labeled_value(description or "", label) for label in LABELS}
        origin = _flavor_field(soup, "Origin")
        process_label = _flavor_field(soup, "Process")
        narrative = description or ""
        process, process_issues = _process(process_label, narrative)
        country = _country(f"{origin or ''} {product['title']}")
        variety = fields["Variety"] or fields["Varieties"]
        flavors = fields["Tasting notes"] or _we_taste(soup)
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No priced retail variants were found")

        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{product['handle']}"),
            external_product_id=str(product["id"]),
            country=country,
            region=_region(origin, country),
            producer=fields["Producer"] or fields["Producers"],
            farm_or_station=fields["Estate"] or fields["Farm"] or fields["Cooperative"],
            altitude_min_masl=_altitude(fields["Altitude"] or fields["Elevation"]),
            variety_text=_split_list(variety),
            process_text=process,
            package_options=packages,
            primary_flavor_text=_split_list(flavors),
            general_notes=narrative or None,
            review_issues=process_issues,
        )

    def _packages(self, variants: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variant in variants:
            size = variant.get("option1") or variant.get("title") or ""
            mass = _mass_grams(size)
            price = variant.get("price")
            if price is None:
                continue
            packages.append(
                RawPackageOption(
                    name=variant.get("title") or size,
                    external_variant_id=str(variant["id"]),
                    mass_grams=mass,
                    price=price,
                    compare_at_price=variant.get("compare_at_price"),
                    available=bool(variant.get("available")),
                    grind_option=variant.get("option2"),
                )
            )
        return packages


def _flavor_field(soup: BeautifulSoup, label: str) -> str | None:
    for node in soup.select(".flavors .flavor"):
        text = clean_text(node.get_text(" ", strip=True))
        if text and text.casefold().startswith(f"{label.casefold()}:"):
            return clean_text(text.split(":", 1)[1])
    return None


def _labeled_value(text: str, label: str) -> str | None:
    following = "|".join(re.escape(item) for item in LABELS if item != label)
    match = re.search(
        rf"{re.escape(label)}\s*:\s*(.*?)(?=(?:{following})\s*:|$)", text, re.IGNORECASE
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _process(label: str | None, narrative: str) -> tuple[str | None, list[dict[str, Any]]]:
    label_bases = set(BASE_PROCESS_PATTERN.findall(label or ""))
    narrative_bases = set(BASE_PROCESS_PATTERN.findall(narrative or ""))
    normalized_label_bases = {_base_name(value) for value in label_bases}
    normalized_narrative_bases = {_base_name(value) for value in narrative_bases}
    if (
        normalized_label_bases
        and normalized_narrative_bases
        and normalized_label_bases != normalized_narrative_bases
    ):
        return None, [
            {
                "field": "base_process",
                "message": "Conflicting written base processes require human review",
                "process_field": label,
                "narrative": narrative,
            }
        ]
    if label and not normalized_label_bases and normalized_narrative_bases:
        return f"{label}; {narrative}", []
    if label and not normalized_label_bases and not normalized_narrative_bases:
        return label, [
            {"field": "base_process", "message": f"No conclusive base process in {label!r}"}
        ]
    return label, []


def _base_name(value: str) -> str:
    value = value.casefold().replace("-", "").replace(" ", "")
    if value.endswith("washed"):
        return "washed"
    if value.startswith("wet"):
        return "wet-hulled"
    return value


def _country(value: str) -> str | None:
    return next(
        (country for pattern, country in COUNTRY_PATTERNS if re.search(pattern, value, re.I)), None
    )


def _region(origin: str | None, country: str | None) -> str | None:
    if not origin:
        return None
    value = re.sub(r"^[^,]+", "", origin, count=1).strip(" ,;") if "," in origin else None
    return clean_text(value) or (None if country else clean_text(origin))


def _we_taste(soup: BeautifulSoup) -> str | None:
    text = clean_text(soup.get_text(" ", strip=True)) or ""
    match = re.search(r"We taste\s+(.*?)\s+in this coffee\.", text, re.IGNORECASE)
    return clean_text(match.group(1)) if match else None


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    value = re.sub(r",?\s+and\s+", ",", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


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
