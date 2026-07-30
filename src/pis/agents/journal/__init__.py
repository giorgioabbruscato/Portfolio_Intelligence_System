"""Journal agent package — vector memory for decisions."""

from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import (
    EmbeddingProvider,
    EmbeddingProviderConfigError,
    FakeEmbeddingProvider,
    OpenAIEmbeddingProvider,
    get_embedding_provider,
)

__all__ = [
    "EmbeddingProvider",
    "EmbeddingProviderConfigError",
    "FakeEmbeddingProvider",
    "JournalAgent",
    "OpenAIEmbeddingProvider",
    "get_embedding_provider",
]
