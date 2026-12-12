from __future__ import annotations

import csv
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from coffee_tracker.models import (
    ExcludedProduct,
    ExtractionRecord,
    PriceObservation,
    ProductListing,
    RoastLevel,
)
from coffee_tracker.normalize import clean_text, normalized_key
from coffee_tracker.pipeline import CoffeeImporter

SEPARATOR = " | "
REVIEW_COLUMNS = [
    "extraction_id",
    "roaster",
    "coffee",
    "product_url",
    "issues",
    "review_decision",
    "origin_country",
    "region",
    "producer_name",
    "farm_or_station",
    "altitude_min_masl",
    "altitude_max_masl",
    "varieties",
    "process_text",
    "roast_level",
    "package_names",
    "package_masses_grams",
    "package_prices",
]


class ReviewImportError(ValueError):
    pass


def pending_review_records(session: Session) -> list[ExtractionRecord]:
    """Return only the latest unreviewed, needs-review extraction for each listing."""
    records = session.scalars(
        select(ExtractionRecord)
        .where(ExtractionRecord.product_listing_id.is_not(None))
        .order_by(ExtractionRecord.id)
    ).all()
    latest = {record.product_listing_id: record for record in records}
    pending = [
        record
        for record in latest.values()
        if record.validation_status == "needs_review" and record.review_status == "unreviewed"
    ]
    return sorted(
        pending,
        key=lambda record: (
            record.product_listing.roaster.name.lower(),
            record.product_listing.raw_title.lower(),
        ),
    )


def export_review_csv(session: Session, output: Path) -> int:
    records = pending_review_records(session)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        for record in records:
            writer.writerow(_export_row(session, record))
    return len(records)


def import_review_csv(session: Session, source: Path) -> dict[str, int]:
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or any(
            column not in reader.fieldnames for column in REVIEW_COLUMNS
        ):
            missing = [
                column for column in REVIEW_COLUMNS if column not in (reader.fieldnames or [])
            ]
            raise ReviewImportError(f"CSV is missing required columns: {', '.join(missing)}")
        rows = list(reader)

    latest: dict[int, int] = {}
    extraction_records = session.scalars(
        select(ExtractionRecord).where(ExtractionRecord.product_listing_id.is_not(None))
    )
    for extraction in extraction_records:
        listing_id = extraction.product_listing_id
        if extraction.id > latest.get(listing_id, 0):
            latest[listing_id] = extraction.id
    errors: list[str] = []
    approved = 0
    pending = 0
    already_approved = 0
    removed = 0
    already_removed = 0
    seen: set[int] = set()
    for line_number, row in enumerate(rows, start=2):
        decision = (row.get("review_decision") or "").strip().lower()
        if not decision:
            pending += 1
            continue
        if decision not in {"approve", "remove"}:
            errors.append(
                f"Line {line_number}: review_decision must be 'approve', 'remove', or blank"
            )
            continue
        try:
            extraction_id = int((row.get("extraction_id") or "").strip())
        except ValueError:
            errors.append(f"Line {line_number}: extraction_id must be an integer")
            continue
        if extraction_id in seen:
            errors.append(f"Line {line_number}: duplicate extraction_id {extraction_id}")
            continue
        seen.add(extraction_id)
        record = session.get(ExtractionRecord, extraction_id)
        if record is None:
            errors.append(f"Line {line_number}: unknown extraction_id {extraction_id}")
            continue
        if decision == "remove" and record.review_status == "rejected":
            already_removed += 1
            continue
        if record.product_listing_id is None:
            errors.append(f"Line {line_number}: extraction {extraction_id} has no current listing")
            continue
        if decision == "approve" and record.review_status == "approved":
            already_approved += 1
            continue
        allowed_statuses = {"unreviewed", "approved"} if decision == "remove" else {"unreviewed"}
        if (
            record.validation_status != "needs_review"
            or record.review_status not in allowed_statuses
        ):
            errors.append(f"Line {line_number}: extraction {extraction_id} is not pending review")
            continue
        if latest.get(record.product_listing_id) != record.id:
            errors.append(
                f"Line {line_number}: extraction {extraction_id} is stale; export a fresh CSV"
            )
            continue
        if decision == "remove":
            _remove_listing(session, record)
            removed += 1
            continue
        try:
            _apply_corrections(session, record, row)
        except (ReviewImportError, InvalidOperation, ValueError) as error:
            errors.append(f"Line {line_number}, extraction {extraction_id}: {error}")
            continue
        record.review_status = "approved"
        record.reviewed_at = datetime.now(UTC)
        approved += 1

    if errors:
        session.rollback()
        raise ReviewImportError("No rows were imported:\n" + "\n".join(errors))
    session.commit()
    return {
        "approved": approved,
        "pending": pending,
        "already_approved": already_approved,
        "removed": removed,
        "already_removed": already_removed,
    }


