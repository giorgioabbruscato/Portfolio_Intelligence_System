"""JournalAgent: embed and persist decisions for vector memory."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.agents.journal.embeddings import EmbeddingProvider, FakeEmbeddingProvider
from pis.models.journal_entry import JournalEntry


class JournalAgent:
    """Save and search journal entries with embeddings (PGVector)."""

    def __init__(
        self,
        session: Session,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self._session = session
        self._embeddings = embedding_provider or FakeEmbeddingProvider()

    def save_entry(
        self,
        decision: str,
        reasoning_text: str,
        outcome_json: dict[str, Any] | None = None,
        *,
        entry_date: date | None = None,
    ) -> JournalEntry:
        """Embed ``reasoning_text`` and insert a ``journal_entries`` row."""
        embedding = self._embeddings.embed(reasoning_text)
        entry = JournalEntry(
            date=entry_date or date.today(),
            decision=decision,
            reasoning_text=reasoning_text,
            embedding=embedding,
            outcome_json=outcome_json,
        )
        self._session.add(entry)
        self._session.commit()
        self._session.refresh(entry)
        return entry

    def search_similar(self, query_text: str, top_k: int = 5) -> list[JournalEntry]:
        """Return the ``top_k`` journal entries closest to ``query_text`` (cosine)."""
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        query_embedding = self._embeddings.embed(query_text)
        return list(
            self._session.scalars(
                select(JournalEntry)
                .order_by(JournalEntry.embedding.cosine_distance(query_embedding))
                .limit(top_k)
            ).all()
        )

    def update_outcome(
        self,
        entry_id: int,
        outcome_json: dict[str, Any],
    ) -> JournalEntry:
        """Update ``outcome_json`` after the user decision / realized outcome."""
        entry = self._session.get(JournalEntry, entry_id)
        if entry is None:
            raise KeyError(f"journal entry not found: {entry_id}")
        entry.outcome_json = outcome_json
        self._session.commit()
        self._session.refresh(entry)
        return entry
