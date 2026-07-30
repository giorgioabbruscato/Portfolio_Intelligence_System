"""Integration tests for Asset ORM model."""

import pytest
from sqlalchemy import select

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType


@pytest.fixture
def asset_session():
    engine = create_db_engine()
    Base.metadata.create_all(engine, tables=[Asset.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        Asset.__table__.drop(engine, checkfirst=True)
        engine.dispose()


@pytest.mark.integration
def test_asset_crud_round_trip_by_ticker(asset_session) -> None:
    asset = Asset(
        ticker="VWCE.DE",
        type=AssetType.ETF,
        currency="EUR",
        sector="Global Equity",
    )
    asset_session.add(asset)
    asset_session.commit()

    found = asset_session.scalar(select(Asset).where(Asset.ticker == "VWCE.DE"))
    assert found is not None
    assert found.id is not None
    assert found.ticker == "VWCE.DE"
    assert found.type is AssetType.ETF
    assert found.currency == "EUR"
    assert found.sector == "Global Equity"
