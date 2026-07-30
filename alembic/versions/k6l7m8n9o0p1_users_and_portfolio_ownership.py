"""Create users table and portfolios.owner_user_id for multi-user ownership.

Revision ID: k6l7m8n9o0p1
Revises: j5k6l7m8n9o0
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "k6l7m8n9o0p1"
down_revision: str | None = "j5k6l7m8n9o0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("api_key_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.UniqueConstraint("api_key_hash", name="uq_users_api_key_hash"),
    )

    op.add_column(
        "portfolios",
        sa.Column("owner_user_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_portfolios_owner_user_id",
        "portfolios",
        ["owner_user_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_portfolios_owner_user_id",
        "portfolios",
        "users",
        ["owner_user_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_portfolios_owner_user_id",
        "portfolios",
        type_="foreignkey",
    )
    op.drop_index("ix_portfolios_owner_user_id", table_name="portfolios")
    op.drop_column("portfolios", "owner_user_id")
    op.drop_table("users")
