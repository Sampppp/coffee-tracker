from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from coffee_tracker.analytics import catalog_datasets
from coffee_tracker.models import (
    CoffeeRelease,
    PackageOption,
    PriceObservation,
    ProductListing,
    Roaster,
)


def build_catalog_snapshot(
    session: Session, *, generated_at: datetime | None = None
) -> dict[str, Any]:
    """Build a JSON-serializable snapshot of the public coffee catalog."""
    releases, packages = catalog_datasets(session)
    roasters = session.scalars(select(Roaster).order_by(Roaster.name, Roaster.id)).all()
    observations = session.execute(
        select(
            PriceObservation,
            PackageOption.id,
            PackageOption.mass_grams,
            CoffeeRelease.id,
        )
        .join(PackageOption, PriceObservation.package_option_id == PackageOption.id)
        .join(ProductListing, PackageOption.product_listing_id == ProductListing.id)
        .join(CoffeeRelease, ProductListing.coffee_release_id == CoffeeRelease.id)
        .order_by(
            PriceObservation.observed_at,
            CoffeeRelease.id,
            PackageOption.id,
            PriceObservation.id,
        )
    ).all()

    price_history = []
    for observation, package_id, mass_grams, release_id in observations:
        price_per_250g = (
            (observation.price / mass_grams) * 250 if mass_grams is not None else None
        )
        price_history.append(
            {
                "release_id": release_id,
                "package_id": package_id,
                "observed_at": _iso_utc(observation.observed_at),
                "price": float(observation.price),
                "price_per_250g": (
                    float(price_per_250g) if price_per_250g is not None else None
                ),
                "available": observation.is_available,
            }
        )

    return {
        "schema_version": 1,
        "generated_at": _iso_utc(generated_at or datetime.now(UTC)),
        "is_demo": False,
        "releases": releases,
        "packages": packages,
        "roasters": [
            {
                "name": roaster.name,
                "slug": roaster.slug,
                "website_url": roaster.website_url,
                "location": roaster.location_text,
                "is_local": roaster.is_local,
            }
            for roaster in roasters
        ],
        "price_history": price_history,
    }


def export_catalog(
    session: Session, output: Path, *, generated_at: datetime | None = None
) -> dict[str, Any]:
    """Write a formatted catalog snapshot and return its data."""
    snapshot = build_catalog_snapshot(session, generated_at=generated_at)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as file:
        json.dump(snapshot, file, ensure_ascii=False, allow_nan=False, indent=2)
        file.write("\n")
    return snapshot


def _iso_utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()
