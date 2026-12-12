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

ELIGIBLE_HANDLES = {
    "yemen-haraz-creme-de-la-creme",
    "colombia-cafe-tio-conejo-anaerobic-washed-copy",
    "peru-graciela-natural",
    "mexico-mazateca-blend",
    "ethiopia-dumerso",
    "peru-clever-catuai",
    "brazil-capim-seco",
    "natty-cheffe",
    "las-flores-pink-bourbon-decaf",
    "colombia-el-fuego-a-dark-roast",
    "indonesia-kerinci",
    "colombia-la-caturrita",
    "colombia-la-falda",
    "peru-tabaconas",
    "peru-darkslide",
    "mexico-tbdecaf",
}
COUNTRIES = {
    "yemen-haraz-creme-de-la-creme": "Yemen",
    "colombia-cafe-tio-conejo-anaerobic-washed-copy": "Colombia",
    "peru-graciela-natural": "Peru",
    "mexico-mazateca-blend": "Mexico",
    "ethiopia-dumerso": "Ethiopia",
    "peru-clever-catuai": "Peru",
    "brazil-capim-seco": "Brazil",
    "natty-cheffe": "Ethiopia",
    "las-flores-pink-bourbon-decaf": "Colombia",
    "colombia-el-fuego-a-dark-roast": "Colombia",
    "indonesia-kerinci": "Indonesia",
    "colombia-la-caturrita": "Colombia",
    "colombia-la-falda": "Colombia",
    "peru-tabaconas": "Peru",
    "peru-darkslide": "Peru",
    "mexico-tbdecaf": "Mexico",
}
PRODUCERS = {
    "yemen-haraz-creme-de-la-creme": "Hasan Alsalol",
    "colombia-cafe-tio-conejo-anaerobic-washed-copy": "Café Tío Conejo and Wilton Benitez",
    "peru-graciela-natural": "Graciela Espinoza",
    "mexico-mazateca-blend": "9 farms in Sierra Mazateca",
    "ethiopia-dumerso": "Mahder Birhanu and Hirut",
    "peru-clever-catuai": "Clever Acosta",
    "brazil-capim-seco": "Fazenda Sertao",
    "natty-cheffe": "Haro Badami Community - Idido Cooperative",
    "las-flores-pink-bourbon-decaf": "Johan and Diego Vergara",
    "colombia-el-fuego-a-dark-roast": "Smallholder farms",
    "indonesia-kerinci": "Kerinci Co-Op",
    "peru-darkslide": "6 small-scale producers in San Ignacio and Cajamarca",
}
FLAVORS = {
    "yemen-haraz-creme-de-la-creme": ["Plum", "Grape", "Brown Sugar", "Berry"],
    "colombia-cafe-tio-conejo-anaerobic-washed-copy": [
        "Tropical Fruit",
        "Peach",
        "Tamarind",
        "Agave",
    ],
    "peru-graciela-natural": ["Cherry", "Toasted Almond", "Dark Chocolate", "Molasses"],
    "mexico-mazateca-blend": ["Nougat", "Milk Chocolate", "Ambrosia Apples", "Molasses"],
    "ethiopia-dumerso": ["Plum", "Blueberry", "Black Tea", "Lemonade"],
    "peru-clever-catuai": ["Graham Cracker", "Maple Syrup", "Chocolate"],
    "brazil-capim-seco": ["Milk Chocolate", "Juicy", "Toasted Almonds", "Buttery"],
    "natty-cheffe": ["Floral", "Blueberry", "Pecan", "Brown Sugar"],
    "las-flores-pink-bourbon-decaf": ["Passionfruit", "White Sugar", "Tropical"],
    "colombia-el-fuego-a-dark-roast": ["Dark Chocolate", "Molasses", "Toasty"],
    "indonesia-kerinci": ["Cacao Nibs", "Dark Chocolate", "Prune", "Molasses"],
    "colombia-la-falda": ["Chocolate", "Orange Marmalade", "Toasty"],
    "peru-tabaconas": ["Candied Almonds", "Vanilla", "Toffee", "Orange"],
    "peru-darkslide": ["toasted coconut", "caramel", "prune", "dark chocolate"],
    "mexico-tbdecaf": ["Chocolate", "Pecan", "Toasted Marshmallow"],
}


