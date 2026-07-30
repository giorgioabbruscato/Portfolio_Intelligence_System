"""§28 Verifica: multi-user ownership scoping via X-API-Key → User."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.api.deps import API_KEY_HEADER
from pis.api.main import create_app
from pis.config import Settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import Portfolio
from pis.models.user import User, hash_api_key


def _multi_user_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_multi_user=True,
    )


def _client_with_users():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()

    alice = User(username="alice", api_key_hash=hash_api_key("alice-key"))
    bob = User(username="bob", api_key_hash=hash_api_key("bob-key"))
    session.add_all([alice, bob])
    session.flush()

    session.add_all(
        [
            Portfolio(
                id="alice-book",
                name="Alice Book",
                base_currency="EUR",
                cash_balance=Decimal("0"),
                owner_user_id=alice.id,
            ),
            Portfolio(
                id="bob-book",
                name="Bob Book",
                base_currency="USD",
                cash_balance=Decimal("0"),
                owner_user_id=bob.id,
            ),
            Portfolio(
                id="default",
                name="Default",
                base_currency="USD",
                cash_balance=Decimal("0"),
                owner_user_id=None,
            ),
        ]
    )
    asset = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
    session.add(asset)
    session.flush()
    session.add(
        Holding(
            portfolio_id="bob-book",
            asset_id=asset.id,
            quantity=Decimal("10"),
            avg_cost=Decimal("100"),
        )
    )
    session.add(
        Holding(
            portfolio_id="alice-book",
            asset_id=asset.id,
            quantity=Decimal("5"),
            avg_cost=Decimal("50"),
        )
    )
    session.commit()
    session.close()

    app = create_app(settings=_multi_user_settings(), engine=engine)
    return app, engine


def test_user_a_cannot_see_user_b_portfolio_or_holdings() -> None:
    app, engine = _client_with_users()
    with TestClient(app) as client:
        headers = {API_KEY_HEADER: "alice-key"}

        listed = client.get("/portfolios", headers=headers)
        assert listed.status_code == 200
        ids = {row["id"] for row in listed.json()}
        assert "alice-book" in ids
        assert "default" in ids  # unowned still visible
        assert "bob-book" not in ids

        assert client.get("/portfolios/bob-book", headers=headers).status_code == 404
        assert client.get("/portfolios/alice-book", headers=headers).status_code == 200

        bob_holdings = client.get(
            "/holdings",
            params={"portfolio_id": "bob-book"},
            headers=headers,
        )
        assert bob_holdings.status_code == 404

        alice_holdings = client.get(
            "/holdings",
            params={"portfolio_id": "alice-book"},
            headers=headers,
        )
        assert alice_holdings.status_code == 200
        assert len(alice_holdings.json()) == 1
        assert Decimal(alice_holdings.json()[0]["quantity"]) == Decimal("5")

    engine.dispose()


def test_user_b_sees_own_portfolio_not_alice() -> None:
    app, engine = _client_with_users()
    with TestClient(app) as client:
        headers = {API_KEY_HEADER: "bob-key"}
        listed = client.get("/portfolios", headers=headers)
        ids = {row["id"] for row in listed.json()}
        assert "bob-book" in ids
        assert "alice-book" not in ids
        assert client.get("/portfolios/alice-book", headers=headers).status_code == 404
        holdings = client.get(
            "/holdings",
            params={"portfolio_id": "bob-book"},
            headers=headers,
        )
        assert holdings.status_code == 200
        assert len(holdings.json()) == 1
    engine.dispose()


def test_docs_document_multi_user_auth_flow() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")
    config = (root / "docs" / "configuration.md").read_text(encoding="utf-8")
    assert "get_current_user" in api or "api_key_hash" in api
    assert "owner" in api.lower() or "ownership" in api.lower()
    assert "X-API-Key" in guide
    assert "isolat" in guide.lower()
    assert "get_current_user" in config or "api_key_hash" in config
    assert "PIS_MULTI_USER" in config
    assert "PIS_MULTI_USER" in guide
