"""Create portfolios table, seed default, FK holdings/metrics.

Revision ID: b7c8d9e0f1a2
Revises: a1b2c3d4e5f6
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c8d9e0f1a2"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_PORTFOLIO_ID = "default"
DEFAULT_PORTFOLIO_NAME = "Default"
DEFAULT_BASE_CURRENCY = "EUR"
FK_HOLDINGS_PORTFOLIO = "fk_holdings_portfolio_id"
FK_METRICS_PORTFOLIO = "fk_metrics_snapshot_portfolio_id"


def upgrade() -> None:
    op.create_table(
        "portfolios",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("base_currency", sa.String(length=8), nullable=False),
        sa.Column(
            "cash_balance",
            sa.Numeric(18, 6),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    portfolios = sa.table(
        "portfolios",
        sa.column("id", sa.String),
        sa.column("name", sa.String),
        sa.column("base_currency", sa.String),
        sa.column("cash_balance", sa.Numeric),
    )
    op.bulk_insert(
        portfolios,
        [
            {
                "id": DEFAULT_PORTFOLIO_ID,
                "name": DEFAULT_PORTFOLIO_NAME,
                "base_currency": DEFAULT_BASE_CURRENCY,
                "cash_balance": 0,
            }
        ],
    )

    # Ensure any pre-existing portfolio_id strings have a parent row before FKs.
    op.execute(
        """
        INSERT INTO portfolios (id, name, base_currency, cash_balance)
        SELECT DISTINCT src.portfolio_id, src.portfolio_id, 'EUR', 0
        FROM (
            SELECT portfolio_id FROM holdings
            UNION
            SELECT portfolio_id FROM metrics_snapshot
        ) AS src
        WHERE src.portfolio_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM portfolios p WHERE p.id = src.portfolio_id
          )
        """
    )

    op.create_foreign_key(
        FK_HOLDINGS_PORTFOLIO,
        "holdings",
        "portfolios",
        ["portfolio_id"],
        ["id"],
    )
    op.create_foreign_key(
        FK_METRICS_PORTFOLIO,
        "metrics_snapshot",
        "portfolios",
        ["portfolio_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(FK_METRICS_PORTFOLIO, "metrics_snapshot", type_="foreignkey")
    op.drop_constraint(FK_HOLDINGS_PORTFOLIO, "holdings", type_="foreignkey")
    op.drop_table("portfolios")
