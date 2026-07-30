"""Market API endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from pis.agents.market.agent import MarketAgent
from pis.agents.market.news_fetcher import FakeNewsFetcher
from pis.agents.market.yfinance_fetcher import YFinancePriceFetcher
from pis.api.deps import get_db_session, require_api_key
from pis.models.enums import AssetType

router = APIRouter(prefix="/market", tags=["market"])


class FetchPricesRequest(BaseModel):
    ticker: str = Field(..., min_length=1)
    period: str = Field(default="1mo", min_length=1)
    asset_type: AssetType = AssetType.STOCK


class FetchPricesResponse(BaseModel):
    ticker: str
    period: str
    bars_stored: int


class FetchNewsRequest(BaseModel):
    ticker: str | None = Field(default=None, min_length=1)
    portfolio_id: str | None = Field(default=None, min_length=1, max_length=64)
    limit: int = Field(default=10, ge=1, le=100)

    @model_validator(mode="after")
    def require_ticker_or_portfolio(self) -> FetchNewsRequest:
        has_ticker = bool(self.ticker and self.ticker.strip())
        has_portfolio = bool(self.portfolio_id and self.portfolio_id.strip())
        if has_ticker == has_portfolio:
            raise ValueError("provide exactly one of ticker or portfolio_id")
        return self


class FetchNewsResponse(BaseModel):
    ticker: str | None = None
    portfolio_id: str | None = None
    limit: int
    items_stored: int


def get_market_agent(session: Session = Depends(get_db_session)) -> MarketAgent:
    return MarketAgent(
        session,
        price_fetcher=YFinancePriceFetcher(),
        news_fetcher=FakeNewsFetcher(),
    )


@router.post(
    "/fetch",
    response_model=FetchPricesResponse,
    status_code=200,
    dependencies=[Depends(require_api_key)],
)
def fetch_prices(
    body: FetchPricesRequest,
    agent: Annotated[MarketAgent, Depends(get_market_agent)],
) -> FetchPricesResponse:
    stored = agent.fetch_and_store(
        body.ticker,
        body.period,
        asset_type=body.asset_type,
    )
    return FetchPricesResponse(
        ticker=body.ticker.strip().upper(),
        period=body.period,
        bars_stored=len(stored),
    )


@router.post(
    "/news/fetch",
    response_model=FetchNewsResponse,
    status_code=200,
    dependencies=[Depends(require_api_key)],
)
def fetch_news(
    body: FetchNewsRequest,
    agent: Annotated[MarketAgent, Depends(get_market_agent)],
) -> FetchNewsResponse:
    try:
        if body.ticker is not None and body.ticker.strip():
            ticker = body.ticker.strip().upper()
            stored = agent.fetch_and_store_news(ticker, limit=body.limit)
            return FetchNewsResponse(
                ticker=ticker,
                limit=body.limit,
                items_stored=len(stored),
            )
        portfolio_id = (body.portfolio_id or "").strip()
        stored = agent.fetch_and_store_news_for_portfolio(
            portfolio_id,
            limit=body.limit,
        )
        return FetchNewsResponse(
            portfolio_id=portfolio_id,
            limit=body.limit,
            items_stored=len(stored),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
