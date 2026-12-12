from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from coffee_tracker.models import Roaster
from coffee_tracker.schemas import RawCoffeeProduct

USER_AGENT = "CoffeeTracker/0.1 (+personal coffee catalog; respectful scraper)"


@dataclass
class FetchResponse:
    url: str
    status_code: int
    html: str
    fetched_at: datetime


@dataclass
class ProductPage:
    url: str
    html: str
    structured_data: list[dict[str, Any]]
    fetched_at: datetime
    status_code: int = 200


class SkipProduct(ValueError):
    """Deliberately exclude a product with insufficient or conflicting text data."""


class ShopClient(Protocol):
    def fetch(self, url: str) -> FetchResponse: ...


class HttpShopClient:
    """Rate-limited HTTP client with robots.txt checks and conservative retries."""

    def __init__(self, delay_seconds: float = 1.0, timeout_seconds: float = 30.0) -> None:
        self.delay_seconds = delay_seconds
        self._last_request_by_host: dict[str, float] = {}
        self._robots_by_origin: dict[str, robotparser.RobotFileParser | None] = {}
        self._client = httpx.Client(
            follow_redirects=True,
            timeout=timeout_seconds,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HttpShopClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def fetch(self, url: str) -> FetchResponse:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_by_origin:
            self._robots_by_origin[origin] = self._load_robots(origin)
        robots = self._robots_by_origin[origin]
        if robots is not None and not robots.can_fetch(USER_AGENT, url):
            raise PermissionError(f"robots.txt disallows fetching {url}")

        self._wait(parsed.netloc)
        response = self._client.get(url)
        if response.status_code in {429, 500, 502, 503, 504}:
            retry_after = response.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else 2.0
            time.sleep(delay)
            self._wait(parsed.netloc)
            response = self._client.get(url)
        response.raise_for_status()
        return FetchResponse(
            url=str(response.url),
            status_code=response.status_code,
            html=response.text,
            fetched_at=datetime.now(UTC),
        )

    def _load_robots(self, origin: str) -> robotparser.RobotFileParser | None:
        try:
            response = self._client.get(urljoin(origin, "/robots.txt"))
            if response.status_code >= 400:
                return None
            parser = robotparser.RobotFileParser()
            parser.parse(response.text.splitlines())
            return parser
        except httpx.HTTPError:
            # A network failure should not be interpreted as a blanket prohibition forever;
            # the page request itself will still be rate limited and retried conservatively.
            return None

    def _wait(self, host: str) -> None:
        elapsed = time.monotonic() - self._last_request_by_host.get(host, 0.0)
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)
        self._last_request_by_host[host] = time.monotonic()


class RoasterScraper(ABC):
    """Contract implemented by every versioned, roaster-specific adapter."""

    version = "1"

    def __init__(self, roaster: Roaster, client: ShopClient) -> None:
        self.roaster = roaster
        self.client = client

    @abstractmethod
    def discover_product_urls(self) -> list[str]:
        """Discover candidate single-origin product pages, without importing them."""

    @abstractmethod
    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        """Parse one archived page. Database access is deliberately unavailable."""

    def parse_products(self, page: ProductPage) -> list[RawCoffeeProduct]:
        """Optionally expand configurable pages into multiple distinct coffee releases."""
        return [self.parse_product(page)]

    def make_page(self, response: FetchResponse) -> ProductPage:
        return ProductPage(
            url=response.url,
            html=response.html,
            structured_data=extract_json_ld(response.html),
            fetched_at=response.fetched_at,
            status_code=response.status_code,
        )


def extract_json_ld(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    documents: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        content = script.string or script.get_text()
        if not content.strip():
            continue
        try:
            value = json.loads(content)
        except (json.JSONDecodeError, TypeError):
            continue
        documents.extend(_flatten_json_ld(value))
    return documents


def _flatten_json_ld(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, list):
        for item in value:
            yield from _flatten_json_ld(item)
    elif isinstance(value, dict):
        yield value
        graph = value.get("@graph")
        if graph is not None:
            yield from _flatten_json_ld(graph)


def product_json_ld(page: ProductPage) -> dict[str, Any] | None:
    for node in page.structured_data:
        node_type = node.get("@type", [])
        types = [node_type] if isinstance(node_type, str) else node_type
        if "Product" in types:
            return node
    return None