def _remove_listing(session: Session, record: ExtractionRecord) -> None:
    listing = record.product_listing
    listing_id = listing.id
    release = listing.coffee_release
    exclusion = session.scalar(
        select(ExcludedProduct).where(
            ExcludedProduct.roaster_id == listing.roaster_id,
            ExcludedProduct.product_url == listing.product_url,
        )
    )
    if exclusion is None:
        session.add(
            ExcludedProduct(
                roaster_id=listing.roaster_id,
                product_url=listing.product_url,
                reason="Manually marked ineligible during spreadsheet review",
            )
        )
    reviewed_at = datetime.now(UTC)
    extraction_records = session.scalars(
        select(ExtractionRecord).where(ExtractionRecord.product_listing_id == listing_id)
    ).all()
    for extraction in extraction_records:
        extraction.review_status = "rejected"
        extraction.reviewed_at = reviewed_at
    session.delete(listing)
    session.flush()
    remaining_listing = session.scalar(
        select(ProductListing.id).where(ProductListing.coffee_release_id == release.id).limit(1)
    )
    if remaining_listing is None:
        session.delete(release)
    session.flush()


def _export_row(session: Session, record: ExtractionRecord) -> dict[str, Any]:
    listing = record.product_listing
    release = listing.coffee_release
    packages = sorted(listing.package_options, key=lambda package: package.id)
    prices = [_latest_price(session, package.id) for package in packages]
    issues = []
    for issue in record.validation_errors:
        text = f"{issue.get('field', 'unknown')}: {issue.get('message', 'Needs review')}"
        if issue.get("values"):
            text += f" (values: {', '.join(str(value) for value in issue['values'])})"
        issues.append(text)
    return {
        "extraction_id": record.id,
        "roaster": listing.roaster.name,
        "coffee": listing.raw_title,
        "product_url": listing.product_url,
        "issues": "; ".join(issues),
        "review_decision": "",
        "origin_country": release.origin_country or "",
        "region": release.region or "",
        "producer_name": release.producer_name or "",
        "farm_or_station": release.farm_or_station or "",
        "altitude_min_masl": _optional_text(release.altitude_min_masl),
        "altitude_max_masl": _optional_text(release.altitude_max_masl),
        "varieties": SEPARATOR.join(variety.canonical_name for variety in release.varieties),
        "process_text": release.raw_process_text or "",
        "roast_level": listing.roast_level.canonical_name if listing.roast_level else "",
        "package_names": SEPARATOR.join(package.variant_name for package in packages),
        "package_masses_grams": SEPARATOR.join(
            _optional_text(package.mass_grams) for package in packages
        ),
        "package_prices": SEPARATOR.join(
            str(price.price) if price is not None else "" for price in prices
        ),
    }


def _apply_corrections(
    session: Session, record: ExtractionRecord, row: dict[str, str | None]
) -> None:
    listing = record.product_listing
    release = listing.coffee_release
    for column, attribute in (
        ("origin_country", "origin_country"),
        ("region", "region"),
        ("producer_name", "producer_name"),
        ("farm_or_station", "farm_or_station"),
    ):
        setattr(release, attribute, clean_text(_cell(row, column)))

    minimum = _optional_nonnegative_int(_cell(row, "altitude_min_masl"), "altitude_min_masl")
    maximum = _optional_nonnegative_int(_cell(row, "altitude_max_masl"), "altitude_max_masl")
    if minimum is not None and maximum is not None and maximum < minimum:
        raise ReviewImportError("altitude_max_masl must be greater than altitude_min_masl")
    release.altitude_min_masl = minimum
    release.altitude_max_masl = maximum

    importer = CoffeeImporter(session)
    release.varieties = [
        importer.get_or_create_variety(value) for value in _split_list(_cell(row, "varieties"))
    ]
    process_text = clean_text(_cell(row, "process_text"))
    release.raw_process_text = process_text
    if process_text:
        base, additional = importer._processes(process_text)
        release.base_process = base
        release.additional_processes = additional
    else:
        release.base_process = None
        release.additional_processes = []
    listing.roast_level = _roast_level(session, _cell(row, "roast_level"))
    _apply_package_corrections(session, record, listing, row)


