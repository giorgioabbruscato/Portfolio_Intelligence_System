"""Portfolio ORM model → table ``portfolios``."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from pis.models.base import Base

DEFAULT_PORTFOLIO_ID = "default"


class Portfolio(Base):
    """Named portfolio entity (base currency, cash, benchmark); scopes holdings/metrics."""

    __tablename__ = "portfolios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    base_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    cash_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    benchmark_ticker: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        default=None,
    )
    owner_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_portfolios_owner_user_id"),
        nullable=True,
        index=True,
        default=None,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
