"""Tests for POST /decisions/confirm and /decisions/reject (HITL; holdings untouched)."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.api.routes_journal import get_journal_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType, DecisionStatus
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User



def _entry(
    *,
    id: int,
    entry_date: date,
    decision: str,
    status: DecisionStatus,
    portfolio_id: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=id,
        date=entry_date,
        decision=decision,
        reasoning_text=f"reasoning for {decision}",
        outcome_json=None,
        status=status,
        proposal_json=None,
        portfolio_id=portfolio_id,
    )


def test_get_decisions_ordered_list_and_status_filter() -> None:
    """Verifica §15: TestClient lista ordinata; filtri status funzionano."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[User.__table__, Portfolio.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD"))
    session.commit()

    accepted_newest = _entry(
        id=3,
        entry_date=date(2024, 7, 3),
        decision="Accepted hold",
        status=DecisionStatus.ACCEPTED,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
    )
    accepted_older = _entry(
        id=1,
        entry_date=date(2024, 7, 1),
        decision="Accepted earlier",
        status=DecisionStatus.ACCEPTED,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
    )
    rejected = _entry(
        id=2,
        entry_date=date(2024, 7, 2),
        decision="Rejected rebalance",
        status=DecisionStatus.REJECTED,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
    )

    mock_journal = MagicMock()

    def _list_entries(
        *,
        portfolio_id: str | None = None,
        status: DecisionStatus | None = None,
        start: date | None = None,
        end: date | None = None,
        limit: int | None = None,
        offset: int = 0,
        **_kwargs,
    ):
        rows = [accepted_newest, rejected, accepted_older]
        if portfolio_id is not None:
            rows = [r for r in rows if r.portfolio_id == portfolio_id]
        if status is not None:
            rows = [r for r in rows if r.status == status]
        if start is not None:
            rows = [r for r in rows if r.date >= start]
        if end is not None:
            rows = [r for r in rows if r.date <= end]
        rows = sorted(rows, key=lambda r: (r.date, r.id), reverse=True)
        if offset:
            rows = rows[offset:]
        if limit is not None:
            rows = rows[:limit]
        return rows

    mock_journal.list_entries.side_effect = _list_entries

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        all_resp = client.get("/decisions")
        status_resp = client.get("/decisions", params={"status": "accepted"})
        portfolio_resp = client.get(
            "/decisions",
            params={"portfolio_id": DEFAULT_PORTFOLIO_ID, "status": "rejected"},
        )
        range_resp = client.get(
            "/decisions",
            params={"start": "2024-07-02", "end": "2024-07-03"},
        )
        bad_range = client.get(
            "/decisions",
            params={"start": "2024-07-03", "end": "2024-07-01"},
        )
        missing_portfolio = client.get(
            "/decisions",
            params={"portfolio_id": "missing"},
        )

    assert all_resp.status_code == 200
    all_ids = [row["id"] for row in all_resp.json()["results"]]
    assert all_ids == [3, 2, 1]

    assert status_resp.status_code == 200
    status_body = status_resp.json()["results"]
    assert [row["id"] for row in status_body] == [3, 1]
    assert all(row["status"] == "accepted" for row in status_body)
    mock_journal.list_entries.assert_any_call(
        portfolio_id=None,
        status=DecisionStatus.ACCEPTED,
        start=None,
        end=None,
        limit=50,
        offset=0,
    )

    assert portfolio_resp.status_code == 200
    assert [row["id"] for row in portfolio_resp.json()["results"]] == [2]
    assert portfolio_resp.json()["results"][0]["status"] == "rejected"

    assert range_resp.status_code == 200
    assert [row["id"] for row in range_resp.json()["results"]] == [3, 2]

    assert bad_range.status_code == 400
    assert missing_portfolio.status_code == 404

    session.close()
    engine.dispose()