def _apply_package_corrections(
    session: Session,
    record: ExtractionRecord,
    listing: ProductListing,
    row: dict[str, str | None],
) -> None:
    packages = sorted(listing.package_options, key=lambda package: package.id)
    masses = _split_aligned(_cell(row, "package_masses_grams"), len(packages), "package masses")
    prices = _split_aligned(_cell(row, "package_prices"), len(packages), "package prices")
    raw_page = record.raw_page
    for package, mass_text, price_text in zip(packages, masses, prices, strict=True):
        package.mass_grams = (
            _optional_positive_int(mass_text, f"mass for {package.variant_name}")
            if mass_text
            else None
        )
        if not price_text:
            raise ReviewImportError(f"Missing price for {package.variant_name}")
        price = _price(price_text, package.variant_name)
        latest = _latest_price(session, package.id)
        if latest is None:
            raise ReviewImportError(f"No existing price observation for {package.variant_name}")
        if Decimal(latest.price) != price:
            session.add(
                PriceObservation(
                    package_option_id=package.id,
                    scrape_run_id=raw_page.scrape_run_id,
                    price=price,
                    compare_at_price=latest.compare_at_price,
                    is_available=latest.is_available,
                )
            )
        session.flush()


def _roast_level(session: Session, value: str) -> RoastLevel | None:
    value = clean_text(value)
    if not value:
        return None
    key = normalized_key(value)
    levels = session.scalars(select(RoastLevel)).all()
    match = next(
        (
            level
            for level in levels
            if key in {normalized_key(level.canonical_name), normalized_key(level.slug)}
        ),
        None,
    )
    if match is None:
        choices = ", ".join(level.canonical_name for level in levels)
        raise ReviewImportError(f"Unknown roast_level {value!r}; choose one of: {choices}")
    return match


def _latest_price(session: Session, package_id: int) -> PriceObservation | None:
    return session.scalar(
        select(PriceObservation)
        .where(PriceObservation.package_option_id == package_id)
        .order_by(PriceObservation.observed_at.desc(), PriceObservation.id.desc())
        .limit(1)
    )


def _cell(row: dict[str, str | None], column: str) -> str:
    return (row.get(column) or "").strip()


def _split_list(value: str) -> list[str]:
    return [part.strip() for part in value.split("|") if part.strip()]


def _split_aligned(value: str, expected: int, label: str) -> list[str]:
    if expected == 0:
        if value:
            raise ReviewImportError(f"{label} were supplied for a listing without packages")
        return []
    parts = [part.strip() for part in value.split("|")]
    if len(parts) != expected:
        raise ReviewImportError(
            f"Expected {expected} {label}, separated by ' | '; got {len(parts)}"
        )
    return parts


def _optional_text(value: object) -> str:
    return "" if value is None else str(value)


def _optional_nonnegative_int(value: str, field: str) -> int | None:
    if not value:
        return None
    number = int(value)
    if number < 0:
        raise ReviewImportError(f"{field} must be nonnegative")
    return number


def _optional_positive_int(value: str, field: str) -> int:
    number = int(value)
    if number <= 0:
        raise ReviewImportError(f"{field} must be greater than zero")
    return number


def _price(value: str, package_name: str) -> Decimal:
    price = Decimal(value)
    if (
        not price.is_finite()
        or price < 0
        or price > Decimal("99999999.99")
        or price != price.quantize(Decimal("0.01"))
    ):
        raise ReviewImportError(
            f"Price for {package_name} must be a valid nonnegative amount with two decimals"
        )
    return price
