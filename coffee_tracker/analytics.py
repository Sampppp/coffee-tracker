from __future__ import annotations

from decimal import Decimal
from statistics import median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from coffee_tracker.models import (
    CoffeeRelease,
    ListingFlavorNote,
    PriceObservation,
    ProductListing,
)

RELEASE_COVERAGE_FIELDS = (
    "has_origin",
    "has_region",
    "has_producer",
    "has_farm",
    "has_variety",
    "has_process",
    "has_elevation",
    "has_roast",
    "has_tasting_notes",
    "has_complete_package",
)


def catalog_datasets(session: Session) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return release-level and current-package datasets for analytics clients."""
    releases = session.scalars(
        select(CoffeeRelease)
        .options(
            selectinload(CoffeeRelease.roaster),
            selectinload(CoffeeRelease.varieties),
            selectinload(CoffeeRelease.base_process),
            selectinload(CoffeeRelease.additional_processes),
            selectinload(CoffeeRelease.listings).selectinload(ProductListing.package_options),
            selectinload(CoffeeRelease.listings).selectinload(ProductListing.roast_level),
        )
        .order_by(CoffeeRelease.id)
    ).all()
    latest_prices = _latest_prices(session)
    flavor_rows = session.scalars(
        select(ListingFlavorNote).options(selectinload(ListingFlavorNote.flavor_note))
    ).all()
    flavors_by_listing: dict[int, dict[str, set[str]]] = {}
    for flavor in flavor_rows:
        roles = flavors_by_listing.setdefault(
            flavor.product_listing_id, {"primary": set(), "secondary": set()}
        )
        roles[flavor.note_role].add(flavor.flavor_note.canonical_name)
    release_rows = []
    package_rows = []
    for release in releases:
        listing_rows = sorted(release.listings, key=lambda listing: listing.id)
        packages = [package for listing in listing_rows for package in listing.package_options]
        current_packages = [
            (package, latest_prices[package.id])
            for package in packages
            if package.id in latest_prices
        ]
        normalized_prices = [
            _price_per_grams(price.price, package.mass_grams, 250)
            for package, price in current_packages
            if package.mass_grams and price.is_available
        ]
        roast_levels = sorted(
            {listing.roast_level.canonical_name for listing in listing_rows if listing.roast_level}
        )
        varieties = sorted(variety.canonical_name for variety in release.varieties)
        additional = sorted(process.canonical_name for process in release.additional_processes)
        available = any(price.is_available for _, price in current_packages)
        primary_url = listing_rows[0].product_url if listing_rows else None
        primary_flavors = sorted(
            {
                flavor
                for listing in listing_rows
                for flavor in flavors_by_listing.get(listing.id, {}).get("primary", set())
            }
        )
        secondary_flavors = sorted(
            {
                flavor
                for listing in listing_rows
                for flavor in flavors_by_listing.get(listing.id, {}).get("secondary", set())
            }
        )
        flavors = sorted(set(primary_flavors) | set(secondary_flavors))
        row = {
            "release_id": release.id,
            "roaster": release.roaster.name,
            "coffee": release.name,
            "origin_country": release.origin_country,
            "region": release.region,
            "producer": release.producer_name,
            "farm_or_station": release.farm_or_station,
            "altitude_min_masl": release.altitude_min_masl,
            "altitude_max_masl": release.altitude_max_masl,
            "altitude_midpoint_masl": _midpoint(
                release.altitude_min_masl, release.altitude_max_masl
            ),
            "varieties": varieties,
            "base_process": release.base_process.canonical_name if release.base_process else None,
            "additional_processes": additional,
            "raw_process_text": release.raw_process_text,
            "roast_levels": roast_levels,
            "primary_flavors": primary_flavors,
            "secondary_flavors": secondary_flavors,
            "flavors": flavors,
            "available": available,
            "listing_count": len(listing_rows),
            "product_url": primary_url,
            "general_notes": release.general_notes,
            "price_per_250g": float(median(normalized_prices)) if normalized_prices else None,
            "has_origin": release.origin_country is not None,
            "has_region": release.region is not None,
            "has_producer": release.producer_name is not None,
            "has_farm": release.farm_or_station is not None,
            "has_variety": bool(varieties),
            "has_process": release.base_process is not None,
            "has_elevation": release.altitude_min_masl is not None
            or release.altitude_max_masl is not None,
            "has_roast": bool(roast_levels),
            "has_tasting_notes": bool(flavors),
            "has_complete_package": any(
                package.mass_grams is not None for package, _ in current_packages
            ),
        }
        release_rows.append(row)
        for listing in listing_rows:
            for package in listing.package_options:
                price = latest_prices.get(package.id)
                if price is None:
                    continue
                package_rows.append(
                    {
                        "release_id": release.id,
                        "listing_id": listing.id,
                        "package_id": package.id,
                        "roaster": release.roaster.name,
                        "coffee": release.name,
                        "origin_country": release.origin_country,
                        "region": release.region,
                        "varieties": varieties,
                        "base_process": row["base_process"],
                        "additional_processes": additional,
                        "roast_level": (
                            listing.roast_level.canonical_name if listing.roast_level else None
                        ),
                        "package": package.variant_name,
                        "mass_grams": package.mass_grams,
                        "price": float(price.price),
                        "compare_at_price": (
                            float(price.compare_at_price) if price.compare_at_price else None
                        ),
                        "available": price.is_available,
                        "observed_at": price.observed_at.isoformat(),
                        "product_url": listing.product_url,
                        "price_per_250g": _optional_float(
                            _price_per_grams(price.price, package.mass_grams, 250)
                        ),
                        "price_per_18g": _optional_float(
                            _price_per_grams(price.price, package.mass_grams, 18)
                        ),
                    }
                )
    return release_rows, package_rows


def _latest_prices(session: Session) -> dict[int, PriceObservation]:
    observations = session.scalars(
        select(PriceObservation).order_by(
            PriceObservation.package_option_id,
            PriceObservation.observed_at,
            PriceObservation.id,
        )
    ).all()
    return {observation.package_option_id: observation for observation in observations}


def _price_per_grams(price: Decimal, mass_grams: int | None, target_grams: int) -> Decimal | None:
    if not mass_grams:
        return None
    return (price / mass_grams) * target_grams


def _optional_float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _midpoint(minimum: int | None, maximum: int | None) -> float | None:
    if minimum is None and maximum is None:
        return None
    if minimum is None:
        return float(maximum)
    if maximum is None:
        return float(minimum)
    return (minimum + maximum) / 2
