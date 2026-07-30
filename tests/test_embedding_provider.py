"""Tests for EmbeddingProvider protocol, fake/OpenAI implementations, and factory."""

from typing import Any

import pytest

from pis.agents.journal.embeddings import (
    EmbeddingProvider,
    EmbeddingProviderConfigError,
    FakeEmbeddingProvider,
    OpenAIEmbeddingProvider,
    get_embedding_provider,
)
from pis.models.journal_entry import EMBEDDING_DIMENSIONS


def test_fake_provider_satisfies_protocol() -> None:
    provider: EmbeddingProvider = FakeEmbeddingProvider()
    assert isinstance(provider, EmbeddingProvider)


def test_fake_provider_returns_fixed_dimension_vector() -> None:
    provider = FakeEmbeddingProvider()
    vector = provider.embed("Hold VWCE — volatility within band")
    assert provider.dimensions == EMBEDDING_DIMENSIONS
    assert len(vector) == EMBEDDING_DIMENSIONS
    assert all(isinstance(x, float) for x in vector)
    # Deterministic for the same text.
    assert provider.embed("Hold VWCE — volatility within band") == vector
    # Different text → different embedding.
    assert provider.embed("Buy more AAPL") != vector


def test_openai_provider_returns_expected_length_with_mock_http() -> None:
    expected = [0.01] * EMBEDDING_DIMENSIONS
    calls: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def fake_post(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        calls.append((url, headers, payload))
        return {"data": [{"embedding": expected, "index": 0}]}

    provider: EmbeddingProvider = OpenAIEmbeddingProvider(
        api_key="sk-test",
        post_json=fake_post,
    )
    vector = provider.embed("Hold cash until drawdown eases")
    assert len(vector) == EMBEDDING_DIMENSIONS
    assert vector == expected
    assert provider.dimensions == EMBEDDING_DIMENSIONS
    assert len(calls) == 1
    assert calls[0][2]["dimensions"] == EMBEDDING_DIMENSIONS
    assert calls[0][2]["input"] == "Hold cash until drawdown eases"
    assert calls[0][1]["Authorization"] == "Bearer sk-test"


def test_openai_provider_rejects_wrong_dimension_from_api() -> None:
    def fake_post(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return {"data": [{"embedding": [0.1, 0.2], "index": 0}]}

    provider = OpenAIEmbeddingProvider(api_key="sk-test", post_json=fake_post)
    with pytest.raises(EmbeddingProviderConfigError, match="length"):
        provider.embed("x")


def test_get_embedding_provider_fake_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "fake")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provider = get_embedding_provider()
    assert isinstance(provider, FakeEmbeddingProvider)
    assert len(provider.embed("hello")) == EMBEDDING_DIMENSIONS


def test_get_embedding_provider_openai_without_key_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(EmbeddingProviderConfigError, match="OPENAI_API_KEY"):
        get_embedding_provider()


def test_get_embedding_provider_openai_with_key_returns_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    provider = get_embedding_provider()
    assert isinstance(provider, OpenAIEmbeddingProvider)
    assert provider.dimensions == EMBEDDING_DIMENSIONS


def test_get_embedding_provider_openai_explicit_without_key_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "fake")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(EmbeddingProviderConfigError, match="OPENAI_API_KEY"):
        get_embedding_provider("openai")
