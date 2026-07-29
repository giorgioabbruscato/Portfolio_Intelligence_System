"""Journal agent package — vector memory for decisions."""

from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    get_embedding_provider,
)

__all__ = [
    "EmbeddingProvider",
    "FakeEmbeddingProvider",
    "JournalAgent",
    "get_embedding_provider",
]
