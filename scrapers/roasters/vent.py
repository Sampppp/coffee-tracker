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
    "https://cdn5.editmysite.com/app/store/api/v28/editor/users/130648418/sites/486770668478157449"
)
LOCATION_ID = "3SV496M08TD0J"
CANDIDATE_PATTERN = re.compile(
    r"West Java|Decaf Ethiopia|Decaf Colombia|Ethiopia \||Nicaragua \||Colombia \||"
    r"Mexico \||Sumatra \||Barrel Aged Coffee|Whiskey Aged Coffee",
    re.I,
)
COUNTRY_PATTERNS = [
    (r"\bWest Java\b|\bSumatra\b", "Indonesia"),
    (r"\bEthiopia\b", "Ethiopia"),
    (r"\bColombia\b", "Colombia"),
    (r"\bNicaragua\b", "Nicaragua"),
    (r"\bMexico\b", "Mexico"),
    (r"\bEl Salvador\b", "El Salvador"),
    (r"\bVenezuela\b", "Venezuela"),
]
LABELS = ["In The Cup", "About the Producer", "Process", "Varietals", "Altitude", "Harvest"]


@register_scraper("vent")
class VentScraper(RoasterScraper):
    version = "1"
    request_delay_seconds = 5.0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products: dict[str, dict[str, Any]] = {}
        self._skus: dict[str, list[dict[str, Any]]] = {}

    def discover_product_urls(self) -> list[str]:
        catalog_url = (
            f"{API_ROOT}/products?per_page=120&sort_by=popularity_score"
            "&sort_order=desc&excluded_fulfillment=dine_in"
        )
        products = json.loads(self.client.fetch(catalog_url).html)["data"]
        urls = []
        for summary in products:
            if not CANDIDATE_PATTERN.search(summary["name"]):
                continue
            text = f"{summary['name']} {_description(summary)}"
            if re.search(r"\bblend\b", text, re.I):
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
        description = _description(product) or ""
        fields = {label: _labeled_value(description, label) for label in LABELS}
        country, country_issues = _country(title, description)
        process = _process(description)
        review_issues = list(country_issues)
        if process and not re.search(
            r"\bwashed\b|\bnatural\b|\bhoney\b|wet[-\s]+hulled", process, re.I
        ):
            review_issues.append(
                {"field": "base_process", "message": f"No conclusive base process in {process!r}"}
            )
        packages = self._packages(product_id, description)
        if not packages:
            raise SkipProduct("No individually priced retail bag with explicit mass was found")

        return RawCoffeeProduct(
            name=title,
            product_url=product["absolute_site_link"],
            external_product_id=product_id,
            country=country,
            region=_region(title, description, country),
            producer=_producer(title, fields["About the Producer"]),
            farm_or_station=_farm(title, description),
            altitude_min_masl=_altitude(fields["Altitude"])[0],
            altitude_max_masl=_altitude(fields["Altitude"])[1],
            variety_text=_varieties(fields["Varietals"]),
            process_text=process,
            package_options=packages,
            primary_flavor_text=_flavors(description, fields["In The Cup"]),
            general_notes="\n".join(
                part
                for part in [
                    description,
                    f"Harvest: {fields['Harvest']}" if fields["Harvest"] else None,
                ]
                if part
            ),
            review_issues=review_issues,
        )

    def _packages(self, product_id: str, description: str) -> list[RawPackageOption]:
        packages = []
        skus = self._skus.get(product_id, [])
        for sku in skus:
            name = sku.get("name") or "Bag"
            if re.search(r"\bcombo\b", name, re.I):
                continue
            mass = _mass_grams(name)
            if mass is None and len(skus) == 1:
                mass = _mass_grams(description)
            price = (sku.get("price") or {}).get("current_subunits")
            if mass is None or price is None:
                continue
            packages.append(
                RawPackageOption(
                    name=name,
                    external_variant_id=sku.get("id"),
                    mass_grams=mass,
                    price=str(price / 100),
                    currency="USD",
                    available=not sku.get("sold_out", False),
                )
            )
        return packages


