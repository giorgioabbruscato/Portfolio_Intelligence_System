"""Tests for FxRate model and MarketAgent FX fetch/store."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pandas as pd
import pytest
from sqlalchemy import func, select, text

from pis.agents.market.agent import MarketAgent
from pis.agents.market.fx_fetcher import FxRateBar
from pis.agents.market.yfinance_fx_fetcher import YFinanceFxFetcher
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.fx_rate import FxRate


class _FakeFxFetcher:
    def __init__(self, bars: list[FxRateBar]) -> None:
        self.bars = bars
        self.calls: list[tuple[str, str, str]] = []

    def fetch_fx_rates(
        self,
        from_currency: str,
        to_currency: str,
        period: str,
    ) -> list[FxRateBar]:
        self.calls.append((from_currency, to_currency, period))
        return list(self.bars)


@pytest.fixture
def fx_session():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS fx_rates CASCADE"))
    Base.metadata.create_all(engine, tables=[FxRate.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS fx_rates CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_fx_rate_crud_round_trip(fx_session) -> None:
    when = datetime(2024, 1, 2, 15, 0, tzinfo=UTC)
    row = FxRate(
        time=when,
        from_currency="USD",
        to_currency="EUR",
        rate=Decimal("0.92000000"),
    )
    fx_session.add(row)
    fx_session.commit()

    found = fx_session.scalar(
        select(FxRate).where(
            FxRate.from_currency == "USD",
            FxRate.to_currency == "EUR",
        )
    )
    assert found is not None
    assert found.rate == Decimal("0.92000000")


@pytest.mark.integration
def test_fetch_and_store_fx_persists_rates(fx_session) -> None:
    bars = [
        FxRateBar(time=datetime(2024, 1, 2, tzinfo=UTC), rate=Decimal("0.91")),
        FxRateBar(time=datetime(2024, 1, 3, tzinfo=UTC), rate=Decimal("0.92")),
    ]
    fake = _FakeFxFetcher(bars)
    agent = MarketAgent(fx_session, fx_fetcher=fake)

    stored = agent.fetch_and_store_fx("usd", "eur", "5d")

    assert fake.calls == [("USD", "EUR", "5d")]
    assert len(stored) == 2
    assert [row.rate for row in stored] == [
        Decimal("0.91000000"),
        Decimal("0.92000000"),
    ]
    count = fx_session.scalar(select(func.count()).select_from(FxRate))
    assert count == 2


def test_yfinance_fx_fetcher_maps_close_to_rate() -> None:
    idx = pd.to_datetime(["2024-01-02", "2024-01-03"])
    frame = pd.DataFrame(
        {
            "Open": [0.9, 0.91],
            "High": [0.92, 0.93],
            "Low": [0.89, 0.90],
            "Close": [0.91, 0.92],
            "Volume": [0, 0],
        },
        index=idx,
    )

    def _fake_download(ticker: str, **kwargs):  # noqa: ANN003
        assert ticker == "USDEUR=X"
        return frame

    fetcher = YFinanceFxFetcher(download=_fake_download)
    bars = fetcher.fetch_fx_rates("USD", "EUR", "5d")
    assert len(bars) == 2
    assert bars[0].rate == Decimal("0.91")
    assert bars[1].rate == Decimal("0.92")
