import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from coffee_tracker.analytics import catalog_datasets
from coffee_tracker.models import PackageOption, PriceObservation, Roaster
from coffee_tracker.pipeline import CoffeeImporter
from coffee_tracker.site_export import build_catalog_snapshot, export_catalog
from tests.test_pipeline import product


def test_snapshot_contains_current_catalog_roasters_and_chronological_history(
    session: Session, roaster: Roaster, scrape_context
):
    roaster.location_text = "Washington, DC"
    roaster.is_local = True
    run, page = scrape_context
    CoffeeImporter(session).import_product(product(), roaster, run, page, "test-1")
    package = session.scalar(select(PackageOption))
    current = session.scalar(select(PriceObservation))
    current.observed_at = datetime(2026, 1, 2, 12, tzinfo=UTC)
    session.add_all(
        [
            PriceObservation(
                package_option_id=package.id,
                scrape_run_id=run.id,
                price=Decimal("20.00"),
                is_available=False,
                observed_at=datetime(2026, 1, 1, 12, tzinfo=UTC),
            ),
            PriceObservation(
                package_option_id=package.id,
                scrape_run_id=run.id,
                price=Decimal("30.00"),
                is_available=True,
                observed_at=datetime(2026, 1, 3, 12, tzinfo=UTC),
            ),
        ]
    )
    session.commit()
    releases, packages = catalog_datasets(session)

    snapshot = build_catalog_snapshot(
        session, generated_at=datetime(2026, 2, 1, 8, 30, 15)
    )

    assert snapshot["schema_version"] == 1
    assert snapshot["generated_at"] == "2026-02-01T08:30:15+00:00"
    assert snapshot["is_demo"] is False
    assert snapshot["releases"] == releases
    assert snapshot["packages"] == packages
    assert snapshot["roasters"] == [
        {
            "name": "Test Roaster",
            "slug": "test-roaster",
            "website_url": "https://test.example",
            "location": "Washington, DC",
            "is_local": True,
        }
    ]
    assert [row["observed_at"] for row in snapshot["price_history"]] == [
        "2026-01-01T12:00:00+00:00",
        "2026-01-02T12:00:00+00:00",
        "2026-01-03T12:00:00+00:00",
    ]
    assert [row["price"] for row in snapshot["price_history"]] == [20.0, 28.0, 30.0]
    assert snapshot["price_history"][0]["available"] is False
    assert snapshot["price_history"][0]["price_per_250g"] == pytest.approx(20.0)
    assert all(row["release_id"] == releases[0]["release_id"] for row in snapshot["price_history"])
    assert all(row["package_id"] == package.id for row in snapshot["price_history"])


def test_price_history_without_mass_has_no_normalized_price(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    listing = CoffeeImporter(session).import_product(product(), roaster, run, page, "test-1")
    package = PackageOption(
        product_listing_id=listing.id,
        variant_key="external:unknown-mass",
        variant_name="Unknown size",
        mass_grams=None,
    )
    session.add(package)
    session.flush()
    session.add(
        PriceObservation(
            package_option_id=package.id,
            scrape_run_id=run.id,
            price=Decimal("12.50"),
            observed_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    session.commit()

    snapshot = build_catalog_snapshot(session)
    row = next(row for row in snapshot["price_history"] if row["package_id"] == package.id)

    assert row["price"] == 12.5
    assert row["price_per_250g"] is None


def test_export_writes_formatted_utf8_json_and_returns_snapshot(
    session: Session, roaster: Roaster, tmp_path
):
    roaster.name = "Café Test"
    session.commit()
    output = tmp_path / "nested" / "catalog.json"
    generated_at = datetime(2026, 2, 1, 8, 30, 15, tzinfo=UTC)

    snapshot = export_catalog(session, output, generated_at=generated_at)

    raw = output.read_bytes()
    assert raw.endswith(b"\n")
    assert raw.startswith(b'{\n  "schema_version": 1,')
    assert "Café Test" in raw.decode("utf-8")
    assert json.loads(raw) == snapshot


def test_empty_database_exports_an_empty_catalog(session: Session):
    snapshot = build_catalog_snapshot(
        session, generated_at=datetime(2026, 2, 1, tzinfo=UTC)
    )

    assert snapshot == {
        "schema_version": 1,
        "generated_at": "2026-02-01T00:00:00+00:00",
        "is_demo": False,
        "releases": [],
        "packages": [],
        "roasters": [],
        "price_history": [],
    }
