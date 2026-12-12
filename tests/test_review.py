import csv
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from coffee_tracker.models import (
    CoffeeRelease,
    ExcludedProduct,
    ExtractionRecord,
    PriceObservation,
    ProductListing,
    Roaster,
)
from coffee_tracker.pipeline import CoffeeImporter
from coffee_tracker.review import (
    REVIEW_COLUMNS,
    ReviewImportError,
    export_review_csv,
    import_review_csv,
    pending_review_records,
)
from coffee_tracker.schemas import RawCoffeeProduct


def flagged_product() -> RawCoffeeProduct:
    return RawCoffeeProduct(
        name="Manual Review Coffee",
        product_url="https://test.example/products/manual-review",
        country="Ethiopia",
        region="Yirgacheffe",
        roast_level_text="Light",
        package_options=[
            {
                "name": "Retail bag",
                "external_variant_id": "manual-bag",
                "price": "24.00",
            }
        ],
    )


def import_flagged(session: Session, roaster: Roaster, scrape_context) -> ExtractionRecord:
    run, page = scrape_context
    listing = CoffeeImporter(session).import_product(
        flagged_product(), roaster, run, page, "test-1"
    )
    session.commit()
    return session.scalar(
        select(ExtractionRecord).where(ExtractionRecord.product_listing_id == listing.id)
    )


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_export_contains_only_latest_flagged_listing_with_editable_fields(
    session: Session, roaster: Roaster, scrape_context, tmp_path: Path
):
    record = import_flagged(session, roaster, scrape_context)
    run, page = scrape_context
    listing = record.product_listing
    CoffeeImporter(session).import_product(flagged_product(), roaster, run, page, "test-1")
    valid_data = flagged_product().model_dump()
    valid_data.update(
        {
            "name": "Valid Coffee",
            "product_url": "https://test.example/products/valid",
            "variety_text": ["Gesha"],
            "process_text": "Washed",
            "package_options": [
                {
                    "name": "250 g",
                    "external_variant_id": "valid-bag",
                    "mass_grams": 250,
                    "price": "25.00",
                }
            ],
        }
    )
    valid = RawCoffeeProduct(**valid_data)
    CoffeeImporter(session).import_product(valid, roaster, run, page, "test-1")
    session.commit()
    output = tmp_path / "review.csv"

    assert export_review_csv(session, output) == 1
    rows = read_rows(output)
    assert len(rows) == 1
    row = rows[0]
    assert int(row["extraction_id"]) != record.id
    assert row["roaster"] == "Test Roaster"
    assert row["coffee"] == "Manual Review Coffee"
    assert row["product_url"] == listing.product_url
    assert "variety_text" in row["issues"]
    assert "package_options" in row["issues"]
    assert row["review_decision"] == ""
    assert row["origin_country"] == "Ethiopia"
    assert row["package_names"] == "Retail bag"
    assert row["package_masses_grams"] == ""
    assert row["package_prices"] == "24.00"


def test_import_applies_corrections_approves_row_and_removes_it_from_next_export(
    session: Session, roaster: Roaster, scrape_context, tmp_path: Path
):
    record = import_flagged(session, roaster, scrape_context)
    source = tmp_path / "review.csv"
    export_review_csv(session, source)
    row = read_rows(source)[0]
    row.update(
        {
            "review_decision": "approve",
            "region": "Gedeb",
            "producer_name": "Test Producer",
            "altitude_min_masl": "1900",
            "altitude_max_masl": "2100",
            "varieties": "Kurume | Heirloom",
            "process_text": "Natural with thermal shock",
            "roast_level": "Light-Medium",
            "package_masses_grams": "250",
            "package_prices": "26.50",
        }
    )
    write_rows(source, [row])

    assert import_review_csv(session, source) == {
        "approved": 1,
        "pending": 0,
        "already_approved": 0,
        "removed": 0,
        "already_removed": 0,
    }
    release = record.product_listing.coffee_release
    assert release.region == "Gedeb"
    assert release.producer_name == "Test Producer"
    assert release.altitude_min_masl == 1900
    assert release.altitude_max_masl == 2100
    assert {variety.canonical_name for variety in release.varieties} == {"Kurume", "Heirloom"}
    assert release.base_process.slug == "natural"
    assert [process.slug for process in release.additional_processes] == ["thermal-shock"]
    assert record.product_listing.roast_level.slug == "light-medium"
    package = record.product_listing.package_options[0]
    assert package.mass_grams == 250
    latest_price = session.scalar(
        select(PriceObservation)
        .where(PriceObservation.package_option_id == package.id)
        .order_by(PriceObservation.id.desc())
        .limit(1)
    )
    assert latest_price.price == Decimal("26.50")
    assert record.review_status == "approved"
    assert record.reviewed_at is not None
    assert export_review_csv(session, tmp_path / "remaining.csv") == 0


