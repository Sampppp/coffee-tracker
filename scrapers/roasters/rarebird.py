from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

ELIGIBLE_TITLE = re.compile(r"^(?:Colombia|India|Ethiopia|Decaf)\s+-", re.I)


@register_scraper("rarebird")
class RareBirdScraper(RoasterScraper):
    version = "1"

    def discover_product_urls(self) -> list[str]:
        response = self.client.fetch(urljoin(self.roaster.website_url, "/coffee"))
        soup = BeautifulSoup(response.html, "html.parser")
        urls = []
        for link in soup.select("a[href]"):
            title = link.parent.get("aria-label", "")
            if ELIGIBLE_TITLE.search(title) and not re.search(r"\bblend\b", title, re.I):
                urls.append(urljoin(response.url, link["href"]))
        return list(dict.fromkeys(urls))

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        product = _product_data(page.html)
        title = product["name"]
        if not ELIGIBLE_TITLE.search(title):
            raise SkipProduct("Product is not an eligible fixed single-origin coffee")
        soup = BeautifulSoup(page.html, "html.parser")
        main = soup.select_one("main") or soup
        text = clean_text(main.get_text(" ", strip=True)) or ""
        fields = {
            label: _labeled_value(text, label)
            for label in ("Farmer", "Location", "Origin", "Region", "Variety", "Process")
        }
        packages = self._packages(product)
        if not packages:
            raise SkipProduct("No priced retail variants with explicit mass were found")
        process = fields["Process"]
        if process:
            process = clean_text(re.split(rf"\s+{re.escape(title)}\s+", process, maxsplit=1)[0])
        review_issues = []
        if process and not re.search(
            r"\bwashed\b|\bnatural\b|\bhoney\b|wet[-\s]+hulled", process, re.I
        ):
            review_issues.append(
                {"field": "base_process", "message": f"No conclusive base process in {process!r}"}
            )
        return RawCoffeeProduct(
            name=title,
            product_url=page.url,
            external_product_id=product["id"],
            country=_country(title, fields["Origin"] or fields["Region"]),
            region=_region(title, fields["Location"] or fields["Region"]),
            variety_text=_split_list(fields["Variety"]),
            process_text=process,
            package_options=packages,
            general_notes=_general_notes(fields),
            review_issues=review_issues,
        )

    @staticmethod
    def _packages(product: dict[str, Any]) -> list[RawPackageOption]:
        selections = {
            selection["id"]: (option["title"], selection["value"])
            for option in product.get("options", [])
            for selection in option.get("selections", [])
        }
        packages = []
        for item in product.get("productItems", []):
            if not item.get("isVisible", True):
                continue
            values = [selections[value] for value in item.get("optionsSelections", [])]
            size = next((value for label, value in values if label == "Size"), None)
            grind = next((value for label, value in values if label == "Choose Grind"), None)
            mass = _mass_grams(size or "")
            price = item.get("price")
            if mass is None or price is None:
                continue
            compare = item.get("comparePrice")
            packages.append(
                RawPackageOption(
                    name=f"{size} / {grind}" if grind else size or "Package",
                    external_variant_id=item["id"],
                    mass_grams=mass,
                    price=str(price),
                    compare_at_price=str(compare) if compare and compare > price else None,
                    currency=product.get("currency", "USD"),
                    available=(item.get("inventory") or {}).get("status") == "in_stock",
                    grind_option=grind,
                )
            )
        return packages


def _product_data(html: str) -> dict[str, Any]:
    start = html.rfind('"product":{')
    if start < 0:
        raise SkipProduct("No Wix product data was found")
    try:
        product, _ = json.JSONDecoder().raw_decode(html[start + len('"product":') :])
    except json.JSONDecodeError as error:
        raise SkipProduct("Wix product data could not be parsed") from error
    return product


def _labeled_value(text: str, label: str) -> str | None:
    labels = ("Farmer", "Location", "Origin", "Region", "Variety", "Process")
    following = "|".join(item for item in labels if item != label)
    match = re.search(rf"\b{label}:\s*(.*?)\s*(?=\b(?:{following}):|$)", text, re.IGNORECASE)
    value = clean_text(match.group(1)) if match else None
    return value or None


def _country(title: str, origin: str | None) -> str | None:
    if title.startswith("Decaf"):
        return "Mexico" if origin and "Mexico" in origin else None
    match = re.match(r"(Colombia|India|Ethiopia)", title, re.I)
    return match.group(1).title() if match else None


def _region(title: str, value: str | None) -> str | None:
    if title.startswith("Colombia"):
        return value
    if title.startswith("India"):
        return value
    if title.startswith("Ethiopia"):
        return "Tima"
    return "Amatenango" if title.startswith("Decaf") else None


def _general_notes(fields: dict[str, str | None]) -> str | None:
    return "\n".join(f"{label}: {value}" for label, value in fields.items() if value) or None


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _mass_grams(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)", value.strip(), re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