def test_confirm_creates_journal_entry_without_changing_holdings() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=10.0, avg_cost=100.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_journal = MagicMock()
    mock_journal.save_entry.return_value = SimpleNamespace(
        id=42,
        date=date(2024, 7, 1),
        decision="Accepted: hold VWCE",
        reasoning_text="User confirmed advisor proposal",
        outcome_json={"status": "accepted"},
        status=DecisionStatus.ACCEPTED,
        proposal_json=None,
    )

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        response = client.post(
            "/decisions/confirm",
            json={
                "decision": "Accepted: hold VWCE",
                "reasoning_text": "User confirmed advisor proposal",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["holdings_unchanged"] is True
    assert body["journal_entry"]["id"] == 42
    assert body["journal_entry"]["status"] == "accepted"
    mock_journal.save_entry.assert_called_once()
    assert mock_journal.save_entry.call_args.kwargs["status"] is DecisionStatus.ACCEPTED

    session.expire_all()
    after_count = session.scalar(select(func.count()).select_from(Holding))
    after_qty = session.scalar(select(Holding.quantity))
    assert after_count == before_count == 1
    assert after_qty == before_qty == 10.0
    session.close()
    engine.dispose()


def test_advise_then_confirm_leave_holdings_count_and_quantity_unchanged() -> None:
    """Regression: advise + confirm must not mutate holdings row count or quantities."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine, tables=[User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD"))
    asset = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=3.0, avg_cost=50.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_advisor = MagicMock()
    mock_advisor.last_journal_entry = None
    mock_advisor.advise.return_value = AdvisorProposal(
        proposal="Hold",
        rationale="Stable",
        metric_references=[],
        confidence=0.6,
    )
    mock_journal = MagicMock()
    mock_journal.save_entry.return_value = SimpleNamespace(
        id=1,
        date=date(2024, 7, 1),
        decision="Accepted: Hold",
        reasoning_text="ok",
        outcome_json={"status": "accepted"},
        status=DecisionStatus.ACCEPTED,
        proposal_json=None,
    )

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_advisor_agent] = lambda: mock_advisor
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        advise = client.post(
            "/advisor/advise",
            json={"portfolio_id": "default", "query_text": "rebalance?"},
        )
        confirm = client.post(
            "/decisions/confirm",
            json={"decision": "Accepted: Hold", "reasoning_text": "ok"},
        )

    assert advise.status_code == 200
    assert confirm.status_code == 200
    assert confirm.json()["journal_entry"]["status"] == "accepted"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Holding)) == before_count == 1
    assert session.scalar(select(Holding.quantity)) == before_qty == 3.0
    session.close()
    engine.dispose()


def test_confirm_then_outcome_sets_status_finale_holdings_unchanged() -> None:
    """Verifica §15: accept → outcome patch → status finale; holdings invariati."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=10.0, avg_cost=100.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    accepted = SimpleNamespace(
        id=7,
        date=date(2024, 7, 1),
        decision="Accepted: hold VWCE",
        reasoning_text="User accepted advisor proposal",
        outcome_json={"status": "accepted"},
        status=DecisionStatus.ACCEPTED,
        proposal_json=None,
        portfolio_id=None,
    )
    realized = {"result": "held", "note": "no trade"}
    outcome_recorded = SimpleNamespace(
        id=7,
        date=date(2024, 7, 1),
        decision="Accepted: hold VWCE",
        reasoning_text="User accepted advisor proposal",
        outcome_json=realized,
        status=DecisionStatus.OUTCOME_RECORDED,
        proposal_json=None,
        portfolio_id=None,
    )

    mock_journal = MagicMock()
    mock_journal.save_entry.return_value = accepted
    mock_journal.update_outcome.return_value = outcome_recorded

    from pis.models.journal_entry import JournalEntry

    real_get = session.get

    def _get(model: object, ident: object) -> object | None:
        if model is JournalEntry:
            return accepted if ident == 7 else None
        return real_get(model, ident)

    session.get = _get  # type: ignore[method-assign]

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
                "decision": "Accepted: hold VWCE",
                "reasoning_text": "User accepted advisor proposal",
            },
        )
        assert confirm.status_code == 200
        assert confirm.json()["journal_entry"]["status"] == "accepted"
        assert confirm.json()["holdings_unchanged"] is True
        entry_id = confirm.json()["journal_entry"]["id"]

        patch = client.patch(
            f"/journal/entries/{entry_id}/outcome",
            json={"outcome_json": realized},
        )

    assert patch.status_code == 200
    assert patch.json()["status"] == "outcome_recorded"
    assert patch.json()["outcome_json"] == realized
    mock_journal.save_entry.assert_called_once()
    assert mock_journal.save_entry.call_args.kwargs["status"] is DecisionStatus.ACCEPTED
    mock_journal.update_outcome.assert_called_once_with(entry_id, realized)

    session.expire_all()
    after_count = session.scalar(select(func.count()).select_from(Holding))
    after_qty = session.scalar(select(Holding.quantity))
    assert after_count == before_count == 1
    assert after_qty == before_qty == 10.0
    session.close()
    engine.dispose()


def test_reject_creates_rejected_journal_entry_without_changing_holdings() -> None:
    """Verifica §15: TestClient reject → entry rejected; quantity holdings invariate."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=10.0, avg_cost=100.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_journal = MagicMock()
    mock_journal.save_entry.return_value = SimpleNamespace(
        id=99,
        date=date(2024, 7, 1),
        decision="Rejected: rebalance VWCE",
        reasoning_text="User rejected advisor proposal",
        outcome_json={"status": "rejected"},
        status=DecisionStatus.REJECTED,
        proposal_json=None,
    )

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        response = client.post(
            "/decisions/reject",
            json={
                "decision": "Rejected: rebalance VWCE",
                "reasoning_text": "User rejected advisor proposal",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["holdings_unchanged"] is True
    assert body["journal_entry"]["id"] == 99
    assert body["journal_entry"]["status"] == "rejected"
    mock_journal.save_entry.assert_called_once()
    assert mock_journal.save_entry.call_args.kwargs["status"] is DecisionStatus.REJECTED

    session.expire_all()
    after_count = session.scalar(select(func.count()).select_from(Holding))
    after_qty = session.scalar(select(Holding.quantity))
    assert after_count == before_count == 1
    assert after_qty == before_qty == 10.0
    session.close()
    engine.dispose()
