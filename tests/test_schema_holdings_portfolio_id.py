"""Verifica §10/§12: docs/schema.md portfolios entity + holdings/metrics portfolio_id rules."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "docs" / "schema.md"


def test_schema_docs_portfolios_table() -> None:
    """§12: portfolios PK, columns, default seed, FK/id alignment with holdings/metrics."""
    text = SCHEMA.read_text(encoding="utf-8")

    portfolios_idx = text.index("### `portfolios`")
    assets_idx = text.index("### `assets`")
    portfolios_section = text[portfolios_idx:assets_idx]

    assert "Primary key" in portfolios_section
    assert "`id`" in portfolios_section
    assert "`name`" in portfolios_section
    assert "`base_currency`" in portfolios_section
    assert "`cash_balance`" in portfolios_section
    assert "`created_at`" in portfolios_section
    assert "id = 'default'" in portfolios_section or "`id = 'default'`" in portfolios_section
    assert "holdings.portfolio_id" in portfolios_section
    assert "metrics_snapshot.portfolio_id" in portfolios_section
    assert "portfolios.id" in portfolios_section
    assert "FK" in portfolios_section


def test_schema_docs_holdings_portfolio_id_aligned() -> None:
    """§10 multi-portfolio + §12 parent: default, uniqueness, asset FK, portfolios alignment."""
    text = SCHEMA.read_text(encoding="utf-8")

    holdings_idx = text.index("### `holdings`")
    market_idx = text.index("### `market_prices`")
    holdings_section = text[holdings_idx:market_idx]

    assert "`portfolio_id`" in holdings_section
    assert '`"default"`' in holdings_section or "`'default'`" in holdings_section
    assert "(portfolio_id, asset_id)" in holdings_section
    assert "FK → `assets`" in holdings_section
    # §12: portfolio_id aligns with / FK → portfolios.id (no longer opaque free-form).
    assert "portfolios" in holdings_section.lower()
    assert "portfolios.id" in holdings_section
    assert "FK" in holdings_section and "portfolio_id" in holdings_section
