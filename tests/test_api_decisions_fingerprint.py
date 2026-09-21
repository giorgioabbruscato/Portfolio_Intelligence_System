"""§32.3: confirm/reject holdings fingerprint is scoped to portfolio_id."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.selectable import Select

from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.routes_decisions import _holdings_fingerprint, _holdings_fingerprint_stmt
from pis.api.routes_journal import get_journal_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType, DecisionStatus
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


def _compile_sql(stmt: object) -> str:
    if not isinstance(stmt, Select):
        return ""
    return str(stmt.compile(compile_kwargs={"literal_binds": True}))


def test_holdings_fingerprint_stmt_does_not_scan_all_holdings() -> None:
    """Verifica: fingerprint SELECT is WHERE portfolio_id, not an unscoped table scan."""
    stmt = _holdings_fingerprint_stmt("alice-book")
    compiled = _compile_sql(stmt)
    upper = compiled.upper()
    assert "HOLDINGS" in upper
    assert "WHERE" in upper
    assert "PORTFOLIO_ID" in upper
    assert "alice-book" in compiled
    assert "COUNT(" not in upper


def test_holdings_fingerprint_excludes_other_portfolios() -> None:
    """Fingerprint for book A must not include book B rows."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Portfolio.__table__,
            Asset.__table__,
            Holding.__table__,
        ],
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add_all(
        [
            Portfolio(id="book-a", name="A", base_currency="USD", cash_balance=Decimal("0")),
            Portfolio(id="book-b", name="B", base_currency="EUR", cash_balance=Decimal("0")),
        ]
    )
    asset_a = Asset(ticker="AAA", type=AssetType.STOCK, currency="USD", sector="Tech")
    asset_b = Asset(ticker="BBB", type=AssetType.ETF, currency="EUR", sector="Global")
    session.add_all([asset_a, asset_b])
    session.flush()
    holding_a = Holding(
        portfolio_id="book-a",
        asset_id=asset_a.id,
        quantity=10.0,
        avg_cost=100.0,
    )
    holding_b = Holding(
        portfolio_id="book-b",
        asset_id=asset_b.id,
        quantity=99.0,
        avg_cost=1.0,
    )
    session.add_all([holding_a, holding_b])
    session.commit()

    fp_a = _holdings_fingerprint(session, "book-a")
    fp_b = _holdings_fingerprint(session, "book-b")
    fp_omitted = _holdings_fingerprint(session, None)

    assert fp_a == ((holding_a.id, 10.0, 100.0),)
    assert fp_b == ((holding_b.id, 99.0, 1.0),)
    assert fp_a != fp_b
    assert fp_omitted == ()

    session.close()
    engine.dispose()


def test_confirm_reject_with_portfolio_id_leave_all_books_unchanged() -> None:
    """HITL invariato: confirm/reject for one book do not mutate any holdings."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Portfolio.__table__,
            Asset.__table__,
            Holding.__table__,
        ],
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add_all(
        [
            Portfolio(
                id=DEFAULT_PORTFOLIO_ID,
                name="Default",
                base_currency="USD",
                cash_balance=Decimal("0"),
            ),
            Portfolio(id="book-a", name="A", base_currency="USD", cash_balance=Decimal("0")),
            Portfolio(id="book-b", name="B", base_currency="EUR", cash_balance=Decimal("0")),
        ]
    )
    asset_a = Asset(ticker="AAA", type=AssetType.STOCK, currency="USD", sector="Tech")
    asset_b = Asset(ticker="BBB", type=AssetType.ETF, currency="EUR", sector="Global")
    session.add_all([asset_a, asset_b])
    session.flush()
    session.add_all(
        [
            Holding(
                portfolio_id="book-a",
                asset_id=asset_a.id,
                quantity=10.0,
                avg_cost=100.0,
            ),
            Holding(
                portfolio_id="book-b",
                asset_id=asset_b.id,
                quantity=5.0,
                avg_cost=50.0,
            ),
        ]
    )
    session.commit()

    before = {
        (h.portfolio_id, float(h.quantity), float(h.avg_cost))
        for h in session.scalars(select(Holding)).all()
    }
    before_count = session.scalar(select(func.count()).select_from(Holding))

    mock_journal = MagicMock()
    mock_journal.save_entry.side_effect = [
        SimpleNamespace(
            id=1,
            date=date(2024, 7, 1),
            decision="Accepted: hold AAA",
            reasoning_text="ok",
            outcome_json={"status": "accepted"},
            status=DecisionStatus.ACCEPTED,
            proposal_json=None,
            portfolio_id="book-a",
        ),
        SimpleNamespace(
            id=2,
            date=date(2024, 7, 1),
            decision="Rejected: rebalance BBB",
            reasoning_text="no",
            outcome_json={"status": "rejected"},
            status=DecisionStatus.REJECTED,
            proposal_json=None,
            portfolio_id="book-b",
        ),
    ]

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        confirm = client.post(
            "/decisions/confirm",
            json={
                "decision": "Accepted: hold AAA",
                "reasoning_text": "ok",
                "portfolio_id": "book-a",
            },
        )
        reject = client.post(
            "/decisions/reject",
            json={
                "decision": "Rejected: rebalance BBB",
                "reasoning_text": "no",
                "portfolio_id": "book-b",
            },
        )

    assert confirm.status_code == 200
    assert confirm.json()["holdings_unchanged"] is True
    assert confirm.json()["journal_entry"]["status"] == "accepted"
    assert reject.status_code == 200
    assert reject.json()["holdings_unchanged"] is True
    assert reject.json()["journal_entry"]["status"] == "rejected"

    session.expire_all()
    after = {
        (h.portfolio_id, float(h.quantity), float(h.avg_cost))
        for h in session.scalars(select(Holding)).all()
    }
    after_count = session.scalar(select(func.count()).select_from(Holding))
    assert after_count == before_count == 2
    assert after == before
    session.close()
    engine.dispose()
