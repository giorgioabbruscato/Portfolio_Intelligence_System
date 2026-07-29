"""MarketAgent: upsert assets and persist OHLCV (no LLM)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from pis.agents.market.fetcher import OhlcvBar, PriceFetcher
from pis.models.asset import Asset
from pis.models.enums import AssetType
from pis.models.market_price import MarketPrice


class MarketAgent:
    """Fetch market data and keep ``assets`` / ``market_prices`` in sync."""

    def __init__(
        self,
        session: Session,
        price_fetcher: PriceFetcher | None = None,
    ) -> None:
        self._session = session
        self._price_fetcher = price_fetcher

    def upsert_asset(
        self,
        ticker: str,
        type: AssetType,
        *,
        currency: str = "USD",
        sector: str | None = None,
    ) -> Asset:
        """Create the asset if missing; return the existing row otherwise.

        Ticker uniqueness is enforced by ``uq_assets_ticker``.
        """
        normalized = ticker.strip().upper()
        existing = self._session.scalar(select(Asset).where(Asset.ticker == normalized))
        if existing is not None:
            return existing

        asset = Asset(
            ticker=normalized,
            type=type,
            currency=currency,
            sector=sector,
        )
        self._session.add(asset)
        self._session.commit()
        self._session.refresh(asset)
        return asset

    def fetch_and_store(
        self,
        ticker: str,
        period: str,
        *,
        asset_type: AssetType = AssetType.STOCK,
        currency: str = "USD",
        sector: str | None = None,
    ) -> list[MarketPrice]:
        """Fetch OHLCV via ``PriceFetcher`` and upsert into ``market_prices``."""
        if self._price_fetcher is None:
            raise RuntimeError("MarketAgent requires a PriceFetcher for fetch_and_store")

        asset = self.upsert_asset(
            ticker,
            asset_type,
            currency=currency,
            sector=sector,
        )
        bars = self._price_fetcher.fetch_ohlcv(asset.ticker, period)
        return self._persist_bars(asset.id, bars)

    def _persist_bars(self, asset_id: int, bars: list[OhlcvBar]) -> list[MarketPrice]:
        if not bars:
            return []

        rows = [
            {
                "time": bar.time,
                "asset_id": asset_id,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "volume": bar.volume,
            }
            for bar in bars
        ]
        stmt = insert(MarketPrice).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["time", "asset_id"],
            set_={
                "open": stmt.excluded.open,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "close": stmt.excluded.close,
                "volume": stmt.excluded.volume,
            },
        )
        self._session.execute(stmt)
        self._session.commit()

        return list(
            self._session.scalars(
                select(MarketPrice)
                .where(MarketPrice.asset_id == asset_id)
                .order_by(MarketPrice.time)
            ).all()
        )
