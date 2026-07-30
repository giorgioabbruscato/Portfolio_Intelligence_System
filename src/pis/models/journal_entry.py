"""Journal entry ORM model → table ``journal_entries`` (PGVector)."""

from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Date, DateTime, Enum, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pis.models.base import Base
from pis.models.enums import DecisionStatus

# Keep aligned with EmbeddingProvider dimensionality (OpenAI text-embedding-3-small).
EMBEDDING_DIMENSIONS = 1536


class JournalEntry(Base):
    """Persisted decision with vector embedding for similarity search."""

    __tablename__ = "journal_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    reasoning_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)
    outcome_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[DecisionStatus | None] = mapped_column(
        Enum(
            DecisionStatus,
            name="decision_status",
            native_enum=False,
            length=32,
        ),
        nullable=True,
    )
    proposal_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    portfolio_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
