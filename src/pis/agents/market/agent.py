"""MarketAgent: upsert assets and persist OHLCV / FX / news / fundamentals (no LLM)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from pis.agents.market.fetcher import OhlcvBar, PriceFetcher
from pis.agents.market.fundamentals_fetcher import (
    FundamentalsData,
    FundamentalsFetcher,
)
from pis.agents.market.fx_fetcher import FxFetcher, FxRateBar
from pis.agents.market.news_fetcher import NewsFetcher, NewsHeadline
from pis.models.asset import Asset
from pis.models.enums import AssetType
from pis.models.fundamentals_snapshot import FundamentalsSnapshot
from pis.models.fx_rate import FxRate
from pis.models.holding import Holding
from pis.models.market_price import MarketPrice
from pis.models.news_item import NewsItem
from pis.models.portfolio import Portfolio


class MarketAgent:
    """Fetch market data and keep assets / prices / FX / news / fundamentals in sync."""

    def __init__(
        self,
        session: Session,
        price_fetcher: PriceFetcher | None = None,
        fx_fetcher: FxFetcher | None = None,
        news_fetcher: NewsFetcher | None = None,
        fundamentals_fetcher: FundamentalsFetcher | None = None,
    ) -> None:
        self._session = session
        self._price_fetcher = price_fetcher
        self._fx_fetcher = fx_fetcher
        self._news_fetcher = news_fetcher
        self._fundamentals_fetcher = fundamentals_fetcher

    def upsert_asset(
        self,
        ticker: str,
        type: AssetType,
        *,
        currency: str = "USD",
        sector: str | None = None,
    ) -> Asset:
        """Create the asset if missing; return the existing row otherwise.

        Accepts any ``AssetType`` value (``ETF``, ``STOCK``, ``BOND``,
        ``CRYPTO``, ``CASH``). Ticker uniqueness is enforced by
        ``uq_assets_ticker``.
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

    def fetch_benchmark_for_portfolio(
        self,
        portfolio_id: str,
        period: str,
        *,
        asset_type: AssetType = AssetType.ETF,
        currency: str = "USD",
        sector: str | None = "Benchmark",
    ) -> list[MarketPrice]:
        """Fetch/store OHLCV for ``portfolios.benchmark_ticker``.

        Raises ``ValueError`` when the portfolio is missing or has no benchmark.
        """
        portfolio = self._session.get(Portfolio, portfolio_id)
        if portfolio is None:
            raise ValueError(f"portfolio not found: {portfolio_id!r}")
        ticker = (portfolio.benchmark_ticker or "").strip()
        if not ticker:
            raise ValueError(
                f"portfolio {portfolio_id!r} has no benchmark_ticker configured"
            )
        return self.fetch_and_store(
            ticker,
            period,
            asset_type=asset_type,
            currency=currency,
            sector=sector,
        )

    def fetch_and_store_fx(
        self,
        from_currency: str,
        to_currency: str,
        period: str,
    ) -> list[FxRate]:
        """Fetch FX via ``FxFetcher`` and upsert into ``fx_rates``."""
        if self._fx_fetcher is None:
            raise RuntimeError("MarketAgent requires a FxFetcher for fetch_and_store_fx")

        src = from_currency.strip().upper()
        dst = to_currency.strip().upper()
        if src == dst:
            raise ValueError("from_currency and to_currency must differ")

        bars = self._fx_fetcher.fetch_fx_rates(src, dst, period)
        return self._persist_fx_bars(src, dst, bars)

    def fetch_and_store_news(
        self,
        ticker: str,
        *,
        limit: int = 10,
    ) -> list[NewsItem]:
        """Fetch headlines via ``NewsFetcher`` and upsert into ``news_items``."""
        if self._news_fetcher is None:
            raise RuntimeError(
                "MarketAgent requires a NewsFetcher for fetch_and_store_news"
            )
        if limit < 1:
            raise ValueError("limit must be >= 1")

        normalized = ticker.strip().upper()
        headlines = self._news_fetcher.fetch_headlines(normalized, limit=limit)
        return self._persist_headlines(normalized, headlines)

    def fetch_and_store_news_for_portfolio(
        self,
        portfolio_id: str,
        *,
        limit: int = 10,
    ) -> list[NewsItem]:
        """Fetch/store headlines for every distinct ticker held in ``portfolio_id``.

        Raises ``ValueError`` when the portfolio is missing.
        """
        portfolio = self._session.get(Portfolio, portfolio_id)
        if portfolio is None:
            raise ValueError(f"portfolio not found: {portfolio_id!r}")

        tickers = list(
            self._session.scalars(
                select(Asset.ticker)
                .join(Holding, Holding.asset_id == Asset.id)
                .where(Holding.portfolio_id == portfolio_id)
                .order_by(Asset.ticker)
                .distinct()
            ).all()
        )
        stored: list[NewsItem] = []
        for ticker in tickers:
            stored.extend(self.fetch_and_store_news(ticker, limit=limit))
        return stored

    def fetch_and_store_fundamentals(self, ticker: str) -> FundamentalsSnapshot:
        """Fetch PE / sector via ``FundamentalsFetcher`` and upsert snapshot.

        When ``sector`` is present, also refreshes ``assets.sector`` if the
        ticker already exists (does not create assets).
        """
        if self._fundamentals_fetcher is None:
            raise RuntimeError(
                "MarketAgent requires a FundamentalsFetcher for "
                "fetch_and_store_fundamentals"
            )

        normalized = ticker.strip().upper()
        data = self._fundamentals_fetcher.fetch_fundamentals(normalized)
        return self._persist_fundamentals(normalized, data)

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

    def _persist_fx_bars(
        self,
        from_currency: str,
        to_currency: str,
        bars: list[FxRateBar],
    ) -> list[FxRate]:
        if not bars:
            return []

        rows = [
            {
                "time": bar.time,
                "from_currency": from_currency,
                "to_currency": to_currency,
                "rate": bar.rate,
            }
            for bar in bars
        ]
        stmt = insert(FxRate).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["time", "from_currency", "to_currency"],
            set_={"rate": stmt.excluded.rate},
        )
        self._session.execute(stmt)
        self._session.commit()

        return list(
            self._session.scalars(
                select(FxRate)
                .where(
                    FxRate.from_currency == from_currency,
                    FxRate.to_currency == to_currency,
                )
                .order_by(FxRate.time)
            ).all()
        )

    def _persist_headlines(
        self,
        ticker: str,
        headlines: list[NewsHeadline],
    ) -> list[NewsItem]:
        if not headlines:
            return []

        fetched_at = datetime.now(tz=UTC)
        rows = []
        for headline in headlines:
            published = headline.published_at
            if published is None:
                published = fetched_at
            elif published.tzinfo is None:
                published = published.replace(tzinfo=UTC)
            rows.append(
                {
                    "ticker": ticker,
                    "title": headline.title,
                    "published_at": published,
                    "source": headline.source,
                    "url": headline.url,
                    "summary": headline.summary,
                    "fetched_at": fetched_at,
                }
            )

        stmt = insert(NewsItem).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["ticker", "title", "published_at"],
            set_={
                "source": stmt.excluded.source,
                "url": stmt.excluded.url,
                "summary": stmt.excluded.summary,
                "fetched_at": stmt.excluded.fetched_at,
            },
        )
        self._session.execute(stmt)
        self._session.commit()

        titles = [row["title"] for row in rows]
        published_times = [row["published_at"] for row in rows]
        return list(
            self._session.scalars(
                select(NewsItem)
                .where(
                    NewsItem.ticker == ticker,
                    NewsItem.title.in_(titles),
                    NewsItem.published_at.in_(published_times),
                )
                .order_by(NewsItem.published_at.desc(), NewsItem.id)
            ).all()
        )

    def _persist_fundamentals(
        self,
        ticker: str,
        data: FundamentalsData,
    ) -> FundamentalsSnapshot:
        fetched_at = datetime.now(tz=UTC)
        sector = data.sector
        pe_ratio = data.pe_ratio

        stmt = insert(FundamentalsSnapshot).values(
            {
                "ticker": ticker,
                "pe_ratio": pe_ratio,
                "sector": sector,
                "fetched_at": fetched_at,
            }
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["ticker"],
            set_={
                "pe_ratio": stmt.excluded.pe_ratio,
                "sector": stmt.excluded.sector,
                "fetched_at": stmt.excluded.fetched_at,
            },
        )
        self._session.execute(stmt)

        if sector is not None:
            asset = self._session.scalar(select(Asset).where(Asset.ticker == ticker))
            if asset is not None:
                asset.sector = sector

        self._session.commit()

        snapshot = self._session.scalar(
            select(FundamentalsSnapshot).where(FundamentalsSnapshot.ticker == ticker)
        )
        assert snapshot is not None
        return snapshot
