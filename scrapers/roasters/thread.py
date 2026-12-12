from __future__ import annotations

import html
import json
import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

COUNTRIES = ["Colombia", "Ethiopia", "Honduras", "Nicaragua", "Peru", "Rwanda"]
GRIND_NAMES = {
    "whole-bean": "Whole Bean",
    "coarse-french-press": "Coarse [French Press]",
    "extra-coarse-cold-brew": "Extra Coarse [Cold Brew]",
    "extra-fine-turkish": "Extra Fine [Turkish]",
    "fine-espresso": "Fine [Espresso]",
    "medium-drip": "Medium [Drip]",
    "medium-pour-over": "Medium [Pour Over]",
    "medium-fine-aeropress": "Medium-Fine [Aeropress]",
}
PRODUCERS = {
    "guji-washed-ethiopian-light-medium-roast-organic": "Banko Michicha Cooperative",
    "hingakawa-volcanic-soil-coffee-rwanda": "Abakundakawa Rushashi/Hingakawa",
    "telamo-ethiopia": "Telamo Cooperative",
    "pangoa-peru": "Cooperativa Agraria Cafetalera Pangoa (CAC Pangoa)",
    "decaf-honduras-marcala-comsa": "Cafe Organico Marcala S.A. (COMSA)",
    "anei-medium-roast-columbian-coffee-organic-women-owned": "ANEI",
    "las-diosas-nicaragua-medium-roast": "La Central Cooperativa Las Diosas",
    "comsa-honduras-1": "Café Orgánico Marcala (COMSA)",
    "fero-ethiopia-1": "FERO Cooperative",
    "kodukak-rwanda": "Kodukak",
}
REGIONS = {
    "guji-washed-ethiopian-light-medium-roast-organic": "Guji",
    "telamo-ethiopia": "Sidama",
    "decaf-honduras-marcala-comsa": "Marcala",
    "anei-medium-roast-columbian-coffee-organic-women-owned": (
        "Sierra Nevada de Santa Marta and Serranía del Perijá"
    ),
    "las-diosas-nicaragua-medium-roast": "Estelí",
    "comsa-honduras-1": "Marcala",
    "fero-ethiopia-1": "Sidama",
    "kodukak-rwanda": "Lake Kivu highlands",
}


@register_scraper("thread")
class ThreadScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_url: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        api_url = urljoin(self.roaster.website_url, "/wp-json/wc/store/v1/products?per_page=100")
        products = json.loads(self.client.fetch(api_url).html)
        urls = []
        for product in products:
            categories = {category["slug"] for category in product.get("categories", [])}
            if "coffee" not in categories or re.search(
                r"\bblend\b", f"{product['name']} {product['slug']}", re.I
            ):
                continue
            self._products_by_url[product["permalink"]] = product
            urls.append(product["permalink"])
        return urls

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        product = self._products_by_url.get(page.url)
        if product is None:
            raise SkipProduct("Product was not present in the current WooCommerce coffee category")
        soup = BeautifulSoup(page.html, "html.parser")
        form = soup.select_one("form.variations_form[data-product_variations]")
        if form is None:
            raise SkipProduct("No WooCommerce retail variation data was found")
        variations = json.loads(html.unescape(form["data-product_variations"]))
        packages = self._packages(variations)
        if not packages:
            raise SkipProduct("No priced retail bag with explicit mass was found")

        description = clean_text(
            BeautifulSoup(product.get("description") or "", "html.parser").get_text(" ", strip=True)
        )
        slug = product["slug"]
        process, process_issues = _process(product, description or "")
        altitude_min, altitude_max = _altitude(description or "")
        return RawCoffeeProduct(
            name=clean_text(BeautifulSoup(product["name"], "html.parser").get_text(" ")),
            product_url=product["permalink"],
            external_product_id=str(product["id"]),
            country=_country(product["name"]),
            region=REGIONS.get(slug),
            producer=PRODUCERS.get(slug),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=["Bourbon"] if slug == "kodukak-rwanda" else [],
            process_text=process,
            roast_level_text=_roast_level(product),
            package_options=packages,
            primary_flavor_text=_flavors(product.get("description") or ""),
            general_notes=description,
            review_issues=process_issues,
        )

    @staticmethod
    def _packages(variations: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variation in variations:
            attributes = variation.get("attributes") or {}
            size_slug = attributes.get("attribute_pa_size", "")
            size_name = size_slug.replace("-", " ").replace("lbs", "lbs")
            mass = _mass_grams(size_slug)
            grind_slug = attributes.get("attribute_pa_grind", "")
            grind = GRIND_NAMES.get(grind_slug, grind_slug.replace("-", " ").title())
            price = variation.get("display_price")
            if mass is None or price is None:
                continue
            regular_price = variation.get("display_regular_price")
            packages.append(
                RawPackageOption(
                    name=f"{size_name} / {grind}",
                    external_variant_id=str(variation["variation_id"]),
                    mass_grams=mass,
                    price=str(price),
                    compare_at_price=(
                        str(regular_price)
                        if regular_price is not None and regular_price > price
                        else None
                    ),
                    currency="USD",
                    available=bool(variation.get("is_in_stock")),
                    grind_option=grind,
                )
            )
        return packages


def _country(title: str) -> str | None:
    return next(
        (country for country in COUNTRIES if re.search(rf"\b{country}\b", title, re.I)), None
    )


def _process(product: dict[str, Any], description: str) -> tuple[str | None, list[dict[str, Any]]]:
    if "Mountain Water Process" in description:
        return "Mountain Water Process", [
            {
                "field": "base_process",
                "message": "Decaffeination process is stated but the base process is unknown",
            }
        ]
    if re.search(r"\bwashed processed\b", description, re.I):
        return "Washed", []
    if re.search(r"\bEthiopian natural\b", description, re.I):
        return "Natural", []
    tags = {tag["name"].casefold() for tag in product.get("tags", [])}
    if "washed" in tags or "washed coffee" in tags:
        return "Washed", []
    return None, []


def _altitude(description: str) -> tuple[int | None, int | None]:
    match = re.search(r"(\d{3,4})-(\d{3,4}) meters above sea level", description, re.I)
    return (int(match.group(1)), int(match.group(2))) if match else (None, None)


def _roast_level(product: dict[str, Any]) -> str | None:
    tags = {tag["name"].casefold() for tag in product.get("tags", [])}
    if "light roast" in tags:
        return "Light"
    if "medium roast" in tags:
        return "Medium"
    return None


def _flavors(description_html: str) -> list[str]:
    soup = BeautifulSoup(description_html, "html.parser")
    headline = soup.find("strong")
    if headline is None:
        return []
    value = clean_text(headline.get_text(" ", strip=True)) or ""
    return [cleaned for part in re.split(r"\s*[•–-]\s*", value) if (cleaned := clean_text(part))]


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)(oz|lbs?)-bag", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
