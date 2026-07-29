"""Tests for EmbeddingProvider protocol and fake implementation."""

from pis.agents.journal.embeddings import EmbeddingProvider, FakeEmbeddingProvider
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
