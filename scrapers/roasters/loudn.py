from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

ELIGIBLE_HANDLES = {
    "brazil",
    "colombia",
    "decaf-colombia-medium-roast",
    "ethiopia",
    "guatemala",
    "indonesia",
    "mexico",
    "peru-medium-roast",
    "tanzanian",
}
COUNTRIES = {
    "brazil": "Brazil",
    "colombia": "Colombia",
    "decaf-colombia-medium-roast": "Colombia",
    "ethiopia": "Ethiopia",
    "guatemala": "Guatemala",
    "indonesia": "Indonesia",
    "mexico": "Mexico",
    "peru-medium-roast": "Peru",
    "tanzanian": "Tanzania",
}
REGIONS = {
    "brazil": "Mogiana",
    "colombia": "Aponte Village, Nariño",
    "decaf-colombia-medium-roast": "Aponte Village, Nariño",
    "ethiopia": "Yirgacheffe",
    "indonesia": "Sumatra",
    "mexico": "Oaxaca",
    "peru-medium-roast": "San Ignacio",
    "tanzanian": "Ngorongoro",
}
PROCESSES = {
    "decaf-colombia-medium-roast": "EA sugar cane decaffeination",
    "indonesia": "Wet Hulled",
    "mexico": "Fully Washed / Patio Drying",
    "peru-medium-roast": "Fully Washed / Patio Drying",
    "tanzanian": "Fully Washed / Sun Dried",
}
PRODUCERS = {
    "decaf-colombia-medium-roast": "Inga Indigenous community",
    "mexico": "La Aurora",
    "peru-medium-roast": "Ana Maria Farseque Chinguel",
    "tanzanian": "Suhdir family",
}
FARMS = {
    "peru-medium-roast": "La Esperanza & El Laurel",
    "tanzanian": "Nitin Estate",
}
ALTITUDES = {
    "colombia": 2100,
    "decaf-colombia-medium-roast": 2100,
    "indonesia": 1400,
    "mexico": 1250,
    "peru-medium-roast": 1500,
    "tanzanian": 1600,
}
ROASTS = {
    "brazil": "Dark",
    "colombia": "Medium",
    "decaf-colombia-medium-roast": "Medium",
    "ethiopia": "Medium",
    "guatemala": "Light",
    "indonesia": "Extra Dark",
    "mexico": "Medium-Dark",
    "tanzanian": "Light-Medium",
}
FLAVORS = {
    "brazil": ["milk chocolate", "almond", "caramel"],
    "colombia": ["honey", "fruit pulp", "floral"],
    "decaf-colombia-medium-roast": ["honey", "apple"],
    "ethiopia": ["citrus"],
    "guatemala": ["chocolate", "sweet graham cracker", "brown sugar"],
    "indonesia": ["Bakers Chocolate", "Maple Syrup"],
    "mexico": ["Brown Sugar", "Cherry", "Milk Chocolate"],
    "peru-medium-roast": ["Toffee", "Chocolate", "Black Cherry"],
    "tanzanian": ["Red Wine", "Dried Fig", "Stone Fruit", "Lingering Savory Finish"],
}


@register_scraper("loudn")
class LoudnScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        self.client.fetch(urljoin(self.roaster.website_url, "/single-origin/"))
        api_url = urljoin(self.roaster.website_url, "/wp-json/wc/store/v1/products?per_page=100")
        products = json.loads(self.client.fetch(api_url).html)
        self._products_by_handle = {
            product["slug"]: product for product in products if product["slug"] in ELIGIBLE_HANDLES
        }
        return [self._products_by_handle[handle]["permalink"] for handle in ELIGIBLE_HANDLES]

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        handle = next(
            (
                handle
                for handle, product in self._products_by_handle.items()
                if product["permalink"] == page.url
            ),
            None,
        )
        if handle is None:
            raise SkipProduct("Product is not an eligible current single-origin coffee")
        product = self._products_by_handle[handle]
        soup = BeautifulSoup(page.html, "html.parser")
        packages = self._packages(product, soup)
        if not packages:
            raise SkipProduct("No one-time retail options with explicit mass and price were found")
        description = clean_text(
            BeautifulSoup(product.get("description") or "", "html.parser").get_text(" ", strip=True)
        )
        review_issues = []
        if handle == "decaf-colombia-medium-roast":
            review_issues.append(
                {
                    "field": "base_process",
                    "message": "Decaffeination is stated but the base process is unknown",
                }
            )
        if handle == "peru-medium-roast":
            review_issues.append(
                {
                    "field": "roast_level",
                    "message": "Conflicting written roast levels require human review",
                    "values": ["Medium", "Light-Medium"],
                }
            )
        if handle == "indonesia":
            review_issues.append(
                {
                    "field": "roast_level",
                    "message": "Extra Dark is preserved but has no standard canonical roast level",
                    "value": "Extra Dark",
                }
            )
        return RawCoffeeProduct(
            name=clean_text(BeautifulSoup(product["name"], "html.parser").get_text(" ")),
            product_url=product["permalink"],
            external_product_id=str(product["id"]),
            country=COUNTRIES[handle],
            region=REGIONS.get(handle),
            producer=PRODUCERS.get(handle),
            farm_or_station=FARMS.get(handle),
            altitude_min_masl=ALTITUDES.get(handle),
            process_text=PROCESSES.get(handle),
            roast_level_text=ROASTS.get(handle),
            package_options=packages,
            primary_flavor_text=FLAVORS[handle],
            general_notes=description,
            review_issues=review_issues,
        )

    @staticmethod
    def _packages(product: dict[str, Any], soup: BeautifulSoup) -> list[RawPackageOption]:
        form = soup.select_one("form.cart")
        if form is None:
            return []
        groups: dict[str, list[Any]] = {}
        for field in soup.select('input.tmcp-field[type="radio"]'):
            groups.setdefault(field.get("name", ""), []).append(field)

        sizes: dict[int, Decimal] = {}
        for fields in groups.values():
            for field in fields:
                label = field.get("value", "").rsplit("_", 1)[0]
                mass = _mass_grams(label)
                if mass is not None:
                    sizes[mass] = _option_price(field)
        if not sizes:
            title_mass = re.search(r"\b1\s*LB\b", product["name"], re.I)
            if title_mass:
                sizes[454] = Decimal("0")
        grind_group = max(
            (
                fields
                for fields in groups.values()
                if _mass_grams(fields[0].get("value", "")) is None
            ),
            key=len,
            default=[],
        )
        grinds = ["Whole Bean"] + [
            field.get("value", "").rsplit("_", 1)[0].strip() for field in grind_group
        ]
        base_price = Decimal(product["prices"]["price"]) / 100
        packages = []
        for mass, surcharge in sizes.items():
            for grind in dict.fromkeys(grinds):
                size_name = "1 LB" if mass == 454 else "5 LB"
                packages.append(
                    RawPackageOption(
                        name=f"{size_name} / {grind}",
                        external_variant_id=f"{product['id']}:{mass}:{grind}",
                        mass_grams=mass,
                        price=str(base_price + surcharge),
                        currency=product["prices"]["currency_code"],
                        available=bool(product.get("is_in_stock")),
                        grind_option=grind,
                    )
                )
        return packages


def _option_price(field: Any) -> Decimal:
    rules = json.loads(field.get("data-rules") or "[]")
    if rules and rules[0]:
        return Decimal(str(rules[0]))
    return Decimal("0")


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)(?:\s*_\d+)?", value.strip(), re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