def test_blank_decision_leaves_row_and_all_metadata_unchanged(
    session: Session, roaster: Roaster, scrape_context, tmp_path: Path
):
    record = import_flagged(session, roaster, scrape_context)
    source = tmp_path / "review.csv"
    export_review_csv(session, source)
    row = read_rows(source)[0]
    row["varieties"] = "Gesha"
    write_rows(source, [row])

    assert import_review_csv(session, source)["pending"] == 1
    assert record.review_status == "unreviewed"
    assert record.product_listing.coffee_release.varieties == []
    assert len(pending_review_records(session)) == 1


def test_import_is_atomic_and_reports_actionable_errors(
    session: Session, roaster: Roaster, scrape_context, tmp_path: Path
):
    record = import_flagged(session, roaster, scrape_context)
    source = tmp_path / "review.csv"
    export_review_csv(session, source)
    row = read_rows(source)[0]
    row.update(
        {
            "review_decision": "approve",
            "varieties": "Gesha",
            "roast_level": "Mediumish",
        }
    )
    write_rows(source, [row])

    with pytest.raises(ReviewImportError, match="Unknown roast_level"):
        import_review_csv(session, source)
    assert record.review_status == "unreviewed"
    assert record.product_listing.coffee_release.varieties == []


def test_stale_export_is_rejected_instead_of_overwriting_newer_extraction(
    session: Session, roaster: Roaster, scrape_context, tmp_path: Path
):
    record = import_flagged(session, roaster, scrape_context)
    run, page = scrape_context
    CoffeeImporter(session).import_product(flagged_product(), roaster, run, page, "test-1")
    session.commit()
    source = tmp_path / "stale.csv"
    export_review_csv(session, source)
    row = read_rows(source)[0]
    row["extraction_id"] = str(record.id)
    row["review_decision"] = "approve"
    write_rows(source, [row])

    with pytest.raises(ReviewImportError, match="is stale"):
        import_review_csv(session, source)


def test_remove_deletes_listing_and_release_and_persists_scrape_exclusion(
    session: Session, roaster: Roaster, scrape_context, tmp_path: Path
):
    record = import_flagged(session, roaster, scrape_context)
    source = tmp_path / "review.csv"
    export_review_csv(session, source)
    row = read_rows(source)[0]
    row["review_decision"] = "remove"
    write_rows(source, [row])

    assert import_review_csv(session, source) == {
        "approved": 0,
        "pending": 0,
        "already_approved": 0,
        "removed": 1,
        "already_removed": 0,
    }
    assert session.get(ProductListing, record.product_listing_id) is None
    assert session.scalar(select(CoffeeRelease)) is None
    exclusion = session.scalar(select(ExcludedProduct))
    assert exclusion.product_url == "https://test.example/products/manual-review"
    assert exclusion.roaster_id == roaster.id
    assert record.review_status == "rejected"
    assert import_review_csv(session, source)["already_removed"] == 1


def test_reimporting_an_already_approved_row_is_idempotent(
    session: Session, roaster: Roaster, scrape_context, tmp_path: Path
):
    import_flagged(session, roaster, scrape_context)
    source = tmp_path / "review.csv"
    export_review_csv(session, source)
    row = read_rows(source)[0]
    row["review_decision"] = "approve"
    write_rows(source, [row])
    import_review_csv(session, source)

    assert import_review_csv(session, source) == {
        "approved": 0,
        "pending": 0,
        "already_approved": 1,
        "removed": 0,
        "already_removed": 0,
    }
