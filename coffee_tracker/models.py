from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class Roaster(TimestampMixin, Base):
    __tablename__ = "roasters"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    website_url: Mapped[str] = mapped_column(Text)
    shop_platform: Mapped[str | None] = mapped_column(String(50))
    location_text: Mapped[str | None] = mapped_column(Text)
    is_local: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    releases: Mapped[list[CoffeeRelease]] = relationship(back_populates="roaster")


class Variety(Base):
    __tablename__ = "varieties"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)

    aliases: Mapped[list[VarietyAlias]] = relationship(
        back_populates="variety", cascade="all, delete-orphan"
    )


class VarietyAlias(Base):
    __tablename__ = "variety_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    variety_id: Mapped[int] = mapped_column(ForeignKey("varieties.id", ondelete="CASCADE"))
    alias: Mapped[str] = mapped_column(String(120), unique=True)

    variety: Mapped[Variety] = relationship(back_populates="aliases")


class Process(Base):
    __tablename__ = "processes"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    category: Mapped[str] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)

    aliases: Mapped[list[ProcessAlias]] = relationship(
        back_populates="process", cascade="all, delete-orphan"
    )

    __table_args__ = (CheckConstraint("category IN ('base', 'additional')"),)


class ProcessAlias(Base):
    __tablename__ = "process_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id", ondelete="CASCADE"))
    alias: Mapped[str] = mapped_column(String(160), unique=True)

    process: Mapped[Process] = relationship(back_populates="aliases")


class RoastLevel(Base):
    __tablename__ = "roast_levels"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(80), unique=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)


class CoffeeRelease(TimestampMixin, Base):
    __tablename__ = "coffee_releases"

    id: Mapped[int] = mapped_column(primary_key=True)
    roaster_id: Mapped[int] = mapped_column(ForeignKey("roasters.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(300))
    origin_country: Mapped[str | None] = mapped_column(String(120), index=True)
    region: Mapped[str | None] = mapped_column(String(300))
    producer_name: Mapped[str | None] = mapped_column(String(300))
    farm_or_station: Mapped[str | None] = mapped_column(String(300))
    altitude_min_masl: Mapped[int | None] = mapped_column(Integer)
    altitude_max_masl: Mapped[int | None] = mapped_column(Integer)
    base_process_id: Mapped[int | None] = mapped_column(ForeignKey("processes.id"))
    raw_process_text: Mapped[str | None] = mapped_column(Text)
    general_notes: Mapped[str | None] = mapped_column(Text)

    roaster: Mapped[Roaster] = relationship(back_populates="releases")
    base_process: Mapped[Process | None] = relationship(foreign_keys=[base_process_id])
    varieties: Mapped[list[Variety]] = relationship(
        secondary="coffee_release_varieties", backref="coffee_releases"
    )
    additional_processes: Mapped[list[Process]] = relationship(
        secondary="coffee_release_additional_processes", backref="coffee_releases"
    )
    listings: Mapped[list[ProductListing]] = relationship(back_populates="coffee_release")

    __table_args__ = (
        UniqueConstraint("roaster_id", "name", name="uq_coffee_release_roaster_name"),
        CheckConstraint(
            "altitude_min_masl IS NULL OR altitude_min_masl >= 0",
            name="ck_altitude_min_nonnegative",
        ),
        CheckConstraint(
            "altitude_max_masl IS NULL OR altitude_max_masl >= altitude_min_masl",
            name="ck_altitude_range",
        ),
    )


class CoffeeReleaseVariety(Base):
    __tablename__ = "coffee_release_varieties"

    coffee_release_id: Mapped[int] = mapped_column(
        ForeignKey("coffee_releases.id", ondelete="CASCADE"), primary_key=True
    )
    variety_id: Mapped[int] = mapped_column(
        ForeignKey("varieties.id", ondelete="CASCADE"), primary_key=True
    )


class CoffeeReleaseAdditionalProcess(Base):
    __tablename__ = "coffee_release_additional_processes"

    coffee_release_id: Mapped[int] = mapped_column(
        ForeignKey("coffee_releases.id", ondelete="CASCADE"), primary_key=True
    )
    process_id: Mapped[int] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True
    )


class ProductListing(TimestampMixin, Base):
    __tablename__ = "product_listings"

    id: Mapped[int] = mapped_column(primary_key=True)
    coffee_release_id: Mapped[int] = mapped_column(
        ForeignKey("coffee_releases.id", ondelete="CASCADE")
    )
    roaster_id: Mapped[int] = mapped_column(ForeignKey("roasters.id", ondelete="CASCADE"))
    product_url: Mapped[str] = mapped_column(Text)
    external_product_id: Mapped[str | None] = mapped_column(String(200))
    raw_title: Mapped[str] = mapped_column(String(400))
    roast_level_id: Mapped[int | None] = mapped_column(ForeignKey("roast_levels.id"))
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    coffee_release: Mapped[CoffeeRelease] = relationship(back_populates="listings")
    roaster: Mapped[Roaster] = relationship()
    roast_level: Mapped[RoastLevel | None] = relationship()
    package_options: Mapped[list[PackageOption]] = relationship(
        back_populates="product_listing", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("roaster_id", "product_url", name="uq_listing_roaster_url"),
        CheckConstraint("status IN ('active', 'unavailable', 'discontinued', 'unknown')"),
    )


class ExcludedProduct(TimestampMixin, Base):
    __tablename__ = "excluded_products"

    id: Mapped[int] = mapped_column(primary_key=True)
    roaster_id: Mapped[int] = mapped_column(ForeignKey("roasters.id", ondelete="CASCADE"))
    product_url: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)

    roaster: Mapped[Roaster] = relationship()

    __table_args__ = (
        UniqueConstraint("roaster_id", "product_url", name="uq_excluded_product_roaster_url"),
    )


