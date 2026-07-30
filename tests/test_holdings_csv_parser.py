"""Verifica §26: holdings CSV parser — fixture rows ok; invalid → per-row errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from pis.services.holdings_csv import (
    HOLDINGS_CSV_COLUMNS,
    HoldingCsvRow,
    parse_holdings_csv,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture()
def valid_csv() -> str:
    return (
        "ticker,quantity,avg_cost,portfolio_id\n"
        "VWCE,10.5,80.25,default\n"
        "AAPL,2,190.0,alpha\n"
    )


def test_parse_valid_fixture_rows(valid_csv: str) -> None:
    result = parse_holdings_csv(valid_csv)
    assert result.ok
    assert result.errors == []
    assert result.rows == [
        HoldingCsvRow(
            line_number=2,
            ticker="VWCE",
            quantity=10.5,
            avg_cost=80.25,
            portfolio_id="default",
        ),
        HoldingCsvRow(
            line_number=3,
            ticker="AAPL",
            quantity=2.0,
            avg_cost=190.0,
            portfolio_id="alpha",
        ),
    ]


def test_parse_fixture_file_on_disk() -> None:
    path = FIXTURES / "holdings_import_valid.csv"
    text = path.read_text(encoding="utf-8")
    result = parse_holdings_csv(text)
    assert len(result.rows) == 2
    assert result.errors == []
    assert result.rows[0].ticker == "VWCE"
    assert result.rows[1].portfolio_id == "alpha"


def test_invalid_row_yields_per_row_error_keeps_valid() -> None:
    csv_text = (
        "ticker,quantity,avg_cost\n"
        "MSFT,5,300\n"
        "BAD,-1,10\n"
        "GOOG,not_a_number,50\n"
        "AMZN,1,100\n"
    )
    result = parse_holdings_csv(csv_text, default_portfolio_id="default")
    assert [r.ticker for r in result.rows] == ["MSFT", "AMZN"]
    assert all(r.portfolio_id == "default" for r in result.rows)
    assert len(result.errors) == 2
    assert result.errors[0].line_number == 3
    assert "quantity" in result.errors[0].message
    assert result.errors[1].line_number == 4
    assert "quantity" in result.errors[1].message
    assert not result.ok


def test_missing_required_column() -> None:
    result = parse_holdings_csv("ticker,quantity\nAAPL,1\n")
    assert result.rows == []
    assert len(result.errors) == 1
    assert result.errors[0].line_number == 1
    assert "avg_cost" in result.errors[0].message


def test_portfolio_alias_and_optional() -> None:
    csv_text = "Ticker,Quantity,Avg_Cost,Portfolio\nspy,1,400,beta\nqqq,2,350,\n"
    result = parse_holdings_csv(csv_text)
    assert result.ok
    assert result.rows[0].ticker == "SPY"
    assert result.rows[0].portfolio_id == "beta"
    assert result.rows[1].ticker == "QQQ"
    assert result.rows[1].portfolio_id is None


def test_holdings_csv_columns_documented_constant() -> None:
    assert "ticker" in HOLDINGS_CSV_COLUMNS
    assert "quantity" in HOLDINGS_CSV_COLUMNS
    assert "avg_cost" in HOLDINGS_CSV_COLUMNS
    assert "portfolio_id" in HOLDINGS_CSV_COLUMNS


def test_format_documented_in_docs_readme() -> None:
    """Verifica: formato colonne documentato in docs/README."""
    hub = Path(__file__).resolve().parents[1] / "docs" / "README.md"
    text = hub.read_text(encoding="utf-8")
    assert "Holdings CSV" in text or "holdings CSV" in text.lower()
    for col in ("ticker", "quantity", "avg_cost"):
        assert col in text
    assert "portfolio" in text.lower()
    assert "pis.services.holdings_csv" in text or "services/holdings_csv" in text
