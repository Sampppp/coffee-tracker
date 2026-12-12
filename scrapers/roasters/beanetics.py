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

BLEND_HANDLES = {
    "atomic-espresso",
    "big-bang",
    "cro-magnon",
    "lucy-blend",
    "neanderthal",
    "woolly-mammoth",
}
COUNTRIES = {
    "decaffeinated-sumatra": "Indonesia",
    "costa-rican": "Costa Rica",
    "decaffeinated-ethiopian": "Ethiopia",
    "ethiopian-natural-anaerobic-micro-lot-series": "Ethiopia",
    "bali-blue-moon-organically-grown": "Indonesia",
    "sulawesi-organically-grown-1": "Indonesia",
    "kenyan-aa-1": "Kenya",
    "el-salvador": "El Salvador",
    "colombian-organic-sierra-santa-rosa": "Colombia",
    "jamaican-blue-mountain": "Jamaica",
    "guatemalan-antigua": "Guatemala",
    "decaffeinated-mayan": "Mexico",
    "brazilian-roast": "Brazil",
    "guatemalan-huehuetanango": "Guatemala",
    "colombian-roast-conventional": "Colombia",
    "sumatra-mandhling": "Indonesia",
    "ethiopian-yirgacheffe": "Ethiopia",
}
REGIONS = {
    "costa-rican": "Tarrazu or Central Valley",
    "decaffeinated-ethiopian": "Sidamo",
    "bali-blue-moon-organically-grown": "Bali, Kintamani Highlands",
    "sulawesi-organically-grown-1": "Sulawesi",
    "colombian-organic-sierra-santa-rosa": "Santa Rosa de Cabal",
    "jamaican-blue-mountain": "Blue Mountain",
    "guatemalan-antigua": "Antigua",
    "decaffeinated-mayan": "Chiapas / Veracruz",
    "brazilian-roast": "Sul de Minas or Cerrado",
    "guatemalan-huehuetanango": "Huehuetenango",
    "colombian-roast-conventional": "Huila or Antioquia",
    "sumatra-mandhling": "North Sumatra, Mandailing",
    "ethiopian-yirgacheffe": "Yirgacheffe, Gedeo Zone",
}
VARIETIES = {
    "costa-rican": ["Caturra", "Catuai", "Villa Sarchi"],
    "bali-blue-moon-organically-grown": ["Typica", "Bourbon", "Catimor"],
    "colombian-organic-sierra-santa-rosa": ["Caturra", "Castillo", "Typica"],
    "decaffeinated-mayan": ["Typica", "Bourbon", "Mundo Novo"],
    "brazilian-roast": ["Mundo Novo", "Catuai", "Bourbon"],
    "colombian-roast-conventional": ["Caturra", "Castillo", "Colombia"],
    "sumatra-mandhling": ["Typica", "Bourbon", "Tim Tim", "Sigararutang"],
    "ethiopian-yirgacheffe": ["Ethiopian Heirloom"],
}
PROCESSES = {
    "costa-rican": "Washed (fully washed, sun-dried)",
    "decaffeinated-ethiopian": "Natural; decaffeinated",
    "ethiopian-natural-anaerobic-micro-lot-series": "Natural anaerobic fermentation",
    "bali-blue-moon-organically-grown": "Wet-hulled (Giling Basah)",
    "sulawesi-organically-grown-1": "sun-dry method",
    "colombian-organic-sierra-santa-rosa": "Washed (fully washed, sun-dried)",
    "decaffeinated-mayan": "Washed; Mountain Water Process decaffeination",
    "brazilian-roast": "Natural or pulped natural",
    "colombian-roast-conventional": "Washed (fully washed, sun-dried)",
    "sumatra-mandhling": "Wet-hulled (Giling Basah)",
    "ethiopian-yirgacheffe": "Washed (fully washed, sun-dried on raised African beds)",
}
PRODUCERS = {
    "costa-rican": "smallholder mill cooperative",
    "bali-blue-moon-organically-grown": "Subak Abian cooperative",
    "colombian-organic-sierra-santa-rosa": "smallholder cooperative",
    "decaffeinated-mayan": "smallholder cooperatives",
    "colombian-roast-conventional": "smallholder cooperatives",
    "sumatra-mandhling": "smallholder cooperative",
    "ethiopian-yirgacheffe": "smallholder cooperative",
}
FLAVORS = {
    "sulawesi-organically-grown-1": ["sweetness", "earthiness"],
    "kenyan-aa-1": ["black-current", "citrus"],
    "el-salvador": ["citrus", "almond"],
    "jamaican-blue-mountain": ["floral", "spice", "citric"],
    "guatemalan-antigua": ["deep chocolate", "smokiness", "spice"],
    "decaffeinated-ethiopian": ["sweet", "fruity", "spice"],
    "guatemalan-huehuetanango": ["milk chocolate", "caramel", "sweet orange"],
}


