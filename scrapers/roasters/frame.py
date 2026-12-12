from __future__ import annotations

import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct
from scrapers.registry import register_scraper

ELIGIBLE_TITLE = re.compile(r"^(?:\[Decaf\]\s+)?(?:Ethiopia|Honduras|Colombia)\b", re.I)
LABELS = ["origin", "process", "cupping note", "cupping notes", "roasting level", "net weight"]


@register_scraper("frame")
class FrameScraper(RoasterScraper):
    version = "1"

    def discover_product_urls(self) -> list[str]:
        response = self.client.fetch(urljoin(self.roaster.website_url, "/shop"))
        soup = BeautifulSoup(response.html, "html.parser")
        urls = []
        for link in soup.select('a[href*="/shop/p/"]'):
            title = (
                clean_text(link.get_text(" ", strip=True))
                or clean_text(link.parent.get("aria-label", ""))
                or ""
            )
            if ELIGIBLE_TITLE.search(title) and not re.search(r"\bblend\b", title, re.I):
                urls.append(urljoin(response.url, link["href"].split("?", 1)[0]))
        return list(dict.fromkeys(urls))

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        soup = BeautifulSoup(page.html, "html.parser")
        detail = soup.select_one(".product-detail[data-context]")
        if detail is None:
            raise SkipProduct("No Squarespace product data was found")
        context = json.loads(detail["data-context"])
        product = context["product"]
        title = product["title"]
        if not ELIGIBLE_TITLE.search(title) or re.search(r"\bblend\b", title, re.I):
            raise SkipProduct("Product is not an eligible single-origin coffee")
        narrative = clean_text(
            BeautifulSoup(product.get("description") or "", "html.parser").get_text(" ", strip=True)
        )
        main = soup.select_one("main") or soup
        text = clean_text(main.get_text(" ", strip=True)) or ""
        fields = {label: _labeled_value(text, label) for label in LABELS}
        mass = _mass_grams(fields["net weight"])
        variants = product.get("variants", [])
        packages = []
        for variant in variants:
            price = (variant.get("price") or {}).get("value")
            if mass is None or price is None:
                continue
            packages.append(
                RawPackageOption(
                    name=fields["net weight"] or "Package",
                    external_variant_id=variant.get("id"),
                    mass_grams=mass,
                    price=price,
                    currency=(variant.get("price") or {}).get("currency", "USD"),
                    available=not variant.get("soldOut", False),
                )
            )
        if not packages:
            raise SkipProduct("No package with explicit retail mass and price was found")

        altitude_min, altitude_max = _altitude(narrative or "")
        return RawCoffeeProduct(
            name=title,
            product_url=urljoin(page.url, product["fullUrl"]),
            external_product_id=product.get("id"),
            country=_country(title),
            region=_region(title),
            producer=_producer(title),
            farm_or_station=_farm(title),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=_varieties(title),
            process_text=_process(fields["process"]),
            roast_level_text=fields["roasting level"],
            package_options=packages,
            primary_flavor_text=_split_list(fields["cupping note"] or fields["cupping notes"]),
            general_notes=narrative,
        )


def _labeled_value(text: str, label: str) -> str | None:
    following = "|".join(re.escape(item) for item in LABELS if item != label)
    match = re.search(
        rf"\b{re.escape(label)}\s*:\s*(.*?)\s*(?=\b(?:{following})\s*:|$)",
        text,
        re.IGNORECASE,
    )
    return clean_text(match.group(1).strip(" .")) if match else None


def _country(title: str) -> str | None:
    match = re.search(r"\b(Ethiopia|Honduras|Colombia)\b", title, re.I)
    return match.group(1).title() if match else None


def _region(title: str) -> str | None:
    if title.startswith("Ethiopia"):
        return "Gedeb, Yirgacheffe"
    if title.startswith("Honduras"):
        return "Pacavita"
    if title.startswith("Colombia"):
        return "Huila"
    if "Valle Del Cauca" in title:
        return "Valle del Cauca"
    return None


def _producer(title: str) -> str | None:
    if title.startswith("Ethiopia"):
        return "Worka Chelchele farming community"
    if title.startswith("Honduras"):
        return "Silvestre Vasquez and Joel Lopez"
    return None


def _farm(title: str) -> str | None:
    if title.startswith("Ethiopia"):
        return "Worka Chelchele washing station"
    if title.startswith("Honduras"):
        return "Los Lesquines"
    return None


def _varieties(title: str) -> list[str]:
    return ["Bourbon", "Caturra", "Catuai"] if title.startswith("Honduras") else []


def _process(value: str | None) -> str | None:
    if not value:
        return None
    if value.casefold() == "washed_decaffeination":
        return "Washed; decaffeination"
    return clean_text(value)


def _altitude(narrative: str) -> tuple[int | None, int | None]:
    match = re.search(
        r"(?:elevations ranging from|altitude spans)\s*([\d,]+)\s*to\s*([\d,]+)"
        r"\s*(?:meters above sea level|masl)",
        narrative,
        re.I,
    )
    if not match:
        return None, None
    return int(match.group(1).replace(",", "")), int(match.group(2).replace(",", ""))


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [cleaned for part in value.split("|") if (cleaned := clean_text(part.strip(" .")))]


def _mass_grams(value: str | None) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*g\b", value or "", re.I)
    return int(match.group(1)) if match else None
