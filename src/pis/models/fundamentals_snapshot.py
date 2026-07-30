"""FundamentalsSnapshot ORM model → table ``fundamentals_snapshots`` (Advisor context)."""

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from pis.models.base import Base


class FundamentalsSnapshot(Base):
    """Persisted PE / sector snapshot for a ticker (Market fetch; no LLM)."""

    __tablename__ = "fundamentals_snapshots"
    __table_args__ = (
        UniqueConstraint("ticker", name="uq_fundamentals_snapshots_ticker"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    pe_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    sector: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
