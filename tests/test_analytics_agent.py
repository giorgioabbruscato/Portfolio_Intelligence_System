"""Integration tests for AnalyticsAgent.compute_and_persist."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from pis.agents.analytics.agent import AnalyticsAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.fx_rate import FxRate
from pis.models.market_price import MarketPrice
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.portfolio import Portfolio
from pis.models.user import User


@pytest.fixture
def analytics_session():
    engine = create_db_engine()
    tables = [
        User.__table__,
        Portfolio.__table__,
        Asset.__table__,
        Holding.__table__,
        MarketPrice.__table__,
        FxRate.__table__,
        MetricsSnapshot.__table__,
    ]
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    Base.metadata.create_all(engine, tables=tables)
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            for table in reversed(tables):
                conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_compute_and_persist_writes_coherent_snapshot(analytics_session) -> None:
    analytics_session.add(
        Portfolio(
            id="default",
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("0"),
        )
    )
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global Equity")
    analytics_session.add_all([aapl, vwce])
    analytics_session.flush()

    analytics_session.add_all(
        [
            Holding(asset_id=aapl.id, quantity=10.0, avg_cost=100.0),
            Holding(asset_id=vwce.id, quantity=20.0, avg_cost=50.0),
        ]
    )

    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    bars = []
    for i, close_aapl, close_vwce in [
        (0, "100", "50"),
        (1, "110", "55"),
        (2, "105", "52"),
    ]:
        when = t0 + timedelta(days=i)
        bars.append(
            MarketPrice(
                time=when,
                asset_id=aapl.id,
                open=Decimal(close_aapl),
                high=Decimal(close_aapl),
                low=Decimal(close_aapl),
                close=Decimal(close_aapl),
                volume=Decimal("1000"),
            )
        )
        bars.append(
            MarketPrice(
                time=when,
                asset_id=vwce.id,
                open=Decimal(close_vwce),
                high=Decimal(close_vwce),
                low=Decimal(close_vwce),
                close=Decimal(close_vwce),
                volume=Decimal("1000"),
            )
        )
    analytics_session.add_all(bars)
    analytics_session.add(
        FxRate(
            time=datetime(2024, 1, 2, tzinfo=UTC),
            from_currency="USD",
            to_currency="EUR",
            rate=Decimal("1.0"),
        )
    )
    analytics_session.commit()

    agent = AnalyticsAgent(analytics_session)
    snapshot = agent.compute_and_persist("default")
    latest = agent.latest_snapshot("default")

    assert latest is not None
    assert latest.portfolio_id == "default"
    assert latest.sharpe is not None
    assert latest.drawdown is not None
    assert latest.drawdown <= 0
    # Mark prices: AAPL 105*10=1050, VWCE 52*20=1040 → ≈ equal weights.
    assert latest.exposures_json["by_asset"]["AAPL"] == pytest.approx(1050 / 2090, rel=1e-9)
    assert latest.exposures_json["by_asset"]["VWCE"] == pytest.approx(1040 / 2090, rel=1e-9)
    assert latest.exposures_json["by_sector"]["Technology"] == pytest.approx(1050 / 2090, rel=1e-9)
    assert latest.exposures_json["by_type"]["STOCK"] == pytest.approx(1050 / 2090, rel=1e-9)
    assert latest.exposures_json["by_type"]["ETF"] == pytest.approx(1040 / 2090, rel=1e-9)
    assert set(latest.exposures_json.keys()) >= {"by_asset", "by_sector", "by_type"}
    assert snapshot.time == latest.time

    # Extended metrics persisted where applicable (no benchmark → beta null).
    assert latest.hhi is not None
    w = latest.exposures_json["by_asset"]
    assert latest.hhi == pytest.approx(sum(v * v for v in w.values()), rel=1e-9)
    assert latest.beta is None
    assert latest.extended_json is not None
    assert latest.extended_json["equity_curve"]
    assert latest.extended_json["cumulative_returns"]
    assert latest.extended_json.get("benchmark_present") is False
    assert latest.extended_json.get("excess_return") is None
    assert latest.extended_json.get("tracking_error") is None
    assert latest.extended_json["correlation_matrix"] is not None
    assert set(latest.extended_json["correlation_matrix"]["tickers"]) == {"AAPL", "VWCE"}
    assert latest.extended_json["return_contributions"] is not None
    assert latest.extended_json["risk_contributions"] is not None
    # Default rolling window 21 > 2 returns → rolling omitted (null).
    assert latest.extended_json["rolling_sharpe"] is None
    assert latest.extended_json["rolling_volatility"] is None


@pytest.mark.integration
def test_compute_and_persist_exposures_include_cash(analytics_session) -> None:
    """Portfolio cash_balance + holdings → exposures include CASH; weights sum to ~1."""
    analytics_session.add(
        Portfolio(
            id="default",
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("1045"),
        )
    )
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global Equity")
    analytics_session.add_all([aapl, vwce])
    analytics_session.flush()

    analytics_session.add_all(
        [
            Holding(asset_id=aapl.id, quantity=10.0, avg_cost=100.0),
            Holding(asset_id=vwce.id, quantity=20.0, avg_cost=50.0),
        ]
    )

    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    bars = []
    for i, close_aapl, close_vwce in [
        (0, "100", "50"),
        (1, "110", "55"),
        (2, "105", "52"),
    ]:
        when = t0 + timedelta(days=i)
        bars.append(
            MarketPrice(
                time=when,
                asset_id=aapl.id,
                open=Decimal(close_aapl),
                high=Decimal(close_aapl),
                low=Decimal(close_aapl),
                close=Decimal(close_aapl),
                volume=Decimal("1000"),
            )
        )
        bars.append(
            MarketPrice(
                time=when,
                asset_id=vwce.id,
                open=Decimal(close_vwce),
                high=Decimal(close_vwce),
                low=Decimal(close_vwce),
                close=Decimal(close_vwce),
                volume=Decimal("1000"),
            )
        )
    analytics_session.add_all(bars)
    # Identity FX so existing goldens stay in EUR terms (AAPL priced as if EUR).
    analytics_session.add(
        FxRate(
            time=datetime(2024, 1, 2, tzinfo=UTC),
            from_currency="USD",
            to_currency="EUR",
            rate=Decimal("1.0"),
        )
    )
    analytics_session.commit()

    agent = AnalyticsAgent(analytics_session)
    latest = agent.compute_and_persist("default")

    # Marks: AAPL 1050, VWCE 1040, cash 1045 → total 3135.
    assert latest.exposures_json["by_asset"]["AAPL"] == pytest.approx(1050 / 3135, rel=1e-9)
    assert latest.exposures_json["by_asset"]["VWCE"] == pytest.approx(1040 / 3135, rel=1e-9)
    assert latest.exposures_json["by_asset"]["CASH"] == pytest.approx(1045 / 3135, rel=1e-9)
    assert latest.exposures_json["by_sector"]["Cash"] == pytest.approx(1045 / 3135, rel=1e-9)
    assert latest.exposures_json["by_type"]["CASH"] == pytest.approx(1045 / 3135, rel=1e-9)
    assert latest.exposures_json["by_type"]["STOCK"] == pytest.approx(1050 / 3135, rel=1e-9)
    assert latest.exposures_json["by_type"]["ETF"] == pytest.approx(1040 / 3135, rel=1e-9)
    assert sum(latest.exposures_json["by_asset"].values()) == pytest.approx(1.0, rel=1e-9)
    assert sum(latest.exposures_json["by_sector"].values()) == pytest.approx(1.0, rel=1e-9)
    assert sum(latest.exposures_json["by_type"].values()) == pytest.approx(1.0, rel=1e-9)
    # Investable contributions still available (cash excluded from price math).
    assert latest.extended_json["return_contributions"] is not None
    assert "CASH" not in latest.extended_json["return_contributions"]
    assert set(latest.extended_json["correlation_matrix"]["tickers"]) == {"AAPL", "VWCE"}


@pytest.mark.integration
def test_compute_and_persist_isolates_portfolios(analytics_session) -> None:
    """Two portfolio fixtures → snapshot/exposures isolated per portfolio_id."""
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global Equity")
    analytics_session.add_all([aapl, vwce])
    analytics_session.flush()

    analytics_session.add_all(
        [
            Holding(
                portfolio_id="alpha",
                asset_id=aapl.id,
                quantity=10.0,
                avg_cost=100.0,
            ),
            Holding(
                portfolio_id="beta",
                asset_id=vwce.id,
                quantity=20.0,
                avg_cost=50.0,
            ),
        ]
    )

    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    bars = []
    for i, close_aapl, close_vwce in [
        (0, "100", "50"),
        (1, "110", "55"),
        (2, "105", "52"),
    ]:
        when = t0 + timedelta(days=i)
        bars.append(
            MarketPrice(
                time=when,
                asset_id=aapl.id,
                open=Decimal(close_aapl),
                high=Decimal(close_aapl),
                low=Decimal(close_aapl),
                close=Decimal(close_aapl),
                volume=Decimal("1000"),
            )
        )
        bars.append(
            MarketPrice(
                time=when,
                asset_id=vwce.id,
                open=Decimal(close_vwce),
                high=Decimal(close_vwce),
                low=Decimal(close_vwce),
                close=Decimal(close_vwce),
                volume=Decimal("1000"),
            )
        )
    analytics_session.add_all(bars)
    analytics_session.commit()

    agent = AnalyticsAgent(analytics_session)
    snap_alpha = agent.compute_and_persist("alpha")
    snap_beta = agent.compute_and_persist("beta")

    latest_alpha = agent.latest_snapshot("alpha")
    latest_beta = agent.latest_snapshot("beta")

    assert latest_alpha is not None and latest_beta is not None
    assert latest_alpha.portfolio_id == "alpha"
    assert latest_beta.portfolio_id == "beta"
    assert snap_alpha.time == latest_alpha.time
    assert snap_beta.time == latest_beta.time

    # Alpha holds only AAPL → 100% Technology / AAPL; beta only VWCE.
    assert set(latest_alpha.exposures_json["by_asset"]) == {"AAPL"}
    assert latest_alpha.exposures_json["by_asset"]["AAPL"] == pytest.approx(1.0)
    assert latest_alpha.exposures_json["by_sector"]["Technology"] == pytest.approx(1.0)
    assert "VWCE" not in latest_alpha.exposures_json["by_asset"]

    assert set(latest_beta.exposures_json["by_asset"]) == {"VWCE"}
    assert latest_beta.exposures_json["by_asset"]["VWCE"] == pytest.approx(1.0)
    assert latest_beta.exposures_json["by_sector"]["Global Equity"] == pytest.approx(1.0)
    assert "AAPL" not in latest_beta.exposures_json["by_asset"]

    # Snapshots must not mix the other portfolio's holdings.
    assert latest_alpha.exposures_json != latest_beta.exposures_json

@pytest.mark.integration
def test_compute_and_persist_extended_with_rolling_and_beta(analytics_session) -> None:
    """Longer history + benchmark → rolling series and beta non-null."""
    import pandas as pd

    analytics_session.add(
        Portfolio(
            id="default",
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("0"),
        )
    )
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global Equity")
    analytics_session.add_all([aapl, vwce])
    analytics_session.flush()
    analytics_session.add_all(
        [
            Holding(asset_id=aapl.id, quantity=10.0, avg_cost=100.0),
            Holding(asset_id=vwce.id, quantity=20.0, avg_cost=50.0),
        ]
    )

    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    bars = []
    for i in range(30):
        when = t0 + timedelta(days=i)
        close_a = str(100 + i)
        close_v = str(50 + i * 0.5)
        bars.append(
            MarketPrice(
                time=when,
                asset_id=aapl.id,
                open=Decimal(close_a),
                high=Decimal(close_a),
                low=Decimal(close_a),
                close=Decimal(close_a),
                volume=Decimal("1000"),
            )
        )
        bars.append(
            MarketPrice(
                time=when,
                asset_id=vwce.id,
                open=Decimal(close_v),
                high=Decimal(close_v),
                low=Decimal(close_v),
                close=Decimal(close_v),
                volume=Decimal("1000"),
            )
        )
    analytics_session.add_all(bars)
    analytics_session.add(
        FxRate(
            time=datetime(2024, 1, 2, tzinfo=UTC),
            from_currency="USD",
            to_currency="EUR",
            rate=Decimal("1.0"),
        )
    )
    analytics_session.commit()

    # Benchmark returns indexed like portfolio simple returns (drop first bar).
    return_index = pd.DatetimeIndex([t0 + timedelta(days=i) for i in range(1, 30)])
    bench = pd.Series(
        [0.01 * ((-1) ** i) for i in range(len(return_index))],
        index=return_index,
    )

    agent = AnalyticsAgent(analytics_session)
    snapshot = agent.compute_and_persist(
        "default",
        rolling_window=5,
        benchmark_returns=bench,
    )
    latest = agent.latest_snapshot("default")
    assert latest is not None
    assert latest.hhi is not None
    assert latest.beta is not None
    assert latest.extended_json is not None
    assert latest.extended_json["rolling_sharpe"] is not None
    assert latest.extended_json["rolling_volatility"] is not None
    assert len(latest.extended_json["rolling_sharpe"]) == len(
        latest.extended_json["rolling_volatility"]
    )
    assert snapshot.extended_json["rolling_window"] == 5
    assert latest.extended_json["benchmark_present"] is True
    assert latest.extended_json["excess_return"] is not None
    assert latest.extended_json["tracking_error"] is not None
    from pis.agents.analytics.metrics import (
        compute_excess_return,
        compute_returns,
        compute_tracking_error,
    )

    # Rebuild portfolio simple returns the same way as AnalyticsAgent.
    _hf, _marks, portfolio_prices, _prices = agent._load_inputs("default")
    port_ret = compute_returns(portfolio_prices, method="simple")
    assert latest.extended_json["excess_return"] == pytest.approx(
        compute_excess_return(port_ret, bench), rel=1e-12
    )
    assert latest.extended_json["tracking_error"] == pytest.approx(
        compute_tracking_error(port_ret, bench), rel=1e-12
    )



@pytest.mark.integration
def test_list_snapshots_filters_by_time_range(analytics_session) -> None:
    """History query returns ordered snapshots within optional start/end."""
    from pis.models.portfolio import DEFAULT_PORTFOLIO_ID

    # Minimal portfolio-scoped snapshots without full compute path.
    t1 = datetime(2024, 1, 10, tzinfo=UTC)
    t2 = datetime(2024, 2, 10, tzinfo=UTC)
    t3 = datetime(2024, 3, 10, tzinfo=UTC)
    analytics_session.add_all(
        [
            MetricsSnapshot(
                time=t1,
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                sharpe=0.1,
                drawdown=-0.01,
                exposures_json={"by_asset": {"X": 1.0}},
                hhi=1.0,
                beta=None,
                extended_json={"correlation_matrix": None},
            ),
            MetricsSnapshot(
                time=t2,
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                sharpe=0.2,
                drawdown=-0.02,
                exposures_json={"by_asset": {"X": 1.0}},
                hhi=1.0,
                beta=0.5,
                extended_json={"correlation_matrix": {"tickers": ["X"], "matrix": [[1.0]]}},
            ),
            MetricsSnapshot(
                time=t3,
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                sharpe=0.3,
                drawdown=-0.03,
                exposures_json={"by_asset": {"X": 1.0}},
                hhi=1.0,
                beta=0.7,
                extended_json=None,
            ),
            MetricsSnapshot(
                time=t2,
                portfolio_id="other",
                sharpe=9.9,
                drawdown=-0.99,
                exposures_json={"by_asset": {"Y": 1.0}},
            ),
        ]
    )
    analytics_session.commit()

    agent = AnalyticsAgent(analytics_session)
    all_default = agent.list_snapshots(DEFAULT_PORTFOLIO_ID)
    assert [s.sharpe for s in all_default] == [0.1, 0.2, 0.3]

    filtered = agent.list_snapshots(
        DEFAULT_PORTFOLIO_ID,
        start=datetime(2024, 1, 15, tzinfo=UTC),
        end=datetime(2024, 2, 28, tzinfo=UTC),
    )
    assert len(filtered) == 1
    assert filtered[0].sharpe == pytest.approx(0.2)
    assert filtered[0].beta == pytest.approx(0.5)
    assert filtered[0].extended_json["correlation_matrix"]["matrix"] == [[1.0]]

@pytest.mark.integration
def test_compute_and_persist_converts_fx_to_base_currency(analytics_session) -> None:
    """Holding in USD with EUR base → converted market value golden."""
    analytics_session.add(
        Portfolio(
            id="default",
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("0"),
        )
    )
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global Equity")
    analytics_session.add_all([aapl, vwce])
    analytics_session.flush()
    analytics_session.add_all(
        [
            Holding(asset_id=aapl.id, quantity=10.0, avg_cost=100.0),
            Holding(asset_id=vwce.id, quantity=20.0, avg_cost=50.0),
        ]
    )
    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    for i, close_aapl, close_vwce in [(0, "100", "50"), (1, "110", "55"), (2, "105", "52")]:
        when = t0 + timedelta(days=i)
        analytics_session.add_all(
            [
                MarketPrice(
                    time=when,
                    asset_id=aapl.id,
                    open=Decimal(close_aapl),
                    high=Decimal(close_aapl),
                    low=Decimal(close_aapl),
                    close=Decimal(close_aapl),
                    volume=Decimal("1000"),
                ),
                MarketPrice(
                    time=when,
                    asset_id=vwce.id,
                    open=Decimal(close_vwce),
                    high=Decimal(close_vwce),
                    low=Decimal(close_vwce),
                    close=Decimal(close_vwce),
                    volume=Decimal("1000"),
                ),
            ]
        )
    analytics_session.add(
        FxRate(
            time=t0,
            from_currency="USD",
            to_currency="EUR",
            rate=Decimal("0.90"),
        )
    )
    analytics_session.commit()

    latest = AnalyticsAgent(analytics_session).compute_and_persist("default")
    # AAPL mark 105 USD * 0.90 = 94.5 EUR → MV 945; VWCE MV 1040; total 1985.
    assert latest.exposures_json["by_asset"]["AAPL"] == pytest.approx(945 / 1985, rel=1e-9)
    assert latest.exposures_json["by_asset"]["VWCE"] == pytest.approx(1040 / 1985, rel=1e-9)


@pytest.mark.integration
def test_compute_and_persist_missing_fx_raises(analytics_session) -> None:
    analytics_session.add(
        Portfolio(
            id="default",
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("0"),
        )
    )
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    analytics_session.add(aapl)
    analytics_session.flush()
    analytics_session.add(Holding(asset_id=aapl.id, quantity=1.0, avg_cost=100.0))
    when = datetime(2024, 1, 2, tzinfo=UTC)
    analytics_session.add(
        MarketPrice(
            time=when,
            asset_id=aapl.id,
            open=Decimal("100"),
            high=Decimal("100"),
            low=Decimal("100"),
            close=Decimal("100"),
            volume=Decimal("1000"),
        )
    )
    analytics_session.commit()

    from pis.agents.analytics.metrics import MissingFxRateError

    with pytest.raises(MissingFxRateError, match="USD→EUR"):
        AnalyticsAgent(analytics_session).compute_and_persist("default")

