"""Create fundamentals_snapshots table for Market PE/sector persistence.

Revision ID: i4j5k6l7m8n9
Revises: h3i4j5k6l7m8
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "i4j5k6l7m8n9"
down_revision: str | None = "h3i4j5k6l7m8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fundamentals_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("pe_ratio", sa.Float(), nullable=True),
        sa.Column("sector", sa.String(length=64), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_fundamentals_snapshots"),
        sa.UniqueConstraint("ticker", name="uq_fundamentals_snapshots_ticker"),
    )
    op.create_index(
        "ix_fundamentals_snapshots_ticker",
        "fundamentals_snapshots",
        ["ticker"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_fundamentals_snapshots_ticker",
        table_name="fundamentals_snapshots",
    )
    op.drop_table("fundamentals_snapshots")
