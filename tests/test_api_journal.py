"""Tests for journal API with mocked JournalAgent / embeddings."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.api.routes_journal import get_journal_agent
from pis.config import get_settings


def test_journal_save_and_search_with_mock_agent() -> None:
    saved = SimpleNamespace(
        id=1,
        date=date(2024, 6, 1),
        decision="Hold VWCE",
        reasoning_text="Stay invested",
        outcome_json=None,
    )
    mock_agent = MagicMock()
    mock_agent.save_entry.return_value = saved
    mock_agent.search_similar.return_value = [saved]

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        create_resp = client.post(
            "/journal/entries",
            json={
                "decision": "Hold VWCE",
                "reasoning_text": "Stay invested",
                "entry_date": "2024-06-01",
            },
        )
        search_resp = client.get("/journal/search", params={"q": "hold etf", "top_k": 1})

    assert create_resp.status_code == 200
    assert create_resp.json()["decision"] == "Hold VWCE"
    mock_agent.save_entry.assert_called_once()

    assert search_resp.status_code == 200
    assert search_resp.json()["results"][0]["id"] == 1
    mock_agent.search_similar.assert_called_once_with("hold etf", top_k=1)
