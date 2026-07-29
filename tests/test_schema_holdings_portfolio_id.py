"""Verifica §10: docs/schema.md documents portfolio_id on holdings + FK/default rules."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "docs" / "schema.md"


def test_schema_docs_holdings_portfolio_id_aligned() -> None:
    text = SCHEMA.read_text(encoding="utf-8")

    # holdings section must introduce portfolio_id before other tables reuse the name.
    holdings_idx = text.index("### `holdings`")
    market_idx = text.index("### `market_prices`")
    holdings_section = text[holdings_idx:market_idx]

    assert "`portfolio_id`" in holdings_section
    assert '`"default"`' in holdings_section or "`'default'`" in holdings_section
    assert "(portfolio_id, asset_id)" in holdings_section
    assert "FK → `assets`" in holdings_section
    # Free-form id: no portfolios parent table / no FK on portfolio_id.
    assert "not" in holdings_section.lower() and "portfolios" in holdings_section.lower()
    assert "do not add a FK for `portfolio_id`" in holdings_section
    # Shared scoping with metrics_snapshot.
    assert "metrics_snapshot.portfolio_id" in holdings_section
