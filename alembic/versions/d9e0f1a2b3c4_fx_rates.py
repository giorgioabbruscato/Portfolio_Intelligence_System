"""Create fx_rates table for multi-currency Analytics.

Revision ID: d9e0f1a2b3c4
Revises: c8d9e0f1a2b3
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d9e0f1a2b3c4"
down_revision: str | None = "c8d9e0f1a2b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fx_rates",
        sa.Column("time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("from_currency", sa.String(length=8), nullable=False),
        sa.Column("to_currency", sa.String(length=8), nullable=False),
        sa.Column("rate", sa.Numeric(18, 8), nullable=False),
        sa.PrimaryKeyConstraint(
            "time",
            "from_currency",
            "to_currency",
            name="pk_fx_rates",
        ),
        sa.UniqueConstraint(
            "time",
            "from_currency",
            "to_currency",
            name="uq_fx_rates_time_pair",
        ),
    )


def downgrade() -> None:
    op.drop_table("fx_rates")