@register_scraper("beanetics")
class BeaneticsScraper(RoasterScraper):
    version = "1"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._products_by_handle: dict[str, dict[str, Any]] = {}

    def discover_product_urls(self) -> list[str]:
        collection_url = urljoin(self.roaster.website_url, "/collections/roasted-beans")
        collection = self.client.fetch(collection_url)
        soup = BeautifulSoup(collection.html, "html.parser")
        handles = []
        for link in soup.select('a[href*="/collections/roasted-beans/products/"]'):
            handle = urlparse(link["href"]).path.rstrip("/").split("/")[-1]
            if handle and handle not in BLEND_HANDLES:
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
        if product is None or handle in BLEND_HANDLES:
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
        roast, roast_issues = _roast(product, description)
        review_issues = list(roast_issues)
        if handle in {"brazilian-roast", "sulawesi-organically-grown-1"}:
            review_issues.append(
                {
                    "field": "base_process",
                    "message": f"No single conclusive base process in {PROCESSES[handle]!r}",
                }
            )
        altitude_min, altitude_max = _altitude(description)
        return RawCoffeeProduct(
            name=product["title"],
            product_url=urljoin(page.url, f"/products/{handle}"),
            external_product_id=str(product["id"]),
            country=COUNTRIES.get(handle),
            region=REGIONS.get(handle),
            producer=PRODUCERS.get(handle),
            altitude_min_masl=altitude_min,
            altitude_max_masl=altitude_max,
            variety_text=VARIETIES.get(handle, []),
            process_text=PROCESSES.get(handle),
            roast_level_text=roast,
            package_options=packages,
            primary_flavor_text=_flavors(handle, description),
            general_notes=description,
            review_issues=review_issues,
        )

    @staticmethod
    def _packages(variants: list[dict[str, Any]]) -> list[RawPackageOption]:
        packages = []
        for variant in variants:
            name = variant.get("title") or variant.get("option1") or ""
            mass = _mass_grams(variant.get("option1") or name)
            price = variant.get("price")
            if mass is None or price is None:
                continue
            grind = variant.get("option2")
            if grind is None and re.search(r"\bWhole Bean\b", name, re.I):
                grind = "Whole Bean"
            packages.append(
                RawPackageOption(
                    name=name,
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


def _roast(product: dict[str, Any], description: str) -> tuple[str | None, list[dict[str, Any]]]:
    body_match = re.search(r"\bRoast:\s*(Medium-Dark|Medium|Light|Dark)\b", description, re.I)
    body_roast = body_match.group(1).title() if body_match else None
    tag_roast = next(
        (
            tag.removesuffix(" Roast")
            for tag in product.get("tags", [])
            if tag in {"Light Roast", "Medium Roast", "Medium-Dark Roast", "Dark Roast"}
        ),
        None,
    )
    if body_roast and tag_roast and body_roast.casefold() != tag_roast.casefold():
        return None, [
            {
                "field": "roast_level",
                "message": "Conflicting written roast levels require human review",
                "values": [body_roast, tag_roast],
            }
        ]
    return body_roast or tag_roast, []


def _altitude(description: str) -> tuple[int | None, int | None]:
    match = re.search(r"Altitude:\s*([\d,]+)[–-]([\d,]+) meters", description, re.I)
    if not match:
        return None, None
    return int(match.group(1).replace(",", "")), int(match.group(2).replace(",", ""))


def _flavors(handle: str, description: str) -> list[str]:
    match = re.search(r"Tasting notes:\s*(.*?)\s+At a glance", description, re.I)
    if not match and handle == "ethiopian-natural-anaerobic-micro-lot-series":
        match = re.search(r"Flavor:\s*(.*?)\s+Body:", description, re.I)
    if match:
        notes = []
        for part in match.group(1).split(","):
            note = clean_text(part.strip(" ."))
            if note and not re.search(r"\bacidity\b|\bbody\b|\bfinish\b|\bmouthfeel\b", note, re.I):
                notes.append(note)
        return notes
    return FLAVORS.get(handle, [])


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?)\.?\b", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    multiplier = 28.349523125 if match.group(2).casefold() == "oz" else 453.59237
    return round(amount * multiplier)
