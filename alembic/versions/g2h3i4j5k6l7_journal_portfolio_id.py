"""Add optional portfolio_id to journal_entries for decision timeline filters.

Revision ID: g2h3i4j5k6l7
Revises: f1a2b3c4d5e6
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "g2h3i4j5k6l7"
down_revision: str | None = "f1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "journal_entries",
        sa.Column("portfolio_id", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("journal_entries", "portfolio_id")
