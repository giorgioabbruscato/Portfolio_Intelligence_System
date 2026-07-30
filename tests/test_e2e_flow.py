"""E2E mocked flow: fetch → analytics → advise → confirm → journal search."""

from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.api.routes_analytics import get_analytics_agent
from pis.api.routes_journal import get_journal_agent
from pis.api.routes_market import get_market_agent
from pis.config import get_settings


@pytest.mark.integration
def test_e2e_fetch_analytics_advise_confirm_journal_search() -> None:
    market = MagicMock()
    market.fetch_and_store.return_value = [object(), object()]

    analytics = MagicMock()
    analytics.latest_snapshot.return_value = SimpleNamespace(
        time=datetime(2024, 6, 1, tzinfo=UTC),
        portfolio_id="default",
        sharpe=1.2,
        drawdown=-0.05,
        exposures_json={"by_asset": {"VWCE": 1.0}, "by_sector": {"Global": 1.0}},
        hhi=None,
        beta=None,
        extended_json=None,
    )

    advisor = MagicMock()
    advisor.last_journal_entry = None
    advisor.advise.return_value = AdvisorProposal(
        proposal="Hold VWCE",
        rationale="Metrics acceptable",
        metric_references=[{"name": "sharpe", "value": 1.2}],
        confidence=0.75,
    )

    journal_entry = SimpleNamespace(
        id=99,
        date=date(2024, 6, 2),
        decision="Confirmed: Hold VWCE",
        reasoning_text="User accepted advisor proposal",
        outcome_json={"status": "accepted"},
        status="accepted",
        proposal_json=None,
    )
    journal = MagicMock()
    journal.save_entry.return_value = journal_entry
    journal.search_similar.return_value = [journal_entry]

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_market_agent] = lambda: market
    app.dependency_overrides[get_analytics_agent] = lambda: analytics
    app.dependency_overrides[get_advisor_agent] = lambda: advisor
    app.dependency_overrides[get_journal_agent] = lambda: journal

    # decisions/confirm also counts holdings via get_db_session — stub empty holdings.
    # metrics/advise require an existing portfolio row.
    from pis.api.deps import get_db_session
    from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio

    def _session():
        session = MagicMock()
        session.scalars.return_value.all.return_value = []
        session.scalar.return_value = 0
        session.get.return_value = Portfolio(
            id=DEFAULT_PORTFOLIO_ID,
            name="Default",
            base_currency="USD",
        )
        yield session

    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        fetch = client.post("/market/fetch", json={"ticker": "VWCE", "period": "1mo", "asset_type": "ETF"})
        metrics = client.get("/analytics/metrics/default")
        advise = client.post(
            "/advisor/advise",
            json={"portfolio_id": "default", "query_text": "Rebalance?"},
        )
        confirm = client.post(
            "/decisions/confirm",
            json={
                "decision": "Confirmed: Hold VWCE",
                "reasoning_text": "User accepted advisor proposal",
            },
        )
        search = client.get("/journal/search", params={"q": "hold vwce", "top_k": 1})

    assert fetch.status_code == 200 and fetch.json()["bars_stored"] == 2
    assert metrics.status_code == 200 and metrics.json()["sharpe"] == 1.2
    assert advise.status_code == 200 and advise.json()["proposal"]["proposal"] == "Hold VWCE"
    assert confirm.status_code == 200 and confirm.json()["journal_entry"]["id"] == 99
    assert confirm.json()["holdings_unchanged"] is True
    assert search.status_code == 200 and search.json()["results"][0]["id"] == 99

    market.fetch_and_store.assert_called_once()
    analytics.latest_snapshot.assert_called()
    advisor.advise.assert_called_once_with("default", "Rebalance?", persist=True)
    journal.save_entry.assert_called()
    journal.search_similar.assert_called_once_with("hold vwce", top_k=1)
