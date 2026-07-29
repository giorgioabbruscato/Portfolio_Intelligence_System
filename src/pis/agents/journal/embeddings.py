"""EmbeddingProvider protocol and implementations for journal memory."""

from __future__ import annotations

import hashlib
import json
import math
import struct
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

from pis.models.journal_entry import EMBEDDING_DIMENSIONS

OpenAIPostJson = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


class EmbeddingProviderConfigError(ValueError):
    """Raised when embedding provider settings are missing or invalid."""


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


def _default_openai_post_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
) -> dict[str, Any]:
    """POST JSON to OpenAI embeddings API via stdlib urllib."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise EmbeddingProviderConfigError(
            f"OpenAI embeddings HTTP {exc.code}: {detail}"
        ) from exc
    except urllib.error.URLError as exc:
        raise EmbeddingProviderConfigError(
            f"OpenAI embeddings request failed: {exc.reason}"
        ) from exc
    return json.loads(body)


class OpenAIEmbeddingProvider:
    """OpenAI embeddings adapter aligned to ``EMBEDDING_DIMENSIONS``."""

    def __init__(
        self,
        api_key: str,
        *,
        dimensions: int = EMBEDDING_DIMENSIONS,
        model: str = "text-embedding-3-small",
        api_url: str = "https://api.openai.com/v1/embeddings",
        post_json: OpenAIPostJson | None = None,
    ) -> None:
        if not api_key.strip():
            raise EmbeddingProviderConfigError(
                "OPENAI_API_KEY is required for OpenAIEmbeddingProvider"
            )
        self._api_key = api_key
        self._dimensions = dimensions
        self._model = model
        self._api_url = api_url
        self._post_json = post_json or _default_openai_post_json

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed(self, text: str) -> list[float]:
        payload: dict[str, Any] = {
            "model": self._model,
            "input": text,
            "dimensions": self._dimensions,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        data = self._post_json(self._api_url, headers, payload)
        try:
            vector = list(data["data"][0]["embedding"])
        except (KeyError, IndexError, TypeError) as exc:
            raise EmbeddingProviderConfigError(
                "unexpected OpenAI embeddings response shape"
            ) from exc
        if len(vector) != self._dimensions:
            raise EmbeddingProviderConfigError(
                f"OpenAI embedding length {len(vector)} != expected {self._dimensions}"
            )
        return [float(x) for x in vector]


def get_embedding_provider(provider: str | None = None) -> EmbeddingProvider:
    """Build an embedding provider from ``provider`` name or ``EMBEDDING_PROVIDER`` env.

    Supported: ``fake`` (default), ``openai`` (requires ``OPENAI_API_KEY``).
    """
    from pis.config import get_settings

    settings = get_settings()
    name = (provider or settings.embedding_provider or "fake").lower().strip()
    if name == "fake":
        return FakeEmbeddingProvider()
    if name == "openai":
        api_key = (settings.openai_api_key or "").strip()
        if not api_key:
            raise EmbeddingProviderConfigError(
                "OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai"
            )
        return OpenAIEmbeddingProvider(api_key=api_key)
    raise ValueError(f"unsupported embedding provider: {name!r}")
