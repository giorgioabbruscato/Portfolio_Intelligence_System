"""Analytics loads MarketPrice for N holdings in one ``asset_id IN (...)`` query."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy.sql.selectable import Select

from pis.agents.analytics.agent import AnalyticsAgent
from pis.models.enums import AssetType


def _compile_sql(stmt: object) -> str:
    if not isinstance(stmt, Select):
        return ""
    return str(stmt.compile(compile_kwargs={"literal_binds": True}))


def _sql_mentions(stmt: object, table: str) -> bool:
    return table.lower() in _compile_sql(stmt).lower()


class _Result:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return list(self._rows)


class _RecordingSession:
    """Minimal Session stand-in that records SELECT statements."""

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
        self.statements: list[object] = []

    def execute(self, stmt: object) -> _Result:
        self.statements.append(stmt)
        sql = _compile_sql(stmt).lower()
        if "holdings" in sql or "assets" in sql:
            return _Result(self.holdings_rows)
        raise AssertionError(f"unexpected execute sql={sql!r}")

    def scalars(self, stmt: object) -> _Result:
        self.statements.append(stmt)
        sql = _compile_sql(stmt).lower()
        if "market_prices" in sql:
            return _Result(self.prices)
        if "fx_rates" in sql:
            return _Result([])
        raise AssertionError(f"unexpected scalars sql={sql!r}")

    def get(self, _model: object, _pk: object) -> object | None:
        return self.portfolio


def _holding(
    *,
    asset_id: int,
    ticker: str,
    quantity: float,
    currency: str = "EUR",
    sector: str = "Tech",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=asset_id,
        ticker=ticker,
        quantity=quantity,
        sector=sector,
        type=AssetType.STOCK,
        currency=currency,
    )


def _bar(asset_id: int, when: datetime, close: str) -> SimpleNamespace:
    return SimpleNamespace(
        asset_id=asset_id,
        time=when,
        close=Decimal(close),
    )


def _market_price_selects(session: _RecordingSession) -> list[Select]:
    return [
        stmt
        for stmt in session.statements
        if isinstance(stmt, Select) and _sql_mentions(stmt, "market_prices")
    ]


def test_load_market_prices_by_asset_id_single_in_query() -> None:
    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    prices = [
        _bar(1, t0, "100"),
        _bar(1, t0 + timedelta(days=1), "110"),
        _bar(2, t0, "50"),
        _bar(2, t0 + timedelta(days=1), "55"),
        _bar(3, t0, "10"),
        _bar(3, t0 + timedelta(days=1), "11"),
    ]
    session = _RecordingSession(holdings_rows=[], prices=prices)
    grouped = AnalyticsAgent(session)._load_market_prices_by_asset_id([1, 2, 3])

    selects = _market_price_selects(session)
    assert len(selects) == 1
    compiled = _compile_sql(selects[0]).upper()
    assert "MARKET_PRICES" in compiled
    assert " IN (" in compiled
    assert grouped[1][-1].close == Decimal("110")
    assert grouped[2][-1].close == Decimal("55")
    assert grouped[3][-1].close == Decimal("11")
    assert [p.time for p in grouped[1]] == [t0, t0 + timedelta(days=1)]


def test_load_market_prices_empty_ids_skips_query() -> None:
    session = _RecordingSession(holdings_rows=[], prices=[_bar(1, datetime.now(tz=UTC), "1")])
    grouped = AnalyticsAgent(session)._load_market_prices_by_asset_id([])
    assert grouped == {}
    assert _market_price_selects(session) == []


def test_load_inputs_one_market_price_query_for_n_holdings_golden_marks() -> None:
    """Verifica: una query per N holdings; golden marks/weights invariati."""
    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    holdings = [
        _holding(asset_id=1, ticker="AAPL", quantity=10.0, sector="Technology"),
        _holding(asset_id=2, ticker="VWCE", quantity=20.0, sector="Global Equity"),
        _holding(asset_id=3, ticker="MSFT", quantity=5.0, sector="Technology"),
    ]
    prices = []
    for i, close_aapl, close_vwce, close_msft in [
        (0, "100", "50", "200"),
        (1, "110", "55", "210"),
        (2, "105", "52", "205"),
    ]:
        when = t0 + timedelta(days=i)
        prices.extend(
            [
                _bar(1, when, close_aapl),
                _bar(2, when, close_vwce),
                _bar(3, when, close_msft),
            ]
        )
    portfolio = SimpleNamespace(base_currency="EUR")
    session = _RecordingSession(
        holdings_rows=holdings, prices=prices, portfolio=portfolio
    )

    _holdings_frame, price_marks, _portfolio_prices, aligned = AnalyticsAgent(
        session
    )._load_inputs("default")

    selects = _market_price_selects(session)
    assert len(selects) == 1, "N holdings must not issue N MarketPrice queries"
    compiled = _compile_sql(selects[0]).upper()
    assert " IN (" in compiled

    # Marks: last close AAPL 105, VWCE 52, MSFT 205 (same-currency, no FX).
    assert float(price_marks["AAPL"]) == pytest.approx(105.0)
    assert float(price_marks["VWCE"]) == pytest.approx(52.0)
    assert float(price_marks["MSFT"]) == pytest.approx(205.0)
    # MV: 1050 + 1040 + 1025 = 3115.
    weights = {
        ticker: qty * float(price_marks[ticker])
        for ticker, qty in (("AAPL", 10.0), ("VWCE", 20.0), ("MSFT", 5.0))
    }
    total = sum(weights.values())
    assert total == pytest.approx(3115.0)
    assert weights["AAPL"] / total == pytest.approx(1050 / 3115)
    assert weights["VWCE"] / total == pytest.approx(1040 / 3115)
    assert weights["MSFT"] / total == pytest.approx(1025 / 3115)
    assert list(aligned.columns) == ["AAPL", "VWCE", "MSFT"]
    assert len(aligned) == 3


def test_load_inputs_two_holding_goldens_match_snapshot_fixture() -> None:
    """Same marks/weights as ``test_compute_and_persist_writes_coherent_snapshot``."""
    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    holdings = [
        _holding(asset_id=1, ticker="AAPL", quantity=10.0, sector="Technology"),
        _holding(asset_id=2, ticker="VWCE", quantity=20.0, sector="Global Equity"),
    ]
    prices = []
    for i, close_aapl, close_vwce in [
        (0, "100", "50"),
        (1, "110", "55"),
        (2, "105", "52"),
    ]:
        when = t0 + timedelta(days=i)
        prices.extend([_bar(1, when, close_aapl), _bar(2, when, close_vwce)])
    session = _RecordingSession(
        holdings_rows=holdings,
        prices=prices,
        portfolio=SimpleNamespace(base_currency="EUR"),
    )
    _hf, marks, _pp, aligned = AnalyticsAgent(session)._load_inputs("default")
    assert len(_market_price_selects(session)) == 1
    assert float(marks["AAPL"]) == pytest.approx(105.0)
    assert float(marks["VWCE"]) == pytest.approx(52.0)
    total = 10.0 * 105.0 + 20.0 * 52.0
    assert total == pytest.approx(2090.0)
    assert (10.0 * float(marks["AAPL"])) / total == pytest.approx(1050 / 2090, rel=1e-9)
    assert (20.0 * float(marks["VWCE"])) / total == pytest.approx(1040 / 2090, rel=1e-9)
    assert aligned.iloc[-1]["AAPL"] == pytest.approx(105.0)
    assert aligned.iloc[-1]["VWCE"] == pytest.approx(52.0)


def test_load_inputs_missing_prices_still_names_ticker() -> None:
    holdings = [
        _holding(asset_id=1, ticker="AAPL", quantity=1.0),
        _holding(asset_id=2, ticker="VWCE", quantity=1.0),
    ]
    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    session = _RecordingSession(
        holdings_rows=holdings,
        prices=[_bar(1, t0, "100")],
        portfolio=SimpleNamespace(base_currency="EUR"),
    )
    with pytest.raises(ValueError, match="no market prices for ticker VWCE"):
        AnalyticsAgent(session)._load_inputs("default")
    assert len(_market_price_selects(session)) == 1


def test_compiled_batch_select_uses_in_on_asset_id() -> None:
    """The helper's SQLAlchemy statement is ``asset_id IN (...)``, not equality."""
    session = _RecordingSession(holdings_rows=[], prices=[])
    AnalyticsAgent(session)._load_market_prices_by_asset_id([10, 20, 30])
    stmt = _market_price_selects(session)[0]
    compiled = _compile_sql(stmt)
    assert "market_prices" in compiled
    assert "IN" in compiled.upper()
    # Equality-per-row would be ``asset_id =`` without IN.
    assert " IN (" in compiled.upper()
    assert "asset_id" in compiled.lower()
