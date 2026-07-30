"""Integration tests for Holding ORM model."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding


@pytest.fixture
def holding_session():
    engine = create_db_engine()
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        Holding.__table__.drop(engine, checkfirst=True)
        Asset.__table__.drop(engine, checkfirst=True)
        engine.dispose()


@pytest.mark.integration
def test_holding_insert_linked_to_asset(holding_session) -> None:
    asset = Asset(
        ticker="AAPL",
        type=AssetType.STOCK,
        currency="USD",
        sector="Technology",
    )
    holding_session.add(asset)
    holding_session.flush()

    holding = Holding(asset_id=asset.id, quantity=10.0, avg_cost=150.25)
    holding_session.add(holding)
    holding_session.commit()

    found = holding_session.scalar(
        select(Holding).where(Holding.asset_id == asset.id)
    )
    assert found is not None
    assert found.portfolio_id == "default"
    assert found.quantity == 10.0
    assert found.avg_cost == 150.25
    assert found.updated_at is not None
    assert found.asset.ticker == "AAPL"


@pytest.mark.integration
def test_holding_same_asset_allowed_in_different_portfolios(holding_session) -> None:
    asset = Asset(
        ticker="AAPL",
        type=AssetType.STOCK,
        currency="USD",
        sector="Technology",
    )
    holding_session.add(asset)
    holding_session.flush()

    holding_session.add_all(
        [
            Holding(portfolio_id="alpha", asset_id=asset.id, quantity=1.0, avg_cost=10.0),
            Holding(portfolio_id="beta", asset_id=asset.id, quantity=2.0, avg_cost=20.0),
        ]
    )
    holding_session.commit()

    rows = holding_session.scalars(select(Holding).order_by(Holding.portfolio_id)).all()
    assert len(rows) == 2
    assert {r.portfolio_id for r in rows} == {"alpha", "beta"}


@pytest.mark.integration
def test_holding_rejects_duplicate_portfolio_asset(holding_session) -> None:
    asset = Asset(
        ticker="MSFT",
        type=AssetType.STOCK,
        currency="USD",
        sector="Technology",
    )
    holding_session.add(asset)
    holding_session.flush()
    holding_session.add(
        Holding(portfolio_id="default", asset_id=asset.id, quantity=1.0, avg_cost=1.0)
    )
    holding_session.commit()

    holding_session.add(
        Holding(portfolio_id="default", asset_id=asset.id, quantity=2.0, avg_cost=2.0)
    )
    with pytest.raises(IntegrityError):
        holding_session.commit()
    holding_session.rollback()


@pytest.mark.integration
def test_holding_fk_rejects_unknown_asset(holding_session) -> None:
    holding_session.add(Holding(asset_id=999_999, quantity=1.0, avg_cost=1.0))
    with pytest.raises(IntegrityError):
        holding_session.commit()
    holding_session.rollback()


@pytest.mark.integration
def test_holding_cascade_delete_with_asset(holding_session) -> None:
    asset = Asset(
        ticker="MSFT",
        type=AssetType.STOCK,
        currency="USD",
        sector="Technology",
    )
    holding_session.add(asset)
    holding_session.flush()
    holding_session.add(Holding(asset_id=asset.id, quantity=5.0, avg_cost=300.0))
    holding_session.commit()

    holding_session.delete(asset)
    holding_session.commit()

    assert holding_session.scalar(select(Holding)) is None
