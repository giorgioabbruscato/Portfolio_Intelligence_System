"""Integration test: empty DB + alembic upgrade head creates all tables."""

import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

from pis.db.engine import create_db_engine

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TABLES = {
    "assets",
    "holdings",
    "market_prices",
    "fx_rates",
    "journal_entries",
    "metrics_snapshot",
    "portfolios",
    "users",
    "audit_log",
    "news_items",
    "fundamentals_snapshots",
    "alert_rules",
    "alert_events",
}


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


@pytest.mark.integration
def test_alembic_upgrade_head_creates_all_tables() -> None:
    engine = create_db_engine()
    try:
        _drop_app_schema(engine)

        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr or result.stdout

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        missing = EXPECTED_TABLES - tables
        assert not missing, f"missing tables after upgrade: {missing}"

        with engine.connect() as conn:
            is_hyper = conn.execute(
                text(
                    "SELECT 1 FROM timescaledb_information.hypertables "
                    "WHERE hypertable_name = 'market_prices'"
                )
            ).scalar()
        assert is_hyper is not None
    finally:
        engine.dispose()
