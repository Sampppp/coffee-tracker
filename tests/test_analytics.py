import pytest
from sqlalchemy.orm import Session

from coffee_tracker.analytics import catalog_datasets
from coffee_tracker.models import Roaster
from coffee_tracker.pipeline import CoffeeImporter
from tests.test_pipeline import product


def test_catalog_datasets_normalize_current_prices_and_release_metadata(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    CoffeeImporter(session).import_product(product(), roaster, run, page, "test-1")
    session.commit()

    releases, packages = catalog_datasets(session)

    assert len(releases) == 1
    release = releases[0]
    assert release["coffee"] == "Finca El Paraiso Gesha"
    assert release["roaster"] == "Test Roaster"
    assert release["origin_country"] == "Colombia"
    assert release["varieties"] == ["Gesha"]
    assert release["base_process"] == "Natural"
    assert release["additional_processes"] == ["Co-ferment", "Thermal Shock"]
    assert release["altitude_midpoint_masl"] == 1900
    assert release["available"] is True
    assert release["price_per_250g"] == pytest.approx(28.00)
    assert release["has_origin"] is True
    assert release["has_variety"] is True
    assert release["has_process"] is True
    assert release["has_tasting_notes"] is True
    assert release["primary_flavors"] == ["Bergamot", "Peach", "Strawberry"]
    assert release["secondary_flavors"] == ["Honey"]
    assert release["flavors"] == ["Bergamot", "Honey", "Peach", "Strawberry"]
    assert release["has_complete_package"] is True
    assert len(packages) == 1
    small = packages[0]
    assert small["mass_grams"] == 250
    assert small["price_per_250g"] == pytest.approx(28.00)
    assert small["price_per_18g"] == pytest.approx(2.016)
    assert small["product_url"] == "https://test.example/products/gesha"


def test_catalog_datasets_use_latest_price_and_keep_sold_out_prices_separate(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    importer = CoffeeImporter(session)
    importer.import_product(product(), roaster, run, page, "test-1")
    importer.import_product(product(price="30.00", available=False), roaster, run, page, "test-1")
    session.commit()

    releases, packages = catalog_datasets(session)

    assert releases[0]["available"] is False
    assert releases[0]["price_per_250g"] is None
    small = next(row for row in packages if row["mass_grams"] == 250)
    assert small["price"] == 30.00
    assert small["available"] is False
    assert small["price_per_250g"] == 30.00


def test_catalog_datasets_preserve_missing_values_for_completeness_analysis(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    raw = product()
    raw.region = None
    raw.producer = None
    raw.altitude_min_masl = None
    raw.altitude_max_masl = None
    raw.variety_text = []
    raw.process_text = None
    raw.primary_flavor_text = []
    raw.secondary_flavor_text = []
    CoffeeImporter(session).import_product(raw, roaster, run, page, "test-1")
    session.commit()

    releases, _ = catalog_datasets(session)

    release = releases[0]
    assert release["varieties"] == []
    assert release["base_process"] is None
    assert release["altitude_midpoint_masl"] is None
    assert release["has_region"] is False
    assert release["has_producer"] is False
    assert release["has_variety"] is False
    assert release["has_process"] is False
    assert release["has_elevation"] is False
    assert release["has_tasting_notes"] is False
    assert release["has_complete_package"] is True
