"""EmbeddingProvider protocol and implementations for journal memory."""

from __future__ import annotations

import hashlib
import math
import struct
from typing import Protocol, runtime_checkable

from pis.models.journal_entry import EMBEDDING_DIMENSIONS


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Produces fixed-dimension embeddings for journal similarity search."""

    @property
    def dimensions(self) -> int:
        """Embedding vector length (must match ``journal_entries.embedding``)."""
        ...

    def embed(self, text: str) -> list[float]:
        """Return an embedding vector for ``text``."""
        ...


class FakeEmbeddingProvider:
    """Test double: returns a deterministic unit-ish vector of fixed size."""

    def __init__(self, dimensions: int = EMBEDDING_DIMENSIONS) -> None:
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        # Expand digest into ``dimensions`` floats in [-1, 1], then L2-normalize.
        values: list[float] = []
        seed = digest
        while len(values) < self._dimensions:
            seed = hashlib.sha256(seed).digest()
            for i in range(0, len(seed), 4):
                if len(values) >= self._dimensions:
                    break
                (unsigned,) = struct.unpack_from(">I", seed, i)
                values.append((unsigned / 0xFFFFFFFF) * 2.0 - 1.0)
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]


def get_embedding_provider(provider: str | None = None) -> EmbeddingProvider:
    """Build an embedding provider from ``provider`` name or ``EMBEDDING_PROVIDER`` env.

    Supported: ``fake`` (default for local/dev without API keys).
    """
    from pis.config import get_settings

    settings = get_settings()
    name = (provider or settings.embedding_provider or "fake").lower()
    if name == "fake":
        return FakeEmbeddingProvider()
    raise ValueError(f"unsupported embedding provider: {name!r}")
