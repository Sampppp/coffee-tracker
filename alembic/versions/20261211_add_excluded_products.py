"""Persist manually removed listings so future scrapes do not re-import them.

Revision ID: 62f6b48de91c
Revises: 3f28f6d91a10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "62f6b48de91c"
down_revision: str | None = "3f28f6d91a10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "excluded_products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("roaster_id", sa.Integer(), nullable=False),
        sa.Column("product_url", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["roaster_id"], ["roasters.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("roaster_id", "product_url", name="uq_excluded_product_roaster_url"),
    )


def downgrade() -> None:
    op.drop_table("excluded_products")
