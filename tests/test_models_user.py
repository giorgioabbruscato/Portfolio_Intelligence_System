"""Integration tests for User ORM + portfolio ownership (§28)."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.portfolio import Portfolio
from pis.models.audit_log import AuditLog
from pis.models.user import User, hash_api_key


@pytest.fixture
def user_ownership_session():
    engine = create_db_engine()
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, Portfolio.__table__],
    )
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        Portfolio.__table__.drop(engine, checkfirst=True)
        AuditLog.__table__.drop(engine, checkfirst=True)
        User.__table__.drop(engine, checkfirst=True)
        engine.dispose()


def test_hash_api_key_is_sha256_hex() -> None:
    digest = hash_api_key("secret-key")
    assert len(digest) == 64
    assert digest == hash_api_key("secret-key")
    assert digest != hash_api_key("other-key")


@pytest.mark.integration
def test_user_and_owned_portfolio_crud_round_trip(user_ownership_session) -> None:
    user = User(
        username="alice",
        api_key_hash=hash_api_key("alice-key"),
    )
    user_ownership_session.add(user)
    user_ownership_session.commit()

    loaded_user = user_ownership_session.scalar(
        select(User).where(User.username == "alice")
    )
    assert loaded_user is not None
    assert loaded_user.id is not None
    assert loaded_user.api_key_hash == hash_api_key("alice-key")
    assert loaded_user.created_at is not None

    portfolio = Portfolio(
        id="alice-core",
        name="Alice Core",
        base_currency="EUR",
        cash_balance=Decimal("250.00"),
        owner_user_id=loaded_user.id,
    )
    user_ownership_session.add(portfolio)
    user_ownership_session.commit()

    owned = user_ownership_session.scalar(
        select(Portfolio).where(Portfolio.owner_user_id == loaded_user.id)
    )
    assert owned is not None
    assert owned.id == "alice-core"
    assert owned.name == "Alice Core"
    assert owned.owner_user_id == loaded_user.id

    owned.name = "Alice Core Updated"
    owned.cash_balance = Decimal("300.00")
    user_ownership_session.commit()

    updated = user_ownership_session.get(Portfolio, "alice-core")
    assert updated is not None
    assert updated.name == "Alice Core Updated"
    assert updated.cash_balance == Decimal("300.000000")
    assert updated.owner_user_id == loaded_user.id

    by_hash = user_ownership_session.scalar(
        select(User).where(User.api_key_hash == hash_api_key("alice-key"))
    )
    assert by_hash is not None
    assert by_hash.id == loaded_user.id


def test_schema_and_user_guide_document_users_ownership() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    schema = (root / "docs" / "schema.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "### `users`" in schema
    assert "### `audit_log`" in schema
    assert "`owner_user_id`" in schema
    assert "`api_key_hash`" in schema
    assert "Current migration head: `l7m8n9o0p1q2`" in schema
    assert "ownership" in guide.lower()
    assert "isolated" in guide.lower() or "isolation" in guide.lower()
    assert "audit" in guide.lower()
