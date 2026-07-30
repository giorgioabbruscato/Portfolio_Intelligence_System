"""Verifica §29: broker vs holdings diff report; no writes until confirm."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.market.broker_reader import BrokerPosition, FakeBrokerPositionReader
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.services.broker_sync_diff import (
    BrokerSyncDiffReport,
    diff_broker_positions_vs_holdings,
)


def _session_with_seed():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD"))
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
    msft = Asset(ticker="MSFT", type=AssetType.STOCK, currency="USD", sector="Tech")
    gone = Asset(ticker="GONE", type=AssetType.STOCK, currency="USD", sector=None)
    session.add_all([aapl, msft, gone])
    session.flush()
    session.add_all(
        [
            Holding(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                asset_id=aapl.id,
                quantity=10.0,
                avg_cost=100.0,
            ),
            Holding(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                asset_id=msft.id,
                quantity=5.0,
                avg_cost=200.0,
            ),
            Holding(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                asset_id=gone.id,
                quantity=1.0,
                avg_cost=50.0,
            ),
        ]
    )
    session.commit()
    return engine, session


def test_mismatch_fixture_yields_expected_add_update_delete() -> None:
    engine, session = _session_with_seed()
    try:
        reader = FakeBrokerPositionReader(
            positions=[
                # update: same ticker, different qty/cost
                BrokerPosition(
                    ticker="AAPL",
                    quantity=Decimal("12"),
                    avg_cost=Decimal("105"),
                    currency="USD",
                    external_id="brk-aapl",
                ),
                # unchanged match
                BrokerPosition(
                    ticker="MSFT",
                    quantity=Decimal("5"),
                    avg_cost=Decimal("200"),
                    currency="USD",
                ),
                # create: broker-only
                BrokerPosition(
                    ticker="VWCE",
                    quantity=Decimal("8"),
                    avg_cost=Decimal("95.5"),
                    currency="EUR",
                    external_id="brk-vwce",
                ),
                # GONE absent → would_delete
            ]
        )

        holdings_before = session.scalar(select(func.count()).select_from(Holding))
        report = diff_broker_positions_vs_holdings(
            session,
            reader,
            portfolio_id=DEFAULT_PORTFOLIO_ID,
            account_id="acct-1",
        )

        assert isinstance(report, BrokerSyncDiffReport)
        assert report.portfolio_id == DEFAULT_PORTFOLIO_ID
        assert report.account_id == "acct-1"
        assert reader.calls == ["acct-1"]

        by_ticker = {item.ticker: item for item in report.items}
        assert by_ticker["AAPL"].action == "would_update"
        assert by_ticker["AAPL"].broker_quantity == 12.0
        assert by_ticker["AAPL"].db_quantity == 10.0
        assert by_ticker["AAPL"].holding_id is not None

        assert by_ticker["MSFT"].action == "unchanged"

        assert by_ticker["VWCE"].action == "would_create"
        assert by_ticker["VWCE"].broker_quantity == 8.0
        assert by_ticker["VWCE"].holding_id is None

        assert by_ticker["GONE"].action == "would_delete"
        assert by_ticker["GONE"].db_quantity == 1.0

        assert report.would_create_count == 1
        assert report.would_update_count == 1
        assert report.would_delete_count == 1
        assert report.unchanged_count == 1
        assert report.proposed_change_count == 3

        # Report-only: no holdings mutated
        session.expire_all()
        holdings_after = session.scalar(select(func.count()).select_from(Holding))
        assert holdings_after == holdings_before == 3
        aapl = session.scalar(select(Holding).join(Asset).where(Asset.ticker == "AAPL"))
        assert aapl is not None
        assert aapl.quantity == 10.0
        assert aapl.avg_cost == 100.0
    finally:
        session.close()
        engine.dispose()


def test_diff_does_not_write_even_when_broker_empty() -> None:
    engine, session = _session_with_seed()
    try:
        reader = FakeBrokerPositionReader(positions=[])
        report = diff_broker_positions_vs_holdings(session, reader)
        assert report.would_delete_count == 3
        assert report.would_create_count == 0
        assert session.scalar(select(func.count()).select_from(Holding)) == 3
    finally:
        session.close()
        engine.dispose()


def test_architecture_and_user_guide_document_broker_diff_preview() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    architecture = (root / "docs" / "architecture.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")

    assert "broker" in architecture.lower()
    assert "preview" in architecture.lower() or "diff" in architecture.lower()
    assert "HITL" in architecture or "Human-in-the-Loop" in architecture
    assert "broker_sync_diff" in architecture or "diff_broker_positions" in architecture

    assert "preview" in guide.lower()
    assert "broker" in guide.lower()
    assert "confirm" in guide.lower()
    assert "place_order" not in guide.lower()
    assert "place_order" not in architecture.lower()
