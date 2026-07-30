"""Verifica §10: alembic upgrade head; legacy holdings rows get portfolio_id."""

import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

from pis.db.engine import create_db_engine

ROOT = Path(__file__).resolve().parents[1]
INITIAL_REVISION = "228b8ac863df"
DEFAULT_PORTFOLIO_ID = "default"


def _drop_app_schema(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alert_events CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS alert_rules CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS holdings CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS market_prices CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS fx_rates CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS journal_entries CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS metrics_snapshot CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS portfolios CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS audit_log CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS news_items CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS fundamentals_snapshots CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS alembic_version CASCADE"))


def _alembic(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.mark.integration
def test_alembic_upgrade_head_backfills_holdings_portfolio_id() -> None:
    engine = create_db_engine()
    try:
        _drop_app_schema(engine)

        to_initial = _alembic("upgrade", INITIAL_REVISION)
        assert to_initial.returncode == 0, to_initial.stderr or to_initial.stdout

        with engine.begin() as conn:
            asset_id = conn.execute(
                text(
                    "INSERT INTO assets (ticker, type, currency, sector) "
                    "VALUES ('LEGACY', 'STOCK', 'USD', 'Tech') "
                    "RETURNING id"
                )
            ).scalar_one()
            holding_id = conn.execute(
                text(
                    "INSERT INTO holdings (asset_id, quantity, avg_cost) "
                    "VALUES (:asset_id, 10.0, 100.0) RETURNING id"
                ),
                {"asset_id": asset_id},
            ).scalar_one()

        to_head = _alembic("upgrade", "head")
        assert to_head.returncode == 0, to_head.stderr or to_head.stdout

        inspector = inspect(engine)
        columns = {col["name"]: col for col in inspector.get_columns("holdings")}
        assert "portfolio_id" in columns
        assert columns["portfolio_id"]["nullable"] is False

        with engine.connect() as conn:
            portfolio_id = conn.execute(
                text("SELECT portfolio_id FROM holdings WHERE id = :id"),
                {"id": holding_id},
            ).scalar_one()
        assert portfolio_id == DEFAULT_PORTFOLIO_ID

        unique = {
            tuple(sorted(u["column_names"]))
            for u in inspector.get_unique_constraints("holdings")
        }
        assert ("asset_id", "portfolio_id") in unique
        assert ("asset_id",) not in unique
    finally:
        engine.dispose()
