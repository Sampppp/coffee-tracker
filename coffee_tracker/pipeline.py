from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from coffee_tracker.models import (
    CoffeeRelease,
    ExtractionRecord,
    FlavorNote,
    FlavorNoteAlias,
    ListingFlavorNote,
    PackageOption,
    PriceObservation,
    Process,
    ProcessAlias,
    ProductListing,
    RawPage,
    Roaster,
    RoastLevel,
    ScrapeRun,
    Variety,
    VarietyAlias,
)
from coffee_tracker.normalize import (
    canonicalize_url,
    clean_text,
    normalized_key,
    slugify,
    variant_key,
)
from coffee_tracker.schemas import RawCoffeeProduct, RawPackageOption


def _smallest_retail_packages(packages: list[RawPackageOption]) -> list[RawPackageOption]:
    """Keep all grind options at the smallest stated mass, or unknown-mass options only."""
    masses = [package.mass_grams for package in packages if package.mass_grams is not None]
    if not masses:
        return packages
    smallest = min(masses)
    return [package for package in packages if package.mass_grams == smallest]


class CoffeeImporter:
    def __init__(self, session: Session) -> None:
        self.session = session

    def import_product(
        self,
        raw: RawCoffeeProduct,
        roaster: Roaster,
        scrape_run: ScrapeRun,
        raw_page: RawPage,
        parser_version: str,
    ) -> ProductListing:
        name = clean_text(raw.name)
        assert name is not None  # Guaranteed by Pydantic.
        release = self.session.scalar(
            select(CoffeeRelease).where(
                CoffeeRelease.roaster_id == roaster.id, CoffeeRelease.name == name
            )
        )
        if release is None:
            release = CoffeeRelease(roaster_id=roaster.id, name=name)
            self.session.add(release)
            self.session.flush()

        self._update_release(release, raw)
        url = canonicalize_url(raw.product_url)
        listing = self.session.scalar(
            select(ProductListing).where(
                ProductListing.roaster_id == roaster.id, ProductListing.product_url == url
            )
        )
        if listing is None:
            listing = ProductListing(
                coffee_release_id=release.id,
                roaster_id=roaster.id,
                product_url=url,
                raw_title=name,
            )
            self.session.add(listing)
            self.session.flush()
        listing.coffee_release_id = release.id
        listing.raw_title = name
        listing.external_product_id = raw.external_product_id or listing.external_product_id
        roast_level = self._roast_level(raw.roast_level_text)
        if roast_level is not None:
            listing.roast_level = roast_level
        listing.last_seen_at = datetime.now(UTC)

        retail_packages = _smallest_retail_packages(raw.package_options)
        self._prune_larger_packages(listing, retail_packages)
        for package in retail_packages:
            self._upsert_package(listing, package, scrape_run)
        listing.status = (
            "active" if any(package.available for package in retail_packages) else "unavailable"
        )
        self._update_flavors(listing, raw)
        issues = raw.completeness_issues()
        self.session.add(
            ExtractionRecord(
                raw_page_id=raw_page.id,
                product_listing_id=listing.id,
                parser_version=parser_version,
                extracted_json=raw.model_dump(mode="json"),
                validation_status="needs_review" if issues else "valid",
                validation_errors=issues,
                review_status="unreviewed",
            )
        )
        self.session.flush()
        return listing

    def record_failure(
        self,
        raw_page: RawPage,
        parser_version: str,
        extracted: dict,
        errors: list[dict],
        validation_status: str = "invalid",
    ) -> None:
        self.session.add(
            ExtractionRecord(
                raw_page_id=raw_page.id,
                parser_version=parser_version,
                extracted_json=extracted,
                validation_status=validation_status,
                validation_errors=errors,
                review_status="rejected" if validation_status == "skipped" else "unreviewed",
            )
        )
        self.session.flush()

    def _update_release(self, release: CoffeeRelease, raw: RawCoffeeProduct) -> None:
        simple_fields = {
            "origin_country": raw.country,
            "region": raw.region,
            "producer_name": raw.producer,
            "farm_or_station": raw.farm_or_station,
            "altitude_min_masl": raw.altitude_min_masl,
            "altitude_max_masl": raw.altitude_max_masl,
            "general_notes": raw.general_notes,
        }
        for field, value in simple_fields.items():
            cleaned = clean_text(value) if isinstance(value, str) else value
            if cleaned is not None:
                setattr(release, field, cleaned)
        if raw.process_text:
            release.raw_process_text = clean_text(raw.process_text)
            base, additional = self._processes(raw.process_text)
            if base is not None:
                release.base_process = base
            if additional:
                release.additional_processes = additional
        if raw.variety_text:
            release.varieties = [
                self.get_or_create_variety(value)
                for value in dict.fromkeys(raw.variety_text)
                if clean_text(value)
            ]

    def _processes(self, text: str) -> tuple[Process | None, list[Process]]:
        normalized = normalized_key(text)
        processes = list(self.session.scalars(select(Process)))
        matches: list[tuple[int, Process]] = []
        for process in processes:
            aliases = self.session.scalars(
                select(ProcessAlias.alias).where(ProcessAlias.process_id == process.id)
            ).all()
            candidates = [process.canonical_name, *aliases]
            for alias in candidates:
                key = normalized_key(alias)
                match = re.search(rf"(?:^|\s){re.escape(key)}(?:$|\s)", normalized)
                if match:
                    matches.append((match.start(), process))
                    break
        base_matches = sorted(
            (match for match in matches if match[1].category == "base"), key=lambda item: item[0]
        )
        additional = list(
            dict.fromkeys(
                process
                for _, process in sorted(matches, key=lambda item: item[0])
                if process.category == "additional"
            )
        )
        return (base_matches[0][1] if base_matches else None), additional

    def get_or_create_variety(self, text: str) -> Variety:
        key = normalized_key(text)
        varieties = list(self.session.scalars(select(Variety)))
        for variety in varieties:
            aliases = self.session.scalars(
                select(VarietyAlias.alias).where(VarietyAlias.variety_id == variety.id)
            ).all()
            if key in {
                normalized_key(variety.canonical_name),
                *(normalized_key(a) for a in aliases),
            }:
                return variety
        name = clean_text(text)
        assert name is not None
        variety = Variety(canonical_name=name, slug=self._unique_variety_slug(name))
        self.session.add(variety)
        self.session.flush()
        return variety

    def _unique_variety_slug(self, name: str) -> str:
        base = slugify(name) or "unknown"
        candidate = base
        suffix = 2
        while self.session.scalar(select(Variety).where(Variety.slug == candidate)):
            candidate = f"{base}-{suffix}"
            suffix += 1
        return candidate

    def _roast_level(self, text: str | None) -> RoastLevel | None:
        if not text:
            return None
        key = normalized_key(text)
        levels = list(self.session.scalars(select(RoastLevel)))
        return next(
            (level for level in levels if normalized_key(level.canonical_name) == key), None
        )

    def _prune_larger_packages(
        self, listing: ProductListing, retail_packages: list[RawPackageOption]
    ) -> None:
        masses = [package.mass_grams for package in retail_packages if package.mass_grams]
        if not masses:
            return
        smallest = min(masses)
        for package in list(listing.package_options):
            if package.mass_grams is None or package.mass_grams > smallest:
                self.session.delete(package)
        self.session.flush()

    def _upsert_package(
        self, listing: ProductListing, raw: RawPackageOption, scrape_run: ScrapeRun
    ) -> None:
        key = variant_key(raw.external_variant_id, raw.name, raw.mass_grams, raw.grind_option)
        package = self.session.scalar(
            select(PackageOption).where(
                PackageOption.product_listing_id == listing.id, PackageOption.variant_key == key
            )
        )
        if package is None:
            package = PackageOption(
                product_listing_id=listing.id, variant_key=key, variant_name=raw.name
            )
            self.session.add(package)
            self.session.flush()
        package.external_variant_id = raw.external_variant_id or package.external_variant_id
        package.variant_name = raw.name
        package.mass_grams = raw.mass_grams or package.mass_grams
        package.currency = raw.currency
        package.grind_option = raw.grind_option
        package.is_active = True
        if raw.price is None:
            return

        latest = self.session.scalar(
            select(PriceObservation)
            .where(PriceObservation.package_option_id == package.id)
            .order_by(PriceObservation.observed_at.desc(), PriceObservation.id.desc())
            .limit(1)
        )
        unchanged = (
            latest is not None
            and Decimal(latest.price) == raw.price
            and latest.compare_at_price == raw.compare_at_price
            and latest.is_available == raw.available
        )
        if not unchanged:
            self.session.add(
                PriceObservation(
                    package_option_id=package.id,
                    scrape_run_id=scrape_run.id,
                    price=raw.price,
                    compare_at_price=raw.compare_at_price,
                    is_available=raw.available,
                )
            )
        self.session.flush()

    def _update_flavors(self, listing: ProductListing, raw: RawCoffeeProduct) -> None:
        values = [
            *(("primary", index, value) for index, value in enumerate(raw.primary_flavor_text)),
            *(("secondary", index, value) for index, value in enumerate(raw.secondary_flavor_text)),
        ]
        if not values:
            return
        self.session.query(ListingFlavorNote).filter(
            ListingFlavorNote.product_listing_id == listing.id
        ).delete()
        for role, index, text in values:
            note = self._flavor_note(text)
            self.session.add(
                ListingFlavorNote(
                    product_listing_id=listing.id,
                    flavor_note_id=note.id,
                    note_role=role,
                    display_order=index,
                    raw_text=text,
                )
            )

    def _flavor_note(self, text: str) -> FlavorNote:
        key = normalized_key(text)
        notes = list(self.session.scalars(select(FlavorNote)))
        for note in notes:
            aliases = self.session.scalars(
                select(FlavorNoteAlias.alias).where(FlavorNoteAlias.flavor_note_id == note.id)
            ).all()
            if key in {normalized_key(note.canonical_name), *(normalized_key(a) for a in aliases)}:
                return note
        name = clean_text(text)
        assert name is not None
        note = FlavorNote(canonical_name=name)
        self.session.add(note)
        self.session.flush()
        return note
