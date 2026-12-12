from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coffee_tracker.models import (
    CoffeeRelease,
    ExtractionRecord,
    PackageOption,
    PriceObservation,
    ProductListing,
    RawPage,
    Roaster,
    RoastLevel,
)
from coffee_tracker.pipeline import CoffeeImporter
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption


def product(price: str = "28.00", available: bool = True) -> RawCoffeeProduct:
    return RawCoffeeProduct(
        name="Finca El Paraiso Gesha",
        product_url="https://test.example/products/gesha/?utm_source=newsletter",
        external_product_id="product-1",
        country="Colombia",
        region="Cauca (Piendamó)",
        producer="Diego Bermudez",
        altitude_min_masl=1850,
        altitude_max_masl=1950,
        variety_text=["Geisha"],
        process_text="Natural with thermal shock and co-fermented",
        roast_level_text="Light",
        primary_flavor_text=["Peach", "Strawberry", "Bergamot"],
        secondary_flavor_text=["Honey"],
        package_options=[
            {
                "name": "250g",
                "external_variant_id": "variant-250",
                "mass_grams": 250,
                "price": price,
                "available": available,
            },
            {
                "name": "1kg",
                "external_variant_id": "variant-1000",
                "mass_grams": 1000,
                "price": "90.00",
                "available": available,
            },
        ],
    )


def test_import_normalizes_aliases_processes_packages_and_flavors(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    listing = CoffeeImporter(session).import_product(product(), roaster, run, page, "test-1")
    session.commit()

    release = session.scalar(select(CoffeeRelease))
    assert release.origin_country == "Colombia"
    assert release.base_process.slug == "natural"
    assert {process.slug for process in release.additional_processes} == {
        "thermal-shock",
        "co-ferment",
    }
    assert [variety.slug for variety in release.varieties] == ["gesha"]
    assert listing.product_url == "https://test.example/products/gesha"
    assert listing.roast_level.slug == "light"
    assert session.scalar(select(func.count(PackageOption.id))) == 1
    assert session.scalar(select(func.count(PriceObservation.id))) == 1
    extraction = session.scalar(select(ExtractionRecord))
    assert extraction.validation_status == "valid"


def test_import_keeps_all_grinds_at_smallest_mass_but_removes_larger_bags(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    raw = product()
    raw.package_options.append(
        RawPackageOption(
            name="250g ground",
            external_variant_id="variant-250-ground",
            mass_grams=250,
            price="28.00",
            grind_option="Ground",
        )
    )

    CoffeeImporter(session).import_product(raw, roaster, run, page, "test-1")

    packages = session.scalars(select(PackageOption)).all()
    assert len(packages) == 2
    assert {package.mass_grams for package in packages} == {250}
    assert {package.external_variant_id for package in packages} == {
        "variant-250",
        "variant-250-ground",
    }


def test_reimport_prunes_an_old_larger_package_when_smaller_size_exists(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    importer = CoffeeImporter(session)
    raw = product()
    raw.package_options = [raw.package_options[0]]
    listing = importer.import_product(raw, roaster, run, page, "test-1")
    listing.package_options.append(
        PackageOption(
            external_variant_id="old-large",
            variant_key="external:old-large",
            variant_name="Old large bag",
            mass_grams=5000,
        )
    )
    session.flush()

    importer.import_product(raw, roaster, run, page, "test-1")

    packages = session.scalars(select(PackageOption)).all()
    assert len(packages) == 1
    assert packages[0].external_variant_id == "variant-250"


def test_later_null_extracts_do_not_clear_manual_package_mass_or_roast(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    importer = CoffeeImporter(session)
    listing = importer.import_product(product(), roaster, run, page, "test-1")
    package = session.scalar(
        select(PackageOption).where(PackageOption.external_variant_id == "variant-250")
    )
    package.mass_grams = 255
    listing.roast_level = session.scalar(select(RoastLevel).where(RoastLevel.slug == "medium"))
    raw = product()
    raw.roast_level_text = None
    raw.package_options[0].mass_grams = None
    raw.package_options = [raw.package_options[0]]

    importer.import_product(raw, roaster, run, page, "test-1")

    assert package.mass_grams == 255
    assert listing.roast_level.slug == "medium"


def test_reimport_deduplicates_and_only_records_changed_price(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    importer = CoffeeImporter(session)
    first = importer.import_product(product(), roaster, run, page, "test-1")
    second = importer.import_product(product(), roaster, run, page, "test-1")
    assert first.id == second.id
    assert session.scalar(select(func.count(CoffeeRelease.id))) == 1
    assert session.scalar(select(func.count(ProductListing.id))) == 1
    assert session.scalar(select(func.count(PriceObservation.id))) == 1

    next_page = RawPage(scrape_run_id=run.id, url=page.url)
    session.add(next_page)
    session.flush()
    importer.import_product(product(price="30.00"), roaster, run, next_page, "test-1")
    assert session.scalar(select(func.count(PriceObservation.id))) == 2
    package = session.scalar(
        select(PackageOption).where(PackageOption.external_variant_id == "variant-250")
    )
    latest = session.scalar(
        select(PriceObservation)
        .where(PriceObservation.package_option_id == package.id)
        .order_by(PriceObservation.id.desc())
    )
    assert latest.price == Decimal("30.00")
    assert (latest.price / package.mass_grams) * 18 == Decimal("2.16")


def test_unavailable_product_does_not_create_fake_zero_price(
    session: Session, roaster: Roaster, scrape_context
):
    run, page = scrape_context
    raw = product(available=False)
    raw.package_options[0].price = None
    listing = CoffeeImporter(session).import_product(raw, roaster, run, page, "test-1")
    assert listing.status == "unavailable"
    assert session.scalar(select(func.count(PriceObservation.id))) == 0
