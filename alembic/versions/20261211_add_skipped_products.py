"""Track deliberately skipped products separately from scraper failures.

Revision ID: 7c9a3d1f2b44
Revises: e95dbbcce7af
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7c9a3d1f2b44"
down_revision: str | None = "e95dbbcce7af"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scrape_runs",
        sa.Column("products_skipped", sa.Integer(), nullable=False, server_default="0"),
    )
    op.alter_column("scrape_runs", "products_skipped", server_default=None)


def downgrade() -> None:
    op.drop_column("scrape_runs", "products_skipped")
