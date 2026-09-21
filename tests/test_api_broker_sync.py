"""Verifica §29: POST /brokers/sync/preview + confirm; no place_order; docs."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.market.broker_reader import BrokerPosition, FakeBrokerPositionReader
from pis.api.deps import API_KEY_HEADER
from pis.api.main import create_app
from pis.api.routes_brokers import get_broker_position_reader
from pis.config import Settings, get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio

ROOT = Path(__file__).resolve().parents[1]


def _seed_session(factory: sessionmaker):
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
    session.close()


def _make_app(
    *,
    settings: Settings | None = None,
    reader: FakeBrokerPositionReader | None = None,
):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    _seed_session(factory)
    app = create_app(settings=settings or get_settings(), engine=engine)
    if reader is not None:
        app.dependency_overrides[get_broker_position_reader] = lambda: reader
    return engine, app


def _client_with_reader(
    reader: FakeBrokerPositionReader,
    *,
    settings: Settings | None = None,
):
    return _make_app(settings=settings, reader=reader)


def _mismatch_reader() -> FakeBrokerPositionReader:
    return FakeBrokerPositionReader(
        positions=[
            BrokerPosition(
                ticker="AAPL",
                quantity=Decimal("12"),
                avg_cost=Decimal("105"),
                currency="USD",
            ),
            BrokerPosition(
                ticker="MSFT",
                quantity=Decimal("5"),
                avg_cost=Decimal("200"),
                currency="USD",
            ),
            BrokerPosition(
                ticker="VWCE",
                quantity=Decimal("8"),
                avg_cost=Decimal("95.5"),
                currency="EUR",
            ),
        ]
    )


def test_preview_does_not_mutate_holdings() -> None:
    engine, app = _client_with_reader(_mismatch_reader())
    try:
        with TestClient(app) as client:
            before = client.get("/holdings", params={"portfolio_id": "default"})
            assert before.status_code == 200
            before_rows = {
                (h["quantity"], h["avg_cost"]) for h in before.json()
            }
            assert len(before.json()) == 3

            response = client.post(
                "/brokers/sync/preview",
                json={"portfolio_id": "default", "account_id": "acct-1"},
            )
        assert response.status_code == 200
        body = response.json()
        assert body["proposed_change_count"] == 3
        assert body["would_create_count"] == 1
        assert body["would_update_count"] == 1
        assert body["would_delete_count"] == 1
        by_ticker = {i["ticker"]: i for i in body["items"]}
        assert by_ticker["AAPL"]["action"] == "would_update"
        assert by_ticker["VWCE"]["action"] == "would_create"
        assert by_ticker["GONE"]["action"] == "would_delete"

        with engine.connect() as conn:
            assert conn.execute(select(func.count()).select_from(Holding)).scalar() == 3
        with TestClient(app) as client:
            after = client.get("/holdings", params={"portfolio_id": "default"})
            after_rows = {(h["quantity"], h["avg_cost"]) for h in after.json()}
            assert after_rows == before_rows
            assert len(after.json()) == 3
    finally:
        engine.dispose()


def test_confirm_applies_upserts_and_deletes() -> None:
    engine, app = _client_with_reader(_mismatch_reader())
    try:
        with TestClient(app) as client:
            response = client.post(
                "/brokers/sync/confirm",
                json={"portfolio_id": "default", "account_id": "acct-1"},
            )
            assert response.status_code == 200
            body = response.json()
            assert body["applied_count"] == 3
            assert body["created_count"] == 1
            assert body["updated_count"] == 1
            assert body["deleted_count"] == 1
            assert body["unchanged_count"] == 1
            actions = {i["ticker"]: i["action"] for i in body["items"]}
            assert actions["AAPL"] == "updated"
            assert actions["VWCE"] == "created"
            assert actions["GONE"] == "deleted"
            assert actions["MSFT"] == "unchanged"

            holdings = client.get("/holdings", params={"portfolio_id": "default"})
            assert holdings.status_code == 200
            rows = holdings.json()
            # AAPL updated, MSFT unchanged, VWCE created, GONE deleted → still 3 rows
            assert len(rows) == 3
            qty_cost = {(h["quantity"], h["avg_cost"]) for h in rows}
            assert (12.0, 105.0) in qty_cost
            assert (5.0, 200.0) in qty_cost
            assert (8.0, 95.5) in qty_cost
            assert (1.0, 50.0) not in qty_cost
            assert (10.0, 100.0) not in qty_cost
    finally:
        engine.dispose()


def test_no_place_order_or_execute_trade_routes() -> None:
    engine, app = _client_with_reader(FakeBrokerPositionReader())
    try:
        openapi_paths = set(app.openapi()["paths"])
        joined = " ".join(sorted(openapi_paths)).lower()
        assert "place_order" not in joined
        assert "execute_trade" not in joined
        assert "/trade" not in openapi_paths
        assert "/order" not in openapi_paths
        assert "/brokers/sync/preview" in openapi_paths
        assert "/brokers/sync/confirm" in openapi_paths
    finally:
        engine.dispose()


def test_broker_sync_requires_api_key_when_configured() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key="broker-secret",
    )
    engine, app = _client_with_reader(_mismatch_reader(), settings=settings)
    try:
        with TestClient(app) as client:
            denied = client.post(
                "/brokers/sync/preview",
                json={"portfolio_id": "default"},
            )
            assert denied.status_code == 401
            ok = client.post(
                "/brokers/sync/preview",
                json={"portfolio_id": "default"},
                headers={API_KEY_HEADER: "broker-secret"},
            )
            assert ok.status_code == 200
            denied_confirm = client.post(
                "/brokers/sync/confirm",
                json={"portfolio_id": "default"},
            )
            assert denied_confirm.status_code == 401
    finally:
        engine.dispose()


def test_unsupported_broker_provider_returns_400_not_empty_fake() -> None:
    """Verifica §32.3: provider sconosciuto → 4xx + messaggio; holdings invariati."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        broker_provider="not-a-real-broker",
    )
    engine, app = _make_app(settings=settings)
    try:
        with TestClient(app) as client:
            preview = client.post(
                "/brokers/sync/preview",
                json={"portfolio_id": "default"},
            )
            assert preview.status_code == 400
            preview_detail = preview.json()["detail"]
            assert "unsupported" in preview_detail.lower()
            assert "not-a-real-broker" in preview_detail
            assert "fake" in preview_detail.lower()

            confirm = client.post(
                "/brokers/sync/confirm",
                json={"portfolio_id": "default"},
            )
            assert confirm.status_code == 400
            confirm_detail = confirm.json()["detail"]
            assert "unsupported" in confirm_detail.lower()
            assert "not-a-real-broker" in confirm_detail

        with engine.connect() as conn:
            assert conn.execute(select(func.count()).select_from(Holding)).scalar() == 3
    finally:
        engine.dispose()


