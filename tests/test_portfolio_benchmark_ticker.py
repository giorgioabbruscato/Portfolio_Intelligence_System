"""Verifica §14: set benchmark_ticker → MarketAgent fetch OHLCV; metrics use ticker."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.analytics.metrics import compute_returns
from pis.agents.market.agent import MarketAgent
from pis.agents.market.fetcher import OhlcvBar
from pis.api.schemas import PortfolioCreate, PortfolioUpdate
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.market_price import MarketPrice
from pis.models.portfolio import Portfolio
from pis.models.user import User


class _FakeFetcher:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars
        self.calls: list[tuple[str, str]] = []

    def fetch_ohlcv(self, ticker: str, period: str) -> list[OhlcvBar]:
        self.calls.append((ticker, period))
        return list(self.bars)


@pytest.fixture
def sqlite_session():
    """SQLite session without JSONB tables (metrics_snapshot)."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [
        User.__table__,
        Portfolio.__table__,
        Asset.__table__,
        MarketPrice.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    session = sessionmaker(bind=engine)()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        engine.dispose()


def test_portfolio_schemas_accept_benchmark_ticker() -> None:
    created = PortfolioCreate(
        id="alpha",
        name="Alpha",
        base_currency="EUR",
        benchmark_ticker=" spy ",
    )
    assert created.benchmark_ticker == "SPY"

    updated = PortfolioUpdate(benchmark_ticker="qqq")
    assert updated.benchmark_ticker == "QQQ"

    cleared = PortfolioUpdate(benchmark_ticker=None)
    assert cleared.benchmark_ticker is None


def test_set_benchmark_fetch_store_metrics_use_ticker(sqlite_session) -> None:
    """set benchmark → fetch store OHLCV; metrics usano quel ticker."""
    portfolio = Portfolio(
        id="default",
        name="Default",
        base_currency="USD",
        cash_balance=Decimal("0"),
        benchmark_ticker="SPY",
    )
    sqlite_session.add(portfolio)
    sqlite_session.commit()

    t0 = datetime(2024, 1, 2, 15, 0, tzinfo=UTC)
    bench_closes = ["100", "110", "104.5"]
    bars = [
        OhlcvBar(
            time=t0 + timedelta(days=i),
            open=Decimal(close),
            high=Decimal(close),
            low=Decimal(close),
            close=Decimal(close),
            volume=Decimal("1000"),
        )
        for i, close in enumerate(bench_closes)
    ]
    fetcher = _FakeFetcher(bars)
    market = MarketAgent(sqlite_session, price_fetcher=fetcher)

    stored = market.fetch_benchmark_for_portfolio("default", "5d")
    assert len(stored) == 3
    assert fetcher.calls == [("SPY", "5d")]
    spy = sqlite_session.scalar(select(Asset).where(Asset.ticker == "SPY"))
    assert spy is not None
    assert all(row.asset_id == spy.id for row in stored)

    analytics = AnalyticsAgent(sqlite_session)
    loaded = analytics._load_benchmark_returns("default")
    assert loaded is not None

    expected = compute_returns(
        pd.Series(
            {t0 + timedelta(days=i): float(c) for i, c in enumerate(bench_closes)}
        ).sort_index(),
        method="simple",
    )
    pd.testing.assert_series_equal(
        loaded.reset_index(drop=True),
        expected.reset_index(drop=True),
        check_names=False,
    )

    # No ticker → metrics path has no benchmark returns.
    portfolio.benchmark_ticker = None
    sqlite_session.commit()
    assert analytics._load_benchmark_returns("default") is None


def test_fetch_benchmark_requires_ticker(sqlite_session) -> None:
    sqlite_session.add(
        Portfolio(
            id="empty",
            name="Empty",
            base_currency="EUR",
            cash_balance=Decimal("0"),
            benchmark_ticker=None,
        )
    )
    sqlite_session.commit()
    market = MarketAgent(sqlite_session, price_fetcher=_FakeFetcher([]))
    with pytest.raises(ValueError, match="no benchmark_ticker"):
        market.fetch_benchmark_for_portfolio("empty", "1mo")
