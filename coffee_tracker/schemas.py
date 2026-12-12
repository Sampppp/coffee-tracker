from __future__ import annotations

from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ExtractionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RawPackageOption(ExtractionModel):
    name: str = Field(min_length=1, max_length=200)
    external_variant_id: str | None = None
    mass_grams: int | None = Field(default=None, gt=0)
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    compare_at_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    currency: str = "USD"
    available: bool = True
    grind_option: str | None = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        value = value.upper()
        if len(value) != 3 or not value.isalpha():
            raise ValueError("currency must be a three-letter ISO 4217 code")
        return value


class RawCoffeeProduct(ExtractionModel):
    name: str = Field(min_length=1, max_length=300)
    product_url: str = Field(min_length=1)
    external_product_id: str | None = None
    country: str | None = None
    region: str | None = None
    producer: str | None = None
    farm_or_station: str | None = None
    altitude_min_masl: int | None = Field(default=None, ge=0)
    altitude_max_masl: int | None = Field(default=None, ge=0)
    variety_text: list[str] = Field(default_factory=list)
    process_text: str | None = None
    roast_level_text: str | None = None
    package_options: list[RawPackageOption] = Field(default_factory=list)
    primary_flavor_text: list[str] = Field(default_factory=list)
    secondary_flavor_text: list[str] = Field(default_factory=list)
    general_notes: str | None = None
    review_issues: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("product_url")
    @classmethod
    def validate_product_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("product_url must be an absolute HTTP(S) URL")
        return value

    @field_validator("variety_text", "primary_flavor_text", "secondary_flavor_text", mode="before")
    @classmethod
    def split_text_lists(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @model_validator(mode="after")
    def validate_altitude_range(self) -> RawCoffeeProduct:
        if (
            self.altitude_min_masl is not None
            and self.altitude_max_masl is not None
            and self.altitude_max_masl < self.altitude_min_masl
        ):
            raise ValueError("altitude_max_masl must be greater than altitude_min_masl")
        return self

    def completeness_issues(self) -> list[dict[str, Any]]:
        issues = list(self.review_issues)
        for field in ("country", "variety_text", "process_text"):
            if not getattr(self, field):
                issues.append({"field": field, "message": "Missing analytics-required field"})
        complete_packages = [
            p for p in self.package_options if p.mass_grams and p.price is not None
        ]
        if not complete_packages:
            issues.append(
                {"field": "package_options", "message": "No package has both mass and price"}
            )
        return issues
