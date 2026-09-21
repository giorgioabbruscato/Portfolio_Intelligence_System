"""§32.3 Verifica: zero invested market value → typed error, not ZeroDivisionError."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy.sql.selectable import Select

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.analytics.metrics import ZeroMarketValueError, compute_exposures
from pis.models.enums import AssetType


def _compile_sql(stmt: object) -> str:
    if not isinstance(stmt, Select):
        return ""
    return str(stmt.compile(compile_kwargs={"literal_binds": True}))


class _Result:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return list(self._rows)


class _Session:
    def __init__(
        self,
        *,
        holdings_rows: list[object],
        prices: list[object],
        portfolio: object | None = None,
    ) -> None:
        self.holdings_rows = holdings_rows
        self.prices = prices
        self.portfolio = portfolio

    def execute(self, stmt: object) -> _Result:
        sql = _compile_sql(stmt).lower()
        if "holdings" in sql or "assets" in sql:
            return _Result(self.holdings_rows)
        raise AssertionError(f"unexpected execute sql={sql!r}")

    def scalars(self, stmt: object) -> _Result:
        sql = _compile_sql(stmt).lower()
        if "market_prices" in sql:
            return _Result(self.prices)
        if "fx_rates" in sql:
            return _Result([])
        raise AssertionError(f"unexpected scalars sql={sql!r}")

    def get(self, _model: object, _pk: object) -> object | None:
        return self.portfolio


def _holding(*, asset_id: int, ticker: str, quantity: float) -> SimpleNamespace:
    return SimpleNamespace(
        id=asset_id,
        ticker=ticker,
        quantity=quantity,
        sector="Tech",
        type=AssetType.STOCK,
        currency="EUR",
    )


def _bar(asset_id: int, when: datetime, close: str) -> SimpleNamespace:
    return SimpleNamespace(asset_id=asset_id, time=when, close=Decimal(close))


def _prices_for(asset_id: int, close: str) -> list[SimpleNamespace]:
    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    return [_bar(asset_id, t0 + timedelta(days=i), close) for i in range(3)]


def test_load_inputs_zero_quantity_raises_typed_error_not_zerodivision() -> None:
    """Verifica: MV zero (quantity 0) → ZeroMarketValueError, not ZeroDivisionError."""
    session = _Session(
        holdings_rows=[_holding(asset_id=1, ticker="AAPL", quantity=0.0)],
        prices=_prices_for(1, "100"),
        portfolio=SimpleNamespace(base_currency="EUR"),
    )
    with pytest.raises(ZeroMarketValueError, match="invested market value is zero"):
        AnalyticsAgent(session)._load_inputs("default")


def test_load_inputs_zero_mark_price_raises_typed_error_not_zerodivision() -> None:
    """Verifica: MV zero (mark 0) → ZeroMarketValueError, not ZeroDivisionError."""
    session = _Session(
        holdings_rows=[_holding(asset_id=1, ticker="AAPL", quantity=10.0)],
        prices=_prices_for(1, "0"),
        portfolio=SimpleNamespace(base_currency="EUR"),
    )
    with pytest.raises(ZeroMarketValueError, match="invested market value is zero"):
        AnalyticsAgent(session)._load_inputs("default")


def test_compute_exposures_zero_market_value_raises_typed_error() -> None:
    holdings = pd.DataFrame(
        [{"ticker": "AAPL", "quantity": 0.0, "sector": "Tech", "type": "STOCK"}]
    )
    with pytest.raises(ZeroMarketValueError, match="must be positive"):
        compute_exposures(holdings, pd.Series({"AAPL": 100.0}))
