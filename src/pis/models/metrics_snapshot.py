"""MetricsSnapshot ORM model → table ``metrics_snapshot`` (TimescaleDB)."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pis.models.base import Base


class MetricsSnapshot(Base):
    """Point-in-time portfolio risk metrics computed by Analytics."""

    __tablename__ = "metrics_snapshot"

    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    portfolio_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sharpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    drawdown: Mapped[float | None] = mapped_column(Float, nullable=True)
    exposures_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # Extended risk depth (§13): scalars + nested series/matrices from Analytics.
    hhi: Mapped[float | None] = mapped_column(Float, nullable=True)
    beta: Mapped[float | None] = mapped_column(Float, nullable=True)
    extended_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