class PackageOption(Base):
    __tablename__ = "package_options"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_listing_id: Mapped[int] = mapped_column(
        ForeignKey("product_listings.id", ondelete="CASCADE")
    )
    external_variant_id: Mapped[str | None] = mapped_column(String(200))
    variant_key: Mapped[str] = mapped_column(String(300))
    variant_name: Mapped[str] = mapped_column(String(200))
    mass_grams: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    grind_option: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    product_listing: Mapped[ProductListing] = relationship(back_populates="package_options")

    __table_args__ = (
        UniqueConstraint("product_listing_id", "variant_key", name="uq_package_listing_key"),
        CheckConstraint("mass_grams IS NULL OR mass_grams > 0"),
    )


class ScrapeRun(Base):
    __tablename__ = "scrape_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    roaster_id: Mapped[int] = mapped_column(ForeignKey("roasters.id", ondelete="CASCADE"))
    scraper_version: Mapped[str] = mapped_column(String(100), default="1")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), default="running", index=True)
    products_discovered: Mapped[int] = mapped_column(Integer, default=0)
    products_skipped: Mapped[int] = mapped_column(Integer, default=0)
    products_succeeded: Mapped[int] = mapped_column(Integer, default=0)
    products_failed: Mapped[int] = mapped_column(Integer, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text)


class RawPage(Base):
    __tablename__ = "raw_pages"

    id: Mapped[int] = mapped_column(primary_key=True)
    scrape_run_id: Mapped[int] = mapped_column(ForeignKey("scrape_runs.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(Text)
    http_status: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    html_storage_path: Mapped[str | None] = mapped_column(Text)
    structured_data_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExtractionRecord(Base):
    __tablename__ = "extraction_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    raw_page_id: Mapped[int] = mapped_column(ForeignKey("raw_pages.id", ondelete="CASCADE"))
    product_listing_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL")
    )
    parser_version: Mapped[str] = mapped_column(String(100))
    extracted_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    validation_status: Mapped[str] = mapped_column(String(30))
    validation_errors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String(30), default="unreviewed", index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product_listing: Mapped[ProductListing | None] = relationship()
    raw_page: Mapped[RawPage] = relationship()


class PriceObservation(Base):
    __tablename__ = "price_observations"

    id: Mapped[int] = mapped_column(primary_key=True)
    package_option_id: Mapped[int] = mapped_column(
        ForeignKey("package_options.id", ondelete="CASCADE")
    )
    scrape_run_id: Mapped[int] = mapped_column(ForeignKey("scrape_runs.id", ondelete="CASCADE"))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    compare_at_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )

    __table_args__ = (
        CheckConstraint("price >= 0"),
        Index("ix_price_option_observed", "package_option_id", "observed_at"),
    )


class FlavorNote(Base):
    __tablename__ = "flavor_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(160), unique=True)
    category: Mapped[str | None] = mapped_column(String(80))

    aliases: Mapped[list[FlavorNoteAlias]] = relationship(
        back_populates="flavor_note", cascade="all, delete-orphan"
    )


class FlavorNoteAlias(Base):
    __tablename__ = "flavor_note_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    flavor_note_id: Mapped[int] = mapped_column(ForeignKey("flavor_notes.id", ondelete="CASCADE"))
    alias: Mapped[str] = mapped_column(String(160), unique=True)

    flavor_note: Mapped[FlavorNote] = relationship(back_populates="aliases")


class ListingFlavorNote(Base):
    __tablename__ = "listing_flavor_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_listing_id: Mapped[int] = mapped_column(
        ForeignKey("product_listings.id", ondelete="CASCADE")
    )
    flavor_note_id: Mapped[int] = mapped_column(ForeignKey("flavor_notes.id", ondelete="CASCADE"))
    note_role: Mapped[str] = mapped_column(String(20))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    raw_text: Mapped[str | None] = mapped_column(Text)

    flavor_note: Mapped[FlavorNote] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "product_listing_id", "flavor_note_id", "note_role", name="uq_listing_note_role"
        ),
        CheckConstraint("note_role IN ('primary', 'secondary')"),
    )
