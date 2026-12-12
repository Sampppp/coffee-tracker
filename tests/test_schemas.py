from decimal import Decimal

import pytest
from pydantic import ValidationError

from coffee_tracker.schemas import RawCoffeeProduct


def test_product_accepts_comma_separated_notes_and_varieties():
    product = RawCoffeeProduct(
        name="Finca El Paraiso Gesha",
        product_url="https://shop.example/products/gesha",
        variety_text="Gesha, Pink Bourbon",
        primary_flavor_text="Peach, Strawberry",
        package_options=[{"name": "250g", "mass_grams": 250, "price": "28.00"}],
    )
    assert product.variety_text == ["Gesha", "Pink Bourbon"]
    assert product.primary_flavor_text == ["Peach", "Strawberry"]
    assert product.package_options[0].price == Decimal("28.00")
    assert product.completeness_issues()


def test_product_rejects_invalid_altitude_range_and_relative_url():
    with pytest.raises(ValidationError):
        RawCoffeeProduct(
            name="Bad altitude",
            product_url="/products/bad",
            altitude_min_masl=2000,
            altitude_max_masl=1800,
        )


def test_unknown_package_is_retained_but_flagged_incomplete():
    product = RawCoffeeProduct(
        name="Unknown size",
        product_url="https://shop.example/products/unknown",
        package_options=[{"name": "Default Title"}],
    )
    assert product.package_options[0].price is None
    assert any(issue["field"] == "package_options" for issue in product.completeness_issues())