@register_scraper("vigilante")
class VigilanteScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        collection_url = urljoin(self.roaster.website_url, "/collections/coffee-beans")
        collection = self.client.fetch(collection_url)
        soup = BeautifulSoup(collection.html, "html.parser")
        handles = []
        for link in soup.select('a[href*="/collections/coffee-beans/products/"]'):
            handle = urlparse(link["href"]).path.rstrip("/").split("/")[-1]
            if handle in ELIGIBLE_HANDLES:
                handles.append(handle)
        catalog = self.client.fetch(urljoin(self.roaster.website_url, "/products.json?limit=250"))
        products = json.loads(catalog.html)["products"]
        self._products_by_handle = {product["handle"]: product for product in products}
        return [
            urljoin(collection.url, f"/products/{handle}")
            for handle in dict.fromkeys(handles)
            if handle in self._products_by_handle
        ]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = urlparse(page.url).path.rstrip("/").split("/")[-1]
        product = self._products_by_handle.get(handle)
        if product is None or handle not in ELIGIBLE_HANDLES:
            raise SkipProduct("Product is not an eligible current single-origin coffee")
        description = (
            clean_text(
                BeautifulSoup(product.get("body_html") or "", "html.parser").get_text(
                    " ", strip=True
                )
            )
            or ""
        )
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No priced retail variant with explicit mass was found")
        process = _field(description, "Production Method")
        if process:
            process = clean_text(process.split(" Certifications:", 1)[0])
        if handle == "colombia-el-fuego-a-dark-roast" and process:
            process = clean_text(process.removesuffix(" El Fuego Colombia"))
        if handle == "colombia-cafe-tio-conejo-anaerobic-washed-copy":
            process = f"{process}; washed and dried"
        review_issues = []
        if process and not re.search(
            r"\bwashed\b|\bnatural\b|\bhoney\b|wet[-\s]+hulled", process, re.I
        ):
            review_issues.append(
                {"field": "base_process", "message": f"No conclusive base process in {process!r}"}
            )
        altitude_min, altitude_max = _altitude(description)
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=COUNTRIES[handle],
            region=_field(description, "Region"),
            producer=PRODUCERS.get(handle),
            farm_or_station=_farm(handle, description),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=_varieties(description),
            process_text=process,
            roast_level_text=_roast(description),
            package_options=packages,
            primary_flavor_text=FLAVORS.get(handle, []),
            general_notes=description,
            review_issues=review_issues,
        )

    @staticmethod
    def _packages(variants: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variant in variants:
            title = variant.get("title") or "Package"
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


def _field(description: str, label: str) -> str | None:
    labels = [
        "Country",
        "Region",
        "Farm",
        "Altitude",
        "Varietal",
        "Varietals",
        "Production Method",
        "Roast Level",
        "Certifications",
        "Tasting Notes",
    ]
    related = {"Varietal", "Varietals"}
    following = "|".join(
        re.escape(item)
        for item in labels
        if item != label and (label not in related or item not in related)
    )
    match = re.search(
        rf"\b{re.escape(label)}\s+(.*?)\s*(?=\b(?:{following})\s+|$)", description
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _roast(description: str) -> str | None:
    value = _field(description, "Roast Level")
    if not value:
        return None
    match = re.match(r"Light-Medium|Medium-Dark|Light|Medium|Dark", value, re.I)
    return match.group(0).title() if match else clean_text(value)


def _varieties(description: str) -> list[str]:
    value = _field(description, "Varietals") or _field(description, "Varietal")
    if not value:
        return []
    value = re.sub(r",?\s+(?:and|&)\s+", ",", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _altitude(description: str) -> tuple[int | None, int | None]:
    value = _field(description, "Altitude")
    if not value:
        return None, None
    match = re.search(r"(\d{3,4})(?:\s*[–-]\s*(\d{3,4}))?", value)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2)) if match.group(2) else None


def _farm(handle: str, description: str) -> str | None:
    if handle == "las-flores-pink-bourbon-decaf":
        return "Finca Las Flores"
    if handle == "ethiopia-dumerso":
        return "Dumerso washing station"
    return _field(description, "Farm")


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)\b", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