def _description(product: dict[str, Any]) -> str | None:
    return clean_text(
        BeautifulSoup(product.get("short_description") or "", "html.parser").get_text(
            " ", strip=True
        )
    )


def _country(title: str, description: str) -> tuple[str | None, list[dict[str, Any]]]:
    def countries(text: str) -> list[str]:
        matches = [
            (match.start(), country)
            for pattern, country in COUNTRY_PATTERNS
            if (match := re.search(pattern, text, re.I))
        ]
        return [country for _, country in sorted(matches)]

    title_countries = countries(title)
    description_countries = countries(description)
    title_country = title_countries[0] if title_countries else None
    description_country = description_countries[0] if description_countries else None
    if title_country and description_country and title_country != description_country:
        return None, [
            {
                "field": "origin_country",
                "message": "Conflicting written countries require human review",
                "values": [title_country, description_country],
            }
        ]
    return title_country or description_country, []


def _region(title: str, description: str, country: str | None) -> str | None:
    if country is None:
        return None
    match = re.search(r"single origin from El Salvador, ([^.]+)", description, re.I)
    if match:
        return clean_text(match.group(1))
    if "|" not in title:
        return "Bandung Highlands" if "Bandung Highlands" in title else None
    value = title.split("|", 1)[1].strip()
    if value.startswith("Frinsa Collective, "):
        return value.split(", ", 1)[1]
    if value.startswith("Mirado, "):
        return value.split(", ", 1)[1]
    if value.startswith("Mierisch Family"):
        return None
    if value.startswith("Finca La Laja, "):
        return value.split(", ", 1)[1]
    return clean_text(value)


def _producer(title: str, labeled: str | None) -> str | None:
    if labeled:
        return clean_text(labeled.split(", ", 1)[0])
    if "Frinsa Collective" in title:
        return "Frinsa Collective"
    if "Mierisch Family" in title:
        return "Mierisch Family"
    return None


def _farm(title: str, description: str) -> str | None:
    match = re.search(
        r"\b(Finca La Huella|Finca La Laja|Finca La Curva|Mirado)\b",
        f"{title} {description}",
        re.I,
    )
    return clean_text(match.group(1)) if match else None


def _process(description: str) -> str | None:
    if "decaffeinated" in description:
        match = re.search(
            r"(Natural) process, then decaffeinated with the ([^.]+)", description, re.I
        )
        if match:
            return f"{match.group(1)}; {match.group(2)} decaffeination"
    process = _labeled_value(description, "Process")
    if process:
        return process
    match = re.search(r"\((Washed|Natural) Process\)", description, re.I)
    if match:
        return match.group(1)
    match = re.search(r"\b(Washed|Natural) process\b", description, re.I)
    return match.group(1) if match else None


def _altitude(value: str | None) -> tuple[int | None, int | None]:
    if not value:
        return None, None
    match = re.search(r"([\d,]{3,5})(?:\s*-\s*([\d,]{3,5}))?", value)
    if not match:
        return None, None
    return (
        int(match.group(1).replace(",", "")),
        int(match.group(2).replace(",", "")) if match.group(2) else None,
    )


def _varieties(value: str | None) -> list[str]:
    if not value:
        return []
    value = re.sub(r"\s+Varietals$", "", value, flags=re.I)
    return _split_list(value)


def _flavors(description: str, cup: str | None) -> list[str]:
    match = re.search(r"(?:with )?notes? of ([^.]+)", description, re.I)
    if match:
        return _split_list(match.group(1))
    if not cup:
        return []
    sentences = [part.strip() for part in cup.split(".")]
    flavors = [
        part for part in sentences if part and not re.search(r"\bbody\b|\bacidity\b", part, re.I)
    ]
    return _split_list(" ".join(flavors))


def _labeled_value(text: str, label: str) -> str | None:
    following = "|".join(re.escape(item) for item in LABELS if item != label)
    match = re.search(
        rf"{re.escape(label)}\s*:\s*(.*?)\s*(?=(?:{following})\s*:|$)",
        text,
        re.IGNORECASE,
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _split_list(value: str) -> list[str]:
    value = re.sub(r",?\s+(?:and|&)\s+", ",", value, flags=re.I)
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)\s+bag\b", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
