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


def test_journal_patch_outcome_reflected_in_search() -> None:
    saved = SimpleNamespace(
        id=1,
        date=date(2024, 6, 1),
        decision="Hold VWCE",
        reasoning_text="Stay invested",
        outcome_json=None,
        status="accepted",
        proposal_json=None,
        portfolio_id=None,
    )
    new_outcome = {"status": "confirmed", "result": "no_trade"}
    updated = SimpleNamespace(
        id=1,
        date=date(2024, 6, 1),
        decision="Hold VWCE",
        reasoning_text="Stay invested",
        outcome_json=new_outcome,
        status="outcome_recorded",
        proposal_json=None,
        portfolio_id=None,
    )
    mock_agent = MagicMock()
    mock_agent.save_entry.return_value = saved
    mock_agent.update_outcome.return_value = updated
    mock_agent.search_similar.return_value = [updated]

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    mock_session = MagicMock()
    mock_session.get.return_value = saved

    def _db():
        yield mock_session

    from pis.api.deps import get_db_session

    app.dependency_overrides[get_db_session] = _db

    with TestClient(app) as client:
        create_resp = client.post(
            "/journal/entries",
            json={
                "decision": "Hold VWCE",
                "reasoning_text": "Stay invested",
                "entry_date": "2024-06-01",
            },
        )
        assert create_resp.status_code == 200
        entry_id = create_resp.json()["id"]

        patch_resp = client.patch(
            f"/journal/entries/{entry_id}/outcome",
            json={"outcome_json": new_outcome},
        )
        search_resp = client.get("/journal/search", params={"q": "stay invested", "top_k": 1})

    assert patch_resp.status_code == 200
    assert patch_resp.json()["outcome_json"] == new_outcome
    assert patch_resp.json()["status"] == "outcome_recorded"
    mock_agent.update_outcome.assert_called_once_with(entry_id, new_outcome)

    assert search_resp.status_code == 200
    assert search_resp.json()["results"][0]["outcome_json"] == new_outcome
    assert search_resp.json()["results"][0]["status"] == "outcome_recorded"


def test_journal_patch_outcome_missing_id_returns_404() -> None:
    mock_agent = MagicMock()
    mock_agent.update_outcome.side_effect = KeyError("journal entry not found: 99999")

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    mock_session = MagicMock()
    mock_session.get.return_value = None

    def _db():
        yield mock_session

    from pis.api.deps import get_db_session

    app.dependency_overrides[get_db_session] = _db

    with TestClient(app) as client:
        resp = client.patch(
            "/journal/entries/99999/outcome",
            json={"outcome_json": {"status": "confirmed"}},
        )

    assert resp.status_code == 404
    assert resp.json()["detail"] == "journal entry not found"
    mock_agent.update_outcome.assert_not_called()


def test_journal_patch_outcome_invalid_body_returns_422() -> None:
    mock_agent = MagicMock()
    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        missing_field = client.patch("/journal/entries/1/outcome", json={})
        not_object = client.patch(
            "/journal/entries/1/outcome",
            json={"outcome_json": "not-an-object"},
        )
        null_value = client.patch(
            "/journal/entries/1/outcome",
            json={"outcome_json": None},
        )
        array_value = client.patch(
            "/journal/entries/1/outcome",
            json={"outcome_json": [1, 2]},
        )

    assert missing_field.status_code == 422
    assert not_object.status_code == 422
    assert null_value.status_code == 422
    assert array_value.status_code == 422
    mock_agent.update_outcome.assert_not_called()
