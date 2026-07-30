"""Verifica §12: alembic upgrade head; legacy holdings stay under portfolio default."""

import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

from pis.db.engine import create_db_engine
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID

ROOT = Path(__file__).resolve().parents[1]
HOLDINGS_PORTFOLIO_REVISION = "a1b2c3d4e5f6"
PORTFOLIOS_REVISION = "b7c8d9e0f1a2"
HEAD_REVISION = "l7m8n9o0p1q2"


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
def test_alembic_upgrade_head_seeds_default_and_keeps_legacy_holdings() -> None:
    engine = create_db_engine()
    try:
        _drop_app_schema(engine)

        to_holdings = _alembic("upgrade", HOLDINGS_PORTFOLIO_REVISION)
        assert to_holdings.returncode == 0, to_holdings.stderr or to_holdings.stdout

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
            conn.execute(
                text(
                    "INSERT INTO metrics_snapshot "
                    "(time, portfolio_id, sharpe, drawdown, exposures_json) "
                    "VALUES (now(), :pid, 1.0, -0.1, '{}'::jsonb)"
                ),
                {"pid": DEFAULT_PORTFOLIO_ID},
            )

        to_head = _alembic("upgrade", "head")
        assert to_head.returncode == 0, to_head.stderr or to_head.stdout

        inspector = inspect(engine)
        assert "portfolios" in inspector.get_table_names()

        with engine.connect() as conn:
            default_row = conn.execute(
                text(
                    "SELECT id, name, base_currency, cash_balance, benchmark_ticker, owner_user_id "
                    "FROM portfolios WHERE id = :id"
                ),
                {"id": DEFAULT_PORTFOLIO_ID},
            ).mappings().one()
            assert default_row["id"] == DEFAULT_PORTFOLIO_ID
            assert default_row["name"] == "Default"
            assert default_row["base_currency"] == "EUR"
            assert default_row["cash_balance"] == 0 or float(default_row["cash_balance"]) == 0.0
            assert default_row["benchmark_ticker"] is None
            assert default_row["owner_user_id"] is None
            portfolio_cols = {c["name"] for c in inspector.get_columns("portfolios")}
            assert "benchmark_ticker" in portfolio_cols
            assert "owner_user_id" in portfolio_cols
            assert "users" in inspector.get_table_names()
            assert "audit_log" in inspector.get_table_names()
            audit_cols = {c["name"] for c in inspector.get_columns("audit_log")}
            assert {"user_id", "action", "created_at"} <= audit_cols
            audit_fk = next(
                fk for fk in inspector.get_foreign_keys("audit_log")
                if fk["referred_table"] == "users"
            )
            assert audit_fk["name"] == "fk_audit_log_user_id"

            portfolio_id = conn.execute(
                text("SELECT portfolio_id FROM holdings WHERE id = :id"),
                {"id": holding_id},
            ).scalar_one()
            assert portfolio_id == DEFAULT_PORTFOLIO_ID

            metrics_pid = conn.execute(
                text(
                    "SELECT portfolio_id FROM metrics_snapshot "
                    "WHERE portfolio_id = :id LIMIT 1"
                ),
                {"id": DEFAULT_PORTFOLIO_ID},
            ).scalar_one()
            assert metrics_pid == DEFAULT_PORTFOLIO_ID

        holdings_portfolio_fk = next(
            fk
            for fk in inspector.get_foreign_keys("holdings")
            if fk["referred_table"] == "portfolios"
        )
        assert holdings_portfolio_fk["name"] == "fk_holdings_portfolio_id"
        assert holdings_portfolio_fk["constrained_columns"] == ["portfolio_id"]
        assert holdings_portfolio_fk["referred_columns"] == ["id"]

        metrics_portfolio_fk = next(
            fk
            for fk in inspector.get_foreign_keys("metrics_snapshot")
            if fk["referred_table"] == "portfolios"
        )
        assert metrics_portfolio_fk["name"] == "fk_metrics_snapshot_portfolio_id"
        assert metrics_portfolio_fk["constrained_columns"] == ["portfolio_id"]
        assert metrics_portfolio_fk["referred_columns"] == ["id"]

        with engine.connect() as conn:
            version = conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        assert version == HEAD_REVISION
        metrics_cols = {c["name"] for c in inspector.get_columns("metrics_snapshot")}
        assert {"hhi", "beta", "extended_json"} <= metrics_cols
    finally:
        engine.dispose()
