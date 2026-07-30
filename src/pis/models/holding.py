"""Holding ORM model → table ``holdings``."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID


class Holding(Base):
    """Portfolio position linked to an ``Asset``, scoped by ``portfolio_id``."""

    __tablename__ = "holdings"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "asset_id",
            name="uq_holdings_portfolio_asset",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    portfolio_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default=DEFAULT_PORTFOLIO_ID,
        server_default=DEFAULT_PORTFOLIO_ID,
    )
    asset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    avg_cost: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    asset: Mapped[Asset] = relationship("Asset")
