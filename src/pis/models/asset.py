"""Asset ORM model → table ``assets``."""

from sqlalchemy import Enum, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from pis.models.base import Base
from pis.models.enums import AssetType


class Asset(Base):
    """Tradable instrument (ETF or stock)."""

    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("ticker", name="uq_assets_ticker"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(32), nullable=False)
    type: Mapped[AssetType] = mapped_column(
        Enum(AssetType, name="asset_type", native_enum=False, length=16),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    sector: Mapped[str | None] = mapped_column(String(64), nullable=True)
