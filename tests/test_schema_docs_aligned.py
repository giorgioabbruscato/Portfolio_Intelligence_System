"""Verifica §24: docs/schema.md aligned with ORM models + Alembic migrations."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "docs" / "schema.md"
MODELS_DIR = ROOT / "src" / "pis" / "models"
VERSIONS_DIR = ROOT / "alembic" / "versions"

# Tables defined by SQLAlchemy models (exclude mixins / non-table modules).
EXPECTED_TABLES = (
    "users",
    "portfolios",
    "assets",
    "holdings",
    "market_prices",
    "fx_rates",
    "journal_entries",
    "metrics_snapshot",
    "news_items",
    "fundamentals_snapshots",
    "alert_rules",
    "alert_events",
    "audit_log",
)

KEY_DOC_FRAGMENTS = (
    "cash_balance",
    "fx_rates",
    "benchmark_ticker",
    "DecisionStatus",
    "proposed",
    "accepted",
    "rejected",
    "outcome_recorded",
    "hhi",
    "beta",
    "extended_json",
    "`status`",
    "AlertMetric",
    "AlertOperator",
    "alert_rules",
    "alert_events",
    "threshold",
    "owner_user_id",
    "api_key_hash",
    "audit_log",
)


def _model_tablenames() -> set[str]:
    names: set[str] = set()
    for path in MODELS_DIR.glob("*.py"):
        if path.name in {"__init__.py", "base.py", "enums.py"}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            for stmt in node.body:
                if isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        if (
                            isinstance(target, ast.Name)
                            and target.id == "__tablename__"
                            and isinstance(stmt.value, ast.Constant)
                            and isinstance(stmt.value.value, str)
                        ):
                            names.add(stmt.value.value)
    return names


def _section(text: str, table: str) -> str:
    match = re.search(
        rf"### `{re.escape(table)}`.*?(?=### |\Z)",
        text,
        flags=re.DOTALL,
    )
    assert match is not None, f"missing section for table {table!r}"
    return match.group(0)


def test_schema_docs_every_model_table_has_section() -> None:
    text = SCHEMA.read_text(encoding="utf-8")
    model_tables = _model_tablenames()
    assert model_tables == set(EXPECTED_TABLES)

    for table in EXPECTED_TABLES:
        assert re.search(rf"### `{re.escape(table)}`", text), table
        section = _section(text, table)
        assert "`" in section  # non-empty column docs


def test_schema_docs_key_columns_cash_fx_benchmark_status_extended() -> None:
    text = SCHEMA.read_text(encoding="utf-8")
    for fragment in KEY_DOC_FRAGMENTS:
        assert fragment in text, fragment

    users = _section(text, "users")
    assert "`username`" in users
    assert "`api_key_hash`" in users
    assert "SHA-256" in users or "hash" in users.lower()

    audit = _section(text, "audit_log")
    assert "`user_id`" in audit
    assert "`action`" in audit
    assert "`created_at`" in audit
    assert "advise" in audit
    assert "confirm" in audit

    portfolios = _section(text, "portfolios")
    assert "`cash_balance`" in portfolios
    assert "`benchmark_ticker`" in portfolios
    assert "`base_currency`" in portfolios
    assert "`owner_user_id`" in portfolios
    assert "users.id" in portfolios

    fx = _section(text, "fx_rates")
    assert "`from_currency`" in fx and "`to_currency`" in fx and "`rate`" in fx

    journal = _section(text, "journal_entries")
    assert "`status`" in journal
    assert "`proposal_json`" in journal
    assert "`portfolio_id`" in journal
    assert "`created_at`" in journal

    metrics = _section(text, "metrics_snapshot")
    assert "`hhi`" in metrics
    assert "`beta`" in metrics
    assert "`extended_json`" in metrics
    assert "`exposures_json`" in metrics

    rules = _section(text, "alert_rules")
    assert "`portfolio_id`" in rules
    assert "`metric`" in rules
    assert "`operator`" in rules
    assert "`threshold`" in rules
    assert "`active`" in rules
    assert "notify" in rules.lower()

    events = _section(text, "alert_events")
    assert "`rule_id`" in events
    assert "`portfolio_id`" in events
    assert "`metric_value`" in events
    assert "`triggered_at`" in events


def test_schema_docs_migration_head_and_fk_notes() -> None:
    text = SCHEMA.read_text(encoding="utf-8")
    assert "j5k6l7m8n9o0" in text
    assert "k6l7m8n9o0p1" in text
    assert "l7m8n9o0p1q2" in text
    assert "Current migration head: `l7m8n9o0p1q2`" in text
    assert "fk_holdings_portfolio_id" in text or "FK `holdings.portfolio_id`" in text
    assert "fk_metrics_snapshot_portfolio_id" in text or (
        "FK" in _section(text, "metrics_snapshot") and "portfolios.id" in _section(text, "metrics_snapshot")
    )
    assert "fk_alert_rules_portfolio_id" in text
    assert "fk_alert_events_rule_id" in text
    assert "fk_portfolios_owner_user_id" in text
    # Only market_prices is a hypertable in the migration chain.
    assert "create_hypertable" in _section(text, "market_prices")
    assert "not" in _section(text, "metrics_snapshot").lower()
    assert "hypertable" in _section(text, "metrics_snapshot").lower()

    heads = list(VERSIONS_DIR.glob("*users_and_portfolio_ownership.py"))
    assert any("k6l7m8n9o0p1" in p.name for p in heads)
    audit_migs = list(VERSIONS_DIR.glob("*audit_log.py"))
    assert any("l7m8n9o0p1q2" in p.name for p in audit_migs)
