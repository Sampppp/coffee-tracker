"""Consolidate clear variety synonyms and keep only smallest retail packages.

Revision ID: 0f6f73c2a948
Revises: 62f6b48de91c
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.orm import Session

from alembic import op
from coffee_tracker.seeds import seed_database

revision: str = "0f6f73c2a948"
down_revision: str | None = "62f6b48de91c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VARIETY_MERGES = {
    "Arabica Heirloom": "Heirloom",
    "Heirloom Ethiopia": "Heirloom",
    "Bourbom": "Bourbon",
    "Cattimor": "Catimor",
    "Catui": "Catuai",
    "Timtim": "Tim Tim",
    "JARC 74110": "74110",
    "JARC 74112": "74112",
    "Indigenous Ethiopian landraces": "Ethiopian Landrace",
    "Local Landrace Varietals": "Ethiopian Landrace",
}
UNUSED_LABELS = ("Altitude:", "Ethiopian Heirloom (74112", "Red", "Yellow Castillo")


def upgrade() -> None:
    bind = op.get_bind()
    seed_database(Session(bind=bind))
    for source_name, target_name in VARIETY_MERGES.items():
        source_id = bind.execute(
            sa.text("SELECT id FROM varieties WHERE canonical_name = :name"),
            {"name": source_name},
        ).scalar()
        target_id = bind.execute(
            sa.text("SELECT id FROM varieties WHERE canonical_name = :name"),
            {"name": target_name},
        ).scalar()
        if source_id is None:
            continue
        if target_id is None:
            raise RuntimeError(f"Missing canonical variety {target_name!r}")
        bind.execute(
            sa.text(
                """
                INSERT INTO coffee_release_varieties (coffee_release_id, variety_id)
                SELECT coffee_release_id, :target_id
                FROM coffee_release_varieties
                WHERE variety_id = :source_id
                ON CONFLICT DO NOTHING
                """
            ),
            {"source_id": source_id, "target_id": target_id},
        )
        bind.execute(
            sa.text("DELETE FROM coffee_release_varieties WHERE variety_id = :source_id"),
            {"source_id": source_id},
        )
        bind.execute(
            sa.text(
                """
                INSERT INTO variety_aliases (variety_id, alias)
                SELECT :target_id, CAST(:alias AS VARCHAR(120))
                WHERE NOT EXISTS (SELECT 1 FROM variety_aliases WHERE alias = :alias)
                """
            ),
            {"target_id": target_id, "alias": source_name},
        )
        bind.execute(
            sa.text(
                """
                UPDATE variety_aliases
                SET variety_id = :target_id
                WHERE variety_id = :source_id
                  AND alias NOT IN (
                      SELECT alias FROM variety_aliases WHERE variety_id = :target_id
                  )
                """
            ),
            {"source_id": source_id, "target_id": target_id},
        )
        bind.execute(
            sa.text("DELETE FROM variety_aliases WHERE variety_id = :source_id"),
            {"source_id": source_id},
        )
        bind.execute(
            sa.text("DELETE FROM varieties WHERE id = :source_id"), {"source_id": source_id}
        )
    bind.execute(
        sa.text("DELETE FROM varieties WHERE canonical_name = ANY(:names)"),
        {"names": list(UNUSED_LABELS)},
    )
    bind.execute(
        sa.text(
            """
            DELETE FROM package_options
            WHERE EXISTS (
                SELECT 1
                FROM package_options smaller
                WHERE smaller.product_listing_id = package_options.product_listing_id
                  AND smaller.mass_grams IS NOT NULL
                  AND (
                      package_options.mass_grams IS NULL
                      OR package_options.mass_grams > smaller.mass_grams
                  )
            )
            """
        )
    )


def downgrade() -> None:
    """Deleted package history and merged labels cannot be reconstructed automatically."""
