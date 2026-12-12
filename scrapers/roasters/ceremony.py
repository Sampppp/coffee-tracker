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

BASE_PROCESS_PATTERN = re.compile(
    r"\b(?:washed|natural|honey|pulped\s+natural|wet[-\s]+hulled)\b", re.IGNORECASE
)
COUNTRIES = ["Colombia", "Ethiopia", "Mexico", "Uganda"]


@register_scraper("ceremony")
class CeremonyScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        collection_url = urljoin(self.roaster.website_url, "/collections/single-origin")
        collection = self.client.fetch(collection_url)
        soup = BeautifulSoup(collection.html, "html.parser")
        handles = []
        for link in soup.select('a[href*="/products/"]'):
            handle = urlparse(link["href"]).path.rstrip("/").split("/")[-1]
            if handle:
                handles.append(handle)

        catalog = self.client.fetch(urljoin(self.roaster.website_url, "/products.json?limit=250"))
        products = json.loads(catalog.html)["products"]
        self._products_by_handle = {product["handle"]: product for product in products}
        return [
            urljoin(collection.url, f"/products/{handle}")
            for handle in dict.fromkeys(handles)
            if self._eligible(self._products_by_handle.get(handle))
        ]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if not self._eligible(product):
            raise SkipProduct("Product is not a fixed, individually sold single-origin coffee")
        assert product is not None
        soup = BeautifulSoup(page.html, "html.parser")
        fields = _metadata_fields(soup)
        process = fields.get("process")
        review_issues = []
        if process and not BASE_PROCESS_PATTERN.search(process):
            review_issues.append(
                {
                    "field": "base_process",
                    "message": f"No conclusive base process in {process!r}",
                }
            )
        narrative_node = soup.select_one("div.prose.text-sm")
        narrative = clean_text(narrative_node.get_text(" ", strip=True)) if narrative_node else None
        altitude_min, altitude_max = _altitude(fields.get("elevation"), narrative)
        title = product["title"]
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No individually priced retail package with explicit mass was found")
        harvest = fields.get("harvest")

        return RawCoffeeProduct(
            name=title,
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=_country(title),
            region=_region(soup),
            producer=_producer(title, narrative or ""),
            farm_or_station=_farm(narrative or ""),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=_varieties(fields.get("cultivar")),
            process_text=process,
            roast_level_text=fields.get("roast"),
            package_options=packages,
            primary_flavor_text=_split_list(
                clean_text(
                    BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(" ")
                )
            ),
            general_notes="\n".join(
                part for part in [f"Harvest: {harvest}" if harvest else None, narrative] if part
            ),
            review_issues=review_issues,
        )

    @staticmethod
    def _eligible(product: dict[str, Any] | None) -> bool:
        if product is None or product.get("product_type") != "Single Origin":
            return False
        tags = product.get("tags") or []
        return "Subscription" not in tags and product["handle"] != "roasters-choice-single-origin"

    @staticmethod
    def _packages(variants: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variant in variants:
            name = variant.get("title") or variant.get("option1") or ""
            if re.search(r"\bcase\b", name, re.I):
                continue
            mass = _mass_grams(name)
            if mass is None or variant.get("price") is None:
                continue
            packages.append(
                RawPackageOption(
                    name=name,
                    external_variant_id=str(variant["id"]),
                    mass_grams=mass,
                    price=variant["price"],
                    compare_at_price=variant.get("compare_at_price"),
                    currency="USD",
                    available=bool(variant.get("available")),
                )
            )
        return packages


def _metadata_fields(soup: BeautifulSoup) -> dict[str, str]:
    fields = {}
    for item in soup.select("li"):
        label = item.select_one("span.font-extrabold")
        if label is None or label.get_text(strip=True).casefold() not in {
            "acidity",
            "elevation",
            "harvest",
            "roast",
            "process",
            "cultivar",
        }:
            continue
        values = item.find_all("span", recursive=False)
        if len(values) >= 2:
            value = clean_text(values[1].get_text(" ", strip=True))
            if value:
                fields[label.get_text(strip=True).casefold()] = value
    return fields


def _region(soup: BeautifulSoup) -> str | None:
    heading = soup.find("h1")
    if heading is None:
        return None
    region = heading.find_previous_sibling("p")
    return clean_text(region.get_text(" ", strip=True)) if region else None


def _country(title: str) -> str | None:
    return next(
        (country for country in COUNTRIES if re.search(rf"\b{country}\b", title, re.I)), None
    )


def _producer(title: str, narrative: str) -> str | None:
    if title.startswith("Mexico Las Tejedoras"):
        return "Las Tejedoras"
    match = re.search(r"\b(José Elcias Martínez Guzman)\b", narrative)
    return match.group(1) if match else None


def _farm(narrative: str) -> str | None:
    match = re.search(
        r"\b(Finca El Casino|Sironko washing station|Keramo Adara Washing Station|Osolo Station)\b",
        narrative,
        re.I,
    )
    return clean_text(match.group(1)) if match else None


def _altitude(label: str | None, narrative: str) -> tuple[int | None, int | None]:
    match = re.search(
        r"(?:elevations? between|farms[^.]*?sit at elevations between)"
        r"\s*(\d{3,4})\s*and\s*(\d{3,4})\s*MASL",
        narrative,
        re.I,
    )
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.search(r"(\d{3,4})\s*MASL", label or "", re.I)
    return (int(match.group(1)), None) if match else (None, None)


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    value = value.replace("+", ",")
    value = re.sub(r",?\s+and\s+", ",", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _varieties(value: str | None) -> list[str]:
    varieties = _split_list(value)
    if varieties and varieties[0].upper().startswith("JARC "):
        return [f"JARC {item}" if item.isdigit() else item for item in varieties]
    return varieties


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|lbs?|kg|g)", value.strip(), re.I)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).casefold()
    multiplier = {"oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237, "kg": 1000, "g": 1}
    return round(amount * multiplier[unit])
