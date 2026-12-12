from __future__ import annotations

import re
from urllib.parse import urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

from coffee_tracker.normalize import clean_text
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption
from scrapers.base import ProductPage, RoasterScraper, SkipProduct, product_json_ld
from scrapers.registry import register_scraper

EXCLUDED_PRODUCTS = re.compile(r"blend|espresso-roast|tasting-set|unroasted-green-coffee", re.I)


@register_scraper("warka-coffee")
class WarkaCoffeeScraper(RoasterScraper):
    version = "2"

    def discover_product_urls(self) -> list[str]:
        response = self.client.fetch(urljoin(self.roaster.website_url, "/shop"))
        soup = BeautifulSoup(response.html, "html.parser")
        urls = []
        for link in soup.select('a[href*="/products/"]'):
            href = link["href"].split("?", 1)[0]
            if not EXCLUDED_PRODUCTS.search(href):
                urls.append(urljoin(response.url, href))
        return list(dict.fromkeys(urls))

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        return self.parse_products(page)[0]

    def parse_products(self, page: ProductPage) -> list[RawCoffeeProduct]:
        data = product_json_ld(page)
        if data is None:
            raise SkipProduct("No Product JSON-LD was found")
        soup = BeautifulSoup(page.html, "html.parser")
        details = _traceability(soup)
        processes = _option_values(soup, "Process")
        sizes = _size_options(soup)
        offers = data.get("offers", [])
        if isinstance(offers, dict):
            offers = [offers]
        if not processes or not sizes or len(offers) != len(processes) * len(sizes):
            raise SkipProduct("Process/size offer mapping is not conclusive")

        title = data["name"]
        summary = _summary(soup)
        flavors = _flavors(soup)
        roast = _roast_summary(soup)
        roast_options = _option_values(soup, "Roast Level")
        region = details.get("Region")
        zone = details.get("Zone")
        variety = details.get("Varietal")
        products = []
        for process_index, process in enumerate(processes):
            packages = []
            offer_offset = process_index * len(sizes)
            for size_index, (size, _) in enumerate(sizes):
                offer = offers[offer_offset + size_index]
                packages.append(
                    RawPackageOption(
                        name=size,
                        external_variant_id=(
                            f"warka:{urlparse(page.url).path.rstrip('/').split('/')[-1]}:"
                            f"{process.casefold()}:{size.replace(' ', '')}"
                        ),
                        mass_grams=_mass_grams(size),
                        price=str(offer["price"]),
                        currency=offer.get("priceCurrency", "USD"),
                        available=str(offer.get("availability", "")).endswith("InStock"),
                    )
                )
            process_text = process
            if process_index == 0 and details.get("Process"):
                process_text = f"{process}; {details['Process']}"
            products.append(
                RawCoffeeProduct(
                    name=f"{title} ({process})",
                    product_url=_process_url(data.get("url") or page.url, process),
                    country="Ethiopia",
                    region=", ".join(value for value in [region, zone] if value) or None,
                    variety_text=_split_list(variety),
                    process_text=process_text,
                    roast_level_text=roast,
                    package_options=packages,
                    primary_flavor_text=_split_list(flavors),
                    general_notes="\n".join(
                        value
                        for value in [
                            summary,
                            f"Roast options: {', '.join(roast_options)}" if roast_options else None,
                            "Grind options: Whole bean, Filter / drip, Pour over, "
                            "French press, Espresso, Moka pot",
                        ]
                        if value
                    ),
                )
            )
        return products


def _option_group(soup: BeautifulSoup, label: str):
    node = soup.find(string=lambda value: value and value.strip() == label)
    if not node:
        return None
    container = node.parent
    for _ in range(3):
        if container and container.select("button"):
            return container
        container = container.parent if container else None
    return None


def _option_values(soup: BeautifulSoup, label: str) -> list[str]:
    group = _option_group(soup, label)
    if not group:
        return []
    return [
        text
        for button in group.select("button")
        if (text := clean_text(button.get_text(" ", strip=True)))
    ]


def _size_options(soup: BeautifulSoup) -> list[tuple[str, str | None]]:
    group = _option_group(soup, "Size")
    if not group:
        return []
    options = []
    for button in group.select("button"):
        spans = button.find_all("span")
        if spans:
            size = clean_text(spans[0].get_text(" ", strip=True))
            price = clean_text(spans[1].get_text(" ", strip=True)) if len(spans) > 1 else None
            if size:
                options.append((size, price))
    return options


def _traceability(soup: BeautifulSoup) -> dict[str, str]:
    values = {}
    for term in soup.select("dt"):
        value = term.find_next_sibling("dd")
        if value:
            label = clean_text(term.get_text(" ", strip=True))
            text = clean_text(value.get_text(" ", strip=True))
            if label and text:
                values[label] = text
    return values


def _summary(soup: BeautifulSoup) -> str | None:
    heading = soup.find("h1")
    paragraph = heading.find_next_sibling("p") if heading else None
    return clean_text(paragraph.get_text(" ", strip=True)) if paragraph else None


def _flavors(soup: BeautifulSoup) -> str | None:
    heading = soup.find("h1")
    paragraph = heading.find_next_sibling("p") if heading else None
    flavors = paragraph.find_next_sibling("p") if paragraph else None
    return clean_text(flavors.get_text(" ", strip=True)) if flavors else None


def _roast_summary(soup: BeautifulSoup) -> str | None:
    heading = soup.find("h1")
    badges = heading.find_previous_sibling("div") if heading else None
    spans = badges.find_all("span") if badges else []
    if not spans:
        return None
    value = clean_text(spans[-1].get_text(" ", strip=True))
    return re.sub(r"\s+roast$", "", value, flags=re.I) if value else None


def _process_url(url: str, process: str) -> str:
    parts = urlparse(url)
    return urlunparse(parts._replace(query=urlencode({"process": process.casefold()})))


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    value = value.replace("·", ",")
    return [cleaned for part in value.split(",") if (cleaned := clean_text(part.strip(" .")))]


def _mass_grams(value: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(oz|lbs?|kg|g)\b", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).casefold()
    multiplier = {"oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237, "kg": 1000, "g": 1}
    return round(amount * multiplier[unit])
