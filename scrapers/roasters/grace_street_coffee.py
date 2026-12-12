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

EXCLUDED_URL_PATTERN = re.compile(
    r"(?:gift|blend|subscription|roasters-choice|mystery|random|sampler|bundle|collection|tea)",
    re.IGNORECASE,
)
BASE_PROCESS_PATTERN = re.compile(
    r"\b(?:washed|natural|honey|pulped\s+natural|wet[-\s]+hulled)\b", re.IGNORECASE
)
LABELS = [
    "Tasting Notes",
    "Flavor Notes",
    "We taste",
    "Country",
    "Region",
    "Location",
    "Elevation",
    "Variety",
    "Varieties",
    "Process",
    "Roast",
    "Producer",
    "Processing Center",
    "Farm",
    "Farm Name",
    "Harvest",
]
COUNTRY_NAMES = ["Colombia", "El Salvador", "Ethiopia", "Vietnam"]


@register_scraper("grace-street-coffee")
class GraceStreetCoffeeScraper(RoasterScraper):
    version = "2"

    def discover_product_urls(self) -> list[str]:
        response = self.client.fetch(urljoin(self.roaster.website_url, "/shop/coffee"))
        soup = BeautifulSoup(response.html, "html.parser")
        urls = []
        for link in soup.select('a[href*="/shop/p/"]'):
            href = link["href"].split("?", 1)[0]
            if EXCLUDED_URL_PATTERN.search(href):
                continue
            urls.append(urljoin(response.url, href))
        return list(dict.fromkeys(urls))

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        soup = BeautifulSoup(page.html, "html.parser")
        detail = soup.select_one(".product-detail[data-context]")
        if detail is None:
            raise SkipProduct("No Squarespace product data was found")
        context = json.loads(detail["data-context"])
        product = context["product"]
        if EXCLUDED_URL_PATTERN.search(product.get("fullUrl", "")):
            raise SkipProduct("Blends, gifts, subscriptions, and non-coffee products are excluded")
        description_html = product.get("description") or ""
        description_soup = BeautifulSoup(description_html, "html.parser")
        for paragraph in description_soup.find_all("p"):
            paragraph.append(" | ")
        description = clean_text(description_soup.get_text(" ", strip=True)) or ""
        if re.search(r"(?:collab lot|composed by many|collection of|gift box)", description, re.I):
            raise SkipProduct("Composite lots, collections, and gift boxes are excluded")

        fields = {label: _labeled_value(description, label) for label in LABELS}
        variety = fields["Variety"] or fields["Varieties"]
        process = fields["Process"]
        flavors = fields["Tasting Notes"] or fields["Flavor Notes"] or fields["We taste"]
        review_issues = []
        if process and not BASE_PROCESS_PATTERN.search(process):
            review_issues.append(
                {
                    "field": "base_process",
                    "message": f"No conclusive base process in {process!r}",
                }
            )
        country = _country(description, fields["Region"] or fields["Location"], product["title"])
        packages = self._packages(product.get("variants", []))
        if not packages:
            raise SkipProduct("No individually priced package with a known mass was found")

        region_text = fields["Region"] or fields["Location"]
        altitude_min, altitude_max = _altitude(fields["Elevation"])
        harvest = fields["Harvest"]
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, product["fullUrl"]),
            external_product_id=product.get("id"),
            country=country,
            region=_region(region_text, country),
            producer=fields["Producer"],
            farm_or_station=_farm(fields, description_soup),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=_split_list(variety),
            process_text=process,
            roast_level_text=fields["Roast"],
            package_options=packages,
            primary_flavor_text=_split_list(flavors),
            general_notes=f"Harvest: {harvest}" if harvest else None,
            review_issues=review_issues,
        )

    def _packages(self, variants: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variant in variants:
            attributes = variant.get("attributes") or {}
            name = " / ".join(str(value) for value in attributes.values()) or variant.get("sku")
            mass = _mass_grams(name or "")
            price = (variant.get("price") or {}).get("value")
            if price is None:
                continue
            packages.append(
                RawPackageOption(
                    name=name,
                    external_variant_id=variant.get("id"),
                    mass_grams=mass,
                    price=price,
                    currency=(variant.get("price") or {}).get("currency", "USD"),
                    available=not variant.get("soldOut", False),
                )
            )
        return packages


def _labeled_value(text: str, label: str) -> str | None:
    following = "|".join(re.escape(item) for item in LABELS if item != label)
    pattern = rf"{re.escape(label)}\s*:\s*(.*?)(?=\s+(?:{following})\s*:|\s+\||$)"
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    value = match.group(1).strip(" .")
    if label == "Process":
        value = re.split(r"\s+About\s+[^:]{1,50}:", value, maxsplit=1, flags=re.I)[0]
    return clean_text(value)


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [
        cleaned for part in re.split(r"·|,|&", value) if (cleaned := clean_text(part.strip(" .")))
    ]


def _country(description: str, region: str | None, title: str) -> str | None:
    for country in COUNTRY_NAMES:
        if re.search(rf"\b{re.escape(country)}\b", description, re.IGNORECASE):
            return country
    if re.search(r"\bSumatra\b", f"{region or ''} {description}", re.IGNORECASE):
        return "Indonesia"
    # A title such as "ethiopia decaf" is explicit written origin evidence.
    return next(
        (
            country
            for country in COUNTRY_NAMES
            if re.search(rf"\b{re.escape(country)}\b", title, re.IGNORECASE)
        ),
        None,
    )


def _region(value: str | None, country: str | None) -> str | None:
    if not value:
        return None
    if not country:
        return clean_text(value)
    region = re.sub(rf"\b{re.escape(country)}\b", "", value, flags=re.IGNORECASE)
    return clean_text(region.strip(" ,;–-"))


def _altitude(value: str | None) -> tuple[int | None, int | None]:
    if not value:
        return None, None
    match = re.search(
        r"([\d,]{3,5})(?:\s*(?:-|–|—|to)\s*([\d,]{3,5}))?\s*(?:MASL|meters?\b|m\b)",
        value,
        re.IGNORECASE,
    )
    if not match:
        return None, None
    minimum = int(match.group(1).replace(",", ""))
    maximum = int(match.group(2).replace(",", "")) if match.group(2) else None
    return minimum, maximum


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?|kg|g)\b", value, re.IGNORECASE)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).casefold()
    multiplier = {"oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237, "kg": 1000, "g": 1}
    return round(amount * multiplier[unit])


def _farm(fields: dict[str, str | None], description_soup: BeautifulSoup) -> str | None:
    if fields["Processing Center"] or fields["Farm"] or fields["Farm Name"]:
        return fields["Processing Center"] or fields["Farm"] or fields["Farm Name"]
    first_paragraph = description_soup.find("p")
    headline = first_paragraph.get_text(" ", strip=True) if first_paragraph else ""
    match = re.search(
        r"\b((?:Finca\s+[\w’'-]+(?:\s+[\w’'-]+){0,3})|(?:[\w’'-]+\s+[\w’'-]+\s+Mill))\b",
        headline,
    )
    return match.group(1) if match else None
