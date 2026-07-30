"""AlertEvent ORM model → table ``alert_events`` (breach notifications; never trade)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pis.models.base import Base
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID

if TYPE_CHECKING:
    from pis.models.alert_rule import AlertRule


class AlertEvent(Base):
    """Recorded threshold breach for an ``AlertRule``. Persist/notify only."""

    __tablename__ = "alert_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("alert_rules.id", name="fk_alert_events_rule_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    portfolio_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("portfolios.id", name="fk_alert_events_portfolio_id"),
        nullable=False,
        default=DEFAULT_PORTFOLIO_ID,
        server_default=DEFAULT_PORTFOLIO_ID,
        index=True,
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    details_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    rule: Mapped[AlertRule] = relationship("AlertRule", back_populates="events")
