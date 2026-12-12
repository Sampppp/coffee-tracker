from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct, product_json_ld
from scrapers.registry import register_scraper

COUNTRIES = {
    "Bolivia",
    "Brazil",
    "Burundi",
    "Colombia",
    "Costa Rica",
    "Ecuador",
    "El Salvador",
    "Ethiopia",
    "Guatemala",
    "Honduras",
    "Kenya",
    "Mexico",
    "Nicaragua",
    "Panama",
    "Peru",
    "Rwanda",
    "Tanzania",
    "Uganda",
}
LABELS = ["Taste Like", "Origin", "Altitude", "Variety", "Varietal", "Process", "Roasted for"]
EXCLUDED_URL_PATTERN = re.compile(r"(?:mystery|subscription|gift|sampler|bundle|tea)", re.I)
BASE_PROCESS_PATTERN = re.compile(
    r"\b(?:washed|natural|honey|pulped\s+natural|wet[-\s]+hulled)\b", re.IGNORECASE
)


@register_scraper("monta-coffee")
class MontaCoffeeScraper(RoasterScraper):
    version = "3"

    def discover_product_urls(self) -> list[str]:
        response = self.client.fetch(urljoin(self.roaster.website_url, "/pages/coffee"))
        soup = BeautifulSoup(response.html, "html.parser")
        # Inspect both coffee sections individually. The third carousel is tea.
        # Baseline contains blends, but also regional single-origin coffees.
        carousels = soup.select("featured-collections-carousel")[:2]
        if not carousels:
            raise ValueError("Monta coffee carousels were not found on the coffee page")
        urls = []
        for carousel in carousels:
            for link in carousel.select('a[href*="/products/"]'):
                href = link["href"].split("?", 1)[0]
                if not EXCLUDED_URL_PATTERN.search(href):
                    urls.append(urljoin(response.url, href))
        return list(dict.fromkeys(urls))

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        data = product_json_ld(page)
        if data is None:
            raise SkipProduct("No Shopify Product JSON-LD was found")
        if EXCLUDED_URL_PATTERN.search(page.url):
            raise SkipProduct("Mystery products, subscriptions, gifts, and teas are excluded")
        soup = BeautifulSoup(page.html, "html.parser")
        description_node = soup.select_one(".product-content-below-gallery__description")
        if description_node is None:
            raise SkipProduct("No written product description was found")
        description = clean_text(description_node.get_text(" ", strip=True)) or ""
        fields = {label: _labeled_value(description, label) for label in LABELS}
        narrative = _narrative(description_node)
        variety_text = fields["Variety"] or fields["Varietal"]
        process_text = fields["Process"]
        review_issues = []
        if process_text and not BASE_PROCESS_PATTERN.search(process_text):
            # A labeled Experimental process may be clarified by an explicit
            # statement such as "Sidra Natural Experimental" in the narrative.
            if narrative and BASE_PROCESS_PATTERN.search(narrative):
                process_text = f"{process_text}; {narrative}"
            else:
                review_issues.append(
                    {
                        "field": "base_process",
                        "message": f"No conclusive base process in {process_text!r}",
                    }
                )

        meta = [
            clean_text(node.get_text(" ", strip=True))
            for node in soup.select(".product-info .stacked-meta > div")
        ]
        country, country_issues = self._country(fields["Origin"], meta)
        review_issues.extend(country_issues)
        packages = self._packages(data.get("offers", []), description)
        if not packages:
            raise SkipProduct("No package with explicit mass and price was found")

        altitude_min, altitude_max = _altitude(fields["Altitude"])
        varieties = [value for value in _split_list(variety_text) if not _is_unknown(value)]
        # Most cards are country/producer/farm/variety/process. Collaborations
        # may omit producer or move country to the end, so never mistake a
        # country or regional designation for a producer.
        producer = (
            meta[1] if len(meta) >= 5 and meta[2] and not _country_in_text(meta[1] or "") else None
        )
        farm = meta[2] if len(meta) >= 5 and meta[2] else None
        roasted_for = fields["Roasted for"]
        general_notes = "\n".join(
            part
            for part in [f"Roasted for: {roasted_for}" if roasted_for else None, narrative]
            if part
        )

        return RawCoffeeProduct(
            name=data.get("name") or soup.title.get_text(strip=True),
            product_url=data.get("url") or page.url,
            external_product_id=str(data["productID"]) if data.get("productID") else None,
            country=country,
            region=_region(fields["Origin"], country),
            producer=producer,
            farm_or_station=farm,
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=varieties,
            process_text=process_text,
            package_options=packages,
            primary_flavor_text=_split_list(fields["Taste Like"]),
            general_notes=general_notes or None,
            review_issues=review_issues,
        )

    def _country(
        self, origin: str | None, meta: list[str | None]
    ) -> tuple[str | None, list[dict[str, Any]]]:
        origin_countries = _countries_in_text(origin or "")
        if len(origin_countries) > 1:
            raise SkipProduct(f"Multi-origin blend: {', '.join(origin_countries)}")
        description_country = _country_in_text(origin or "")
        metadata_country = _country_in_text(meta[0] or "") if meta else None
        if description_country and metadata_country and description_country != metadata_country:
            return None, [
                {
                    "field": "origin_country",
                    "message": "Conflicting written countries require human review",
                    "values": [description_country, metadata_country],
                }
            ]
        return description_country or metadata_country, []

    def _packages(self, offers: Any, description: str) -> list[RawPackageOption]:
        if isinstance(offers, dict):
            offers = [offers]
        packages = []
        for offer in offers or []:
            name = clean_text(str(offer.get("name") or "Package")) or "Package"
            mass = _mass_grams(name) or _mass_grams(description)
            price = offer.get("price")
            if price is None:
                continue
            offer_url = str(offer.get("url") or "")
            variant_ids = parse_qs(urlparse(offer_url).query).get("variant", [])
            packages.append(
                RawPackageOption(
                    name=name,
                    external_variant_id=variant_ids[0] if variant_ids else None,
                    mass_grams=mass,
                    price=str(price),
                    compare_at_price=offer.get("highPrice"),
                    currency=offer.get("priceCurrency") or "USD",
                    available=str(offer.get("availability", "")).endswith("InStock"),
                )
            )
        return packages


