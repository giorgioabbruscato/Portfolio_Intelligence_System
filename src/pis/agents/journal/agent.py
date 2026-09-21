"""JournalAgent: embed and persist decisions for vector memory."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pis.agents.journal.embeddings import EmbeddingProvider, FakeEmbeddingProvider
from pis.models.enums import DecisionStatus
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
        status: DecisionStatus | None = None,
        proposal_json: dict[str, Any] | None = None,
        portfolio_id: str | None = None,
    ) -> JournalEntry:
        """Embed ``reasoning_text`` and insert a ``journal_entries`` row.

        Advisor proposals use ``status=DecisionStatus.PROPOSED`` and optional
        ``proposal_json`` (structured proposal + metric references). Status does
        not mutate holdings.
        """
        embedding = self._embeddings.embed(reasoning_text)
        entry = JournalEntry(
            date=entry_date or date.today(),
            decision=decision,
            reasoning_text=reasoning_text,
            embedding=embedding,
            outcome_json=outcome_json,
            status=status,
            proposal_json=proposal_json,
            portfolio_id=portfolio_id,
        )
        self._session.add(entry)
        self._session.commit()
        self._session.refresh(entry)
        return entry

    def list_entries(
        self,
        *,
        portfolio_id: str | None = None,
        portfolio_ids: Sequence[str] | None = None,
        include_unscoped: bool = False,
        status: DecisionStatus | None = None,
        start: date | None = None,
        end: date | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[JournalEntry]:
        """Return journal entries newest-first (``date`` desc, then ``id`` desc).

        Optional filters: ``portfolio_id`` / ``portfolio_ids`` (+ ``include_unscoped``),
        ``status``, inclusive ``start``/``end`` on ``date``. Optional ``limit`` /
        ``offset`` page the result (``limit=None`` = no cap, used by export).
        Does not mutate holdings.
        """
        if portfolio_id is not None and portfolio_ids is not None:
            raise ValueError("pass portfolio_id or portfolio_ids, not both")
        if offset < 0:
            raise ValueError("offset must be >= 0")
        if limit is not None and limit < 1:
            raise ValueError("limit must be >= 1")
        stmt = select(JournalEntry)
        if portfolio_id is not None:
            stmt = stmt.where(JournalEntry.portfolio_id == portfolio_id)
        elif portfolio_ids is not None:
            ids = list(portfolio_ids)
            if include_unscoped:
                if ids:
                    stmt = stmt.where(
                        or_(
                            JournalEntry.portfolio_id.in_(ids),
                            JournalEntry.portfolio_id.is_(None),
                        )
                    )
                else:
                    stmt = stmt.where(JournalEntry.portfolio_id.is_(None))
            elif ids:
                stmt = stmt.where(JournalEntry.portfolio_id.in_(ids))
            else:
                # Empty allow-list and no unscoped → no rows.
                stmt = stmt.where(JournalEntry.id.is_(None))
        if status is not None:
            stmt = stmt.where(JournalEntry.status == status)
        if start is not None:
            stmt = stmt.where(JournalEntry.date >= start)
        if end is not None:
            stmt = stmt.where(JournalEntry.date <= end)
        stmt = stmt.order_by(JournalEntry.date.desc(), JournalEntry.id.desc())
        if limit is not None:
            stmt = stmt.limit(limit)
        if offset:
            stmt = stmt.offset(offset)
        return list(self._session.scalars(stmt).all())

    def search_similar(
        self,
        query_text: str,
        top_k: int = 5,
        *,
        portfolio_id: str | None = None,
        portfolio_ids: Sequence[str] | None = None,
        include_unscoped: bool = False,
    ) -> list[JournalEntry]:
        """Return the ``top_k`` journal entries closest to ``query_text`` (cosine).

        Optional portfolio scope (API multi-user / single-portfolio filter):

        - ``portfolio_id`` — only that portfolio
        - ``portfolio_ids`` — entries whose ``portfolio_id`` is in the set
        - ``include_unscoped`` — also include rows with ``portfolio_id IS NULL``
          (legacy entries without a book). Ignored when ``portfolio_id`` is set.
        """
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        if portfolio_id is not None and portfolio_ids is not None:
            raise ValueError("pass portfolio_id or portfolio_ids, not both")
        query_embedding = self._embeddings.embed(query_text)
        stmt = select(JournalEntry)
        if portfolio_id is not None:
            stmt = stmt.where(JournalEntry.portfolio_id == portfolio_id)
        elif portfolio_ids is not None:
            ids = list(portfolio_ids)
            if include_unscoped:
                if ids:
                    stmt = stmt.where(
                        or_(
                            JournalEntry.portfolio_id.in_(ids),
                            JournalEntry.portfolio_id.is_(None),
                        )
                    )
                else:
                    stmt = stmt.where(JournalEntry.portfolio_id.is_(None))
            elif ids:
                stmt = stmt.where(JournalEntry.portfolio_id.in_(ids))
            else:
                # Empty allow-list and no unscoped → no rows.
                stmt = stmt.where(JournalEntry.id.is_(None))
        stmt = stmt.order_by(
            JournalEntry.embedding.cosine_distance(query_embedding)
        ).limit(top_k)
        return list(self._session.scalars(stmt).all())

    def update_outcome(
        self,
        entry_id: int,
        outcome_json: dict[str, Any],
    ) -> JournalEntry:
        """Update ``outcome_json`` and set status to ``outcome_recorded``.

        Does not mutate holdings. Typically follows accept (``accepted``) via
        ``PATCH /journal/entries/{id}/outcome``.
        """
        entry = self._session.get(JournalEntry, entry_id)
        if entry is None:
            raise KeyError(f"journal entry not found: {entry_id}")
        entry.outcome_json = outcome_json
        entry.status = DecisionStatus.OUTCOME_RECORDED
        self._session.commit()
        self._session.refresh(entry)
        return entry
