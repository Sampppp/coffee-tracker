"""Add double fermentation to the controlled process vocabulary.

Revision ID: 3f28f6d91a10
Revises: 7c9a3d1f2b44
"""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from alembic import op
from coffee_tracker.seeds import seed_database

revision: str = "3f28f6d91a10"
down_revision: str | None = "7c9a3d1f2b44"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    seed_database(Session(bind=op.get_bind()))


def downgrade() -> None:
    op.execute(
        "DELETE FROM coffee_release_additional_processes WHERE process_id IN "
        "(SELECT id FROM processes WHERE slug = 'double-fermentation')"
    )
    op.execute(
        "DELETE FROM process_aliases WHERE process_id IN "
        "(SELECT id FROM processes WHERE slug = 'double-fermentation')"
    )
    op.execute("DELETE FROM processes WHERE slug = 'double-fermentation'")