def _labeled_value(text: str, label: str) -> str | None:
    following = "|".join(re.escape(item) for item in LABELS if item != label)
    pattern = rf"{re.escape(label)}\s*:\s*(.*?)(?=\s+(?:{following})\s*:|$)"
    match = re.search(pattern, text, re.IGNORECASE)
    value = clean_text(match.group(1)) if match else None
    if value is None or _is_unknown(value):
        return None
    if label == "Roasted for":
        brewing_style = re.match(r"(?:Filter|Espresso|Omni(?:\s+roast)?)\b", value, re.IGNORECASE)
        return brewing_style.group(0) if brewing_style else value
    return value


def _is_unknown(value: str | None) -> bool:
    return value is None or not value.strip(" ?\t\r\n")


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [
        cleaned
        for part in re.split(r",|&|\band\b", value, flags=re.IGNORECASE)
        if (cleaned := clean_text(part.strip(" .")))
    ]


def _altitude(value: str | None) -> tuple[int | None, int | None]:
    if not value:
        return None, None
    match = re.search(
        r"(\d{3,4})(?:\s*(?:-|–|—|to)\s*(\d{3,4}))?\s*\+?\s*(?:masl|m(?:eters)?\b|$)",
        value,
        re.IGNORECASE,
    )
    if not match:
        return None, None
    minimum = int(match.group(1))
    return minimum, int(match.group(2)) if match.group(2) else None


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|oz|lbs?)\b", value, re.IGNORECASE)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).casefold()
    multiplier = {"kg": 1000, "g": 1, "oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237}
    return round(amount * multiplier[unit])


def _countries_in_text(value: str) -> list[str]:
    return [
        country
        for country in sorted(COUNTRIES, key=len, reverse=True)
        if re.search(rf"\b{re.escape(country)}\b", value, re.IGNORECASE)
    ]


def _country_in_text(value: str) -> str | None:
    return next(
        (
            country
            for country in sorted(COUNTRIES, key=len, reverse=True)
            if re.search(rf"\b{re.escape(country)}\b", value, re.IGNORECASE)
        ),
        None,
    )


def _region(origin: str | None, country: str | None) -> str | None:
    if not origin:
        return None
    if not country:
        return clean_text(origin)
    region = re.sub(rf"\b{re.escape(country)}\b", "", origin, flags=re.IGNORECASE)
    return clean_text(region.strip(" ,;-"))


def _narrative(description_node: Any) -> str | None:
    paragraphs = []
    for node in description_node.find_all("p"):
        text = clean_text(node.get_text(" ", strip=True))
        if not text or "Orders are roasted" in text or "Taste Like:" in text:
            continue
        paragraphs.append(text)
    return "\n".join(paragraphs) or None
