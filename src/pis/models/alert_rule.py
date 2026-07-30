"""AlertRule ORM model → table ``alert_rules`` (notify thresholds; never trade)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pis.models.base import Base
from pis.models.enums import AlertMetric, AlertOperator
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID

if TYPE_CHECKING:
    from pis.models.alert_event import AlertEvent


class AlertRule(Base):
    """User-defined threshold on a portfolio metric. Breach → notify only."""

    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    portfolio_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("portfolios.id", name="fk_alert_rules_portfolio_id"),
        nullable=False,
        default=DEFAULT_PORTFOLIO_ID,
        server_default=DEFAULT_PORTFOLIO_ID,
        index=True,
    )
    metric: Mapped[AlertMetric] = mapped_column(
        Enum(
            AlertMetric,
            name="alert_metric",
            native_enum=False,
            length=32,
        ),
        nullable=False,
    )
    operator: Mapped[AlertOperator] = mapped_column(
        Enum(
            AlertOperator,
            name="alert_operator",
            native_enum=False,
            length=8,
        ),
        nullable=False,
    )
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    events: Mapped[list[AlertEvent]] = relationship(
        "AlertEvent",
        back_populates="rule",
        cascade="all, delete-orphan",
    )
