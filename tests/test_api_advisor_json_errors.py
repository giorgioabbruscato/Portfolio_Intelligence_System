"""§32.3 Verifica: malformed Advisor LLM JSON → HTTP 422/502, never 500."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda

from pis.agents.advisor.agent import (
    AdvisorAgent,
    AdvisorJsonParseError,
    AdvisorProposalValidationError,
)
from pis.agents.advisor.context import AdvisorContext
from pis.api.deps import API_KEY_HEADER, get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.config import Settings
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key="secret-key",
        pis_env="development",
        pis_allow_open_api=False,
    )


class _StubContextBuilder:
    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "VWCE", "quantity": 10.0}],
            metrics={"sharpe": 1.1, "drawdown": -0.03, "exposures_json": {}},
            similar_journal_entries=[],
        )


def _portfolio_session() -> MagicMock:
    portfolio = Portfolio(
        id=DEFAULT_PORTFOLIO_ID,
        name="Default",
        base_currency="USD",
    )
    session = MagicMock()
    session.get.return_value = portfolio
    session.scalar.return_value = 0
    return session


def _client(agent: AdvisorAgent | MagicMock) -> TestClient:
    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=_settings(), engine=MagicMock())
    app.dependency_overrides[get_advisor_agent] = lambda: agent
    app.dependency_overrides[get_db_session] = _session
    return TestClient(app)


def _post_advise(client: TestClient):
    return client.post(
        "/advisor/advise",
        headers={API_KEY_HEADER: "secret-key"},
        json={"portfolio_id": "default", "query_text": "Should I rebalance?"},
    )


def test_advise_malformed_llm_text_returns_502_not_500() -> None:
    """Verifica: testo LLM malformato → status controllato non 500."""
    agent = AdvisorAgent(
        session=MagicMock(),
        llm=RunnableLambda(lambda _prompt: "not json — here is a prose answer"),
        context_builder=_StubContextBuilder(),
    )
    with _client(agent) as client:
        response = _post_advise(client)

    assert response.status_code == 502
    assert response.status_code != 500
    assert "JSON" in response.json()["detail"]


def test_advise_schema_invalid_json_returns_422_not_500() -> None:
    """Valid JSON that fails AdvisorProposal → 422, not 500."""
    agent = AdvisorAgent(
        session=MagicMock(),
        llm=RunnableLambda(
            lambda _prompt: json.dumps({"proposal": "", "rationale": "x"})
        ),
        context_builder=_StubContextBuilder(),
    )
    with _client(agent) as client:
        response = _post_advise(client)

    assert response.status_code == 422
    assert response.status_code != 500
    assert "validation" in response.json()["detail"].lower()


def test_advise_typed_parse_error_maps_to_502() -> None:
    mock_agent = MagicMock()
    mock_agent.advise.side_effect = AdvisorJsonParseError("LLM output is not valid JSON")
    with _client(mock_agent) as client:
        response = _post_advise(client)
    assert response.status_code == 502
    mock_agent.advise.assert_called_once()


def test_advise_typed_validation_error_maps_to_422() -> None:
    mock_agent = MagicMock()
    mock_agent.advise.side_effect = AdvisorProposalValidationError(
        "AdvisorProposal validation failed"
    )
    with _client(mock_agent) as client:
        response = _post_advise(client)
    assert response.status_code == 422


def test_docs_api_and_agents_document_advisor_json_errors() -> None:
    api = Path("docs/api.md").read_text(encoding="utf-8")
    agents = Path("docs/agents.md").read_text(encoding="utf-8")
    guide = Path("docs/user-guide.md").read_text(encoding="utf-8")
    assert "| `POST` | `/advisor/advise`" in api
    assert "HTTP 422" in api
    assert "HTTP 502" in api or "**502**" in api
    assert "AdvisorJsonParseError" in api or "malformed" in api.lower()
    assert "422" in agents and "502" in agents
    assert "fence" in agents.lower() or "JSON mode" in agents
    assert "422" in guide and "502" in guide
