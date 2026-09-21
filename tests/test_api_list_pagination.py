"""§32.3 Verifica: default list cap; overflow requires offset/page; docs api."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import FakeEmbeddingProvider
from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.pagination import DEFAULT_LIST_LIMIT, MAX_LIST_LIMIT
from pis.api.routes_analytics import get_analytics_agent
from pis.api.routes_journal import get_journal_agent
from pis.config import get_settings
from pis.models.enums import DecisionStatus
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio


def _compile(stmt) -> str:
    return str(stmt.compile(compile_kwargs={"literal_binds": True}))


def _entry(*, entry_id: int, day: int) -> SimpleNamespace:
    return SimpleNamespace(
        id=entry_id,
        date=date(2024, 7, day),
        decision=f"d{entry_id}",
        reasoning_text=f"r{entry_id}",
        outcome_json=None,
        status=DecisionStatus.ACCEPTED,
        proposal_json=None,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
    )


def _snapshot(*, day: int, sharpe: float) -> SimpleNamespace:
    return SimpleNamespace(
        time=datetime(2024, 1, day, tzinfo=UTC),
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        sharpe=sharpe,
        drawdown=-0.01,
        exposures_json={"by_asset": {"X": 1.0}},
        hhi=1.0,
        beta=None,
        extended_json=None,
    )


def _event(*, event_id: int, day: int) -> SimpleNamespace:
    return SimpleNamespace(
        id=event_id,
        rule_id=1,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        triggered_at=datetime(2024, 6, day, tzinfo=UTC),
        metric_value=-0.2,
        message=f"e{event_id}",
        details_json=None,
    )


def _portfolio_session() -> MagicMock:
    session = MagicMock()
    session.get.return_value = Portfolio(
        id=DEFAULT_PORTFOLIO_ID,
        name="Default",
        base_currency="USD",
    )
    return session


def test_list_entries_sql_applies_limit_offset() -> None:
    session = MagicMock()
    session.scalars.return_value.all.return_value = []
    agent = JournalAgent(session, embedding_provider=FakeEmbeddingProvider(dimensions=8))
    agent.list_entries(limit=2, offset=4)
    sql = _compile(session.scalars.call_args[0][0]).upper()
    assert "LIMIT 2" in sql
    assert "OFFSET 4" in sql


def test_list_snapshots_sql_applies_limit_offset_newest_first() -> None:
    session = MagicMock()
    session.scalars.return_value.all.return_value = []
    agent = AnalyticsAgent(session)
    agent.list_snapshots(DEFAULT_PORTFOLIO_ID, limit=2, offset=4, newest_first=True)
    stmt = session.scalars.call_args[0][0]
    sql = _compile(stmt).upper()
    assert "LIMIT 2" in sql
    assert "OFFSET 4" in sql
    assert "DESC" in sql


def test_get_decisions_default_cap_overflow_requires_offset() -> None:
    """Verifica: default cap; rows past the cap need offset."""
    newest_to_oldest = [_entry(entry_id=i, day=i) for i in range(5, 0, -1)]
    mock_journal = MagicMock()

    def _list_entries(*, limit: int | None = None, offset: int = 0, **_kwargs):
        rows = list(newest_to_oldest)
        if offset:
            rows = rows[offset:]
        if limit is not None:
            rows = rows[:limit]
        return rows

    mock_journal.list_entries.side_effect = _list_entries
    session = MagicMock()
    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    def _session():
        yield session

    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        default = client.get("/decisions")
        page0 = client.get("/decisions", params={"limit": 2})
        page1 = client.get("/decisions", params={"limit": 2, "offset": 2})
        overflow = client.get("/decisions", params={"limit": 2, "offset": 4})
        bad_limit = client.get("/decisions", params={"limit": 0})
        over_max = client.get("/decisions", params={"limit": MAX_LIST_LIMIT + 1})

    assert default.status_code == 200
    assert default.json()["limit"] == DEFAULT_LIST_LIMIT
    assert default.json()["offset"] == 0
    mock_journal.list_entries.assert_any_call(
        portfolio_id=None,
        status=None,
        start=None,
        end=None,
        limit=DEFAULT_LIST_LIMIT,
        offset=0,
    )

    assert page0.status_code == 200
    assert [row["id"] for row in page0.json()["results"]] == [5, 4]
    assert page0.json()["limit"] == 2
    assert page1.status_code == 200
    assert [row["id"] for row in page1.json()["results"]] == [3, 2]
    assert overflow.status_code == 200
    assert [row["id"] for row in overflow.json()["results"]] == [1]
    assert bad_limit.status_code == 422
    assert over_max.status_code == 422


def test_get_metrics_history_default_cap_overflow_requires_offset() -> None:
    snaps = [
        _snapshot(day=1, sharpe=0.1),
        _snapshot(day=2, sharpe=0.2),
        _snapshot(day=3, sharpe=0.3),
        _snapshot(day=4, sharpe=0.4),
        _snapshot(day=5, sharpe=0.5),
    ]
    mock_agent = MagicMock()

    def _list_snapshots(_portfolio_id: str, **kwargs):
        rows = list(reversed(snaps)) if kwargs.get("newest_first") else list(snaps)
        offset = kwargs.get("offset") or 0
        limit = kwargs.get("limit")
        if offset:
            rows = rows[offset:]
        if limit is not None:
            rows = rows[:limit]
        return rows

    mock_agent.list_snapshots.side_effect = _list_snapshots
    session = _portfolio_session()
    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent

    def _session():
        yield session

    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        default = client.get("/analytics/metrics/default/history")
        page0 = client.get(
            "/analytics/metrics/default/history", params={"limit": 2}
        )
        page1 = client.get(
            "/analytics/metrics/default/history",
            params={"limit": 2, "offset": 2},
        )
        overflow = client.get(
            "/analytics/metrics/default/history",
            params={"limit": 2, "offset": 4},
        )
        bad_limit = client.get(
            "/analytics/metrics/default/history", params={"limit": 0}
        )

    assert default.status_code == 200
    assert default.json()["limit"] == DEFAULT_LIST_LIMIT
    assert default.json()["offset"] == 0
    call_kw = mock_agent.list_snapshots.call_args_list[0]
    assert call_kw.kwargs["limit"] == DEFAULT_LIST_LIMIT
    assert call_kw.kwargs["offset"] == 0
    assert call_kw.kwargs["newest_first"] is True

    # Newest window reversed back to chronological for charts.
    assert page0.status_code == 200
    assert [s["sharpe"] for s in page0.json()["snapshots"]] == [0.4, 0.5]
    assert page1.status_code == 200
    assert [s["sharpe"] for s in page1.json()["snapshots"]] == [0.2, 0.3]
    assert overflow.status_code == 200
    assert [s["sharpe"] for s in overflow.json()["snapshots"]] == [0.1]
    assert bad_limit.status_code == 422


def test_get_alert_events_default_cap_overflow_requires_offset() -> None:
    newest_to_oldest = [_event(event_id=i, day=i) for i in range(5, 0, -1)]
    captured: list[str] = []
    session = _portfolio_session()

    def _scalars(stmt):
        captured.append(_compile(stmt).upper())
        sql = captured[-1]
        limit = 50
        offset = 0
        if "LIMIT " in sql:
            after = sql.split("LIMIT ", 1)[1]
            limit = int(after.split()[0])
        if "OFFSET " in sql:
            after = sql.split("OFFSET ", 1)[1]
            offset = int(after.split()[0])
        rows = newest_to_oldest[offset : offset + limit]
        result = MagicMock()
        result.all.return_value = rows
        return result

    session.scalars.side_effect = _scalars
    app = create_app(settings=get_settings(), engine=MagicMock())

    def _session():
        yield session

    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        default = client.get("/alerts/events")
        page0 = client.get("/alerts/events", params={"limit": 2})
        page1 = client.get("/alerts/events", params={"limit": 2, "offset": 2})
        overflow = client.get("/alerts/events", params={"limit": 2, "offset": 4})
        over_max = client.get(
            "/alerts/events", params={"limit": MAX_LIST_LIMIT + 1}
        )

    assert default.status_code == 200
    assert any("LIMIT 50" in sql for sql in captured)
    assert page0.status_code == 200
    assert [row["id"] for row in page0.json()] == [5, 4]
    assert page1.status_code == 200
    assert [row["id"] for row in page1.json()] == [3, 2]
    assert overflow.status_code == 200
    assert [row["id"] for row in overflow.json()] == [1]
    assert over_max.status_code == 422


def test_docs_document_list_pagination() -> None:
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "List pagination" in api
    assert "`limit`" in api and "`offset`" in api
    assert "50" in api and "200" in api
    for path in ("/decisions", "/analytics/metrics/{portfolio_id}/history", "/alerts/events"):
        assert path in api
    assert "offset" in guide.lower()
    assert "50" in guide
