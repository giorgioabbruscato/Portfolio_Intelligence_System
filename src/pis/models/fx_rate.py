"""FxRate ORM model → table ``fx_rates`` (FX time series)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from pis.models.base import Base


class FxRate(Base):
    """FX quote: multiply an amount in ``from_currency`` by ``rate`` to get ``to_currency``.

    Example: ``from_currency=USD``, ``to_currency=EUR``, ``rate=0.92`` means
    ``1 USD = 0.92 EUR``.
    """

    __tablename__ = "fx_rates"
    __table_args__ = (
        UniqueConstraint(
            "time",
            "from_currency",
            "to_currency",
            name="uq_fx_rates_time_pair",
        ),
    )

    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    from_currency: Mapped[str] = mapped_column(String(8), primary_key=True)
    to_currency: Mapped[str] = mapped_column(String(8), primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
