"""Add extended analytics columns on metrics_snapshot.

Revision ID: c8d9e0f1a2b3
Revises: b7c8d9e0f1a2
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c8d9e0f1a2b3"
down_revision: str | None = "b7c8d9e0f1a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("metrics_snapshot", sa.Column("hhi", sa.Float(), nullable=True))
    op.add_column("metrics_snapshot", sa.Column("beta", sa.Float(), nullable=True))
    op.add_column(
        "metrics_snapshot",
        sa.Column(
            "extended_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("metrics_snapshot", "extended_json")
    op.drop_column("metrics_snapshot", "beta")
    op.drop_column("metrics_snapshot", "hhi")
