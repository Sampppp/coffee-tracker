from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable

from coffee_tracker.models import Roaster
from scrapers.base import RoasterScraper, ShopClient

_SCRAPERS: dict[str, type[RoasterScraper]] = {}
_loaded = False


def register_scraper(slug: str) -> Callable[[type[RoasterScraper]], type[RoasterScraper]]:
    def decorator(scraper_class: type[RoasterScraper]) -> type[RoasterScraper]:
        if slug in _SCRAPERS and _SCRAPERS[slug] is not scraper_class:
            raise ValueError(f"A scraper is already registered for {slug}")
        _SCRAPERS[slug] = scraper_class
        return scraper_class

    return decorator


def discover_scrapers() -> None:
    global _loaded
    if _loaded:
        return
    import scrapers.roasters

    for module in pkgutil.iter_modules(scrapers.roasters.__path__):
        importlib.import_module(f"scrapers.roasters.{module.name}")
    _loaded = True


def registered_scrapers() -> dict[str, type[RoasterScraper]]:
    discover_scrapers()
    return dict(_SCRAPERS)


def get_scraper_class(slug: str) -> type[RoasterScraper]:
    discover_scrapers()
    try:
        return _SCRAPERS[slug]
    except KeyError as error:
        available = ", ".join(sorted(_SCRAPERS)) or "none"
        raise ValueError(
            f"No scraper registered for '{slug}'. Available adapters: {available}"
        ) from error


def create_scraper(roaster: Roaster, client: ShopClient) -> RoasterScraper:
    return get_scraper_class(roaster.slug)(roaster, client)