def test_fake_broker_provider_is_empty_reader_not_error() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        broker_provider="fake",
    )
    engine, app = _make_app(settings=settings)
    try:
        with TestClient(app) as client:
            response = client.post(
                "/brokers/sync/preview",
                json={"portfolio_id": "default"},
            )
        assert response.status_code == 200
        body = response.json()
        assert body["would_create_count"] == 0
        assert body["would_delete_count"] == 3
        with engine.connect() as conn:
            assert conn.execute(select(func.count()).select_from(Holding)).scalar() == 3
    finally:
        engine.dispose()


def test_api_and_user_guide_document_broker_sync_endpoints() -> None:
    api = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    agents = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    assert "/brokers/sync/preview" in api
    assert "/brokers/sync/confirm" in api
    assert "place_order" not in api.lower()
    assert "execute_trade" not in api.lower()
    assert "400" in api
    assert "unsupported" in api.lower()
    assert "broker_provider" in api.lower() or "BROKER_PROVIDER" in api
    assert "preview" in guide.lower()
    assert "confirm" in guide.lower()
    assert "broker" in guide.lower()
    assert "/brokers/sync/preview" in guide or "POST /brokers/sync" in guide
    assert "place_order" not in guide.lower()
    assert "400" in guide
    assert "unsupported" in guide.lower()
    assert "get_broker_position_reader" in agents
    assert "400" in agents
    assert "unsupported" in agents.lower()
