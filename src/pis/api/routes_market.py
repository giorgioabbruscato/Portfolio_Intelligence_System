"""Market API endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from pis.agents.market.agent import MarketAgent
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


def get_market_agent(session: Session = Depends(get_db_session)) -> MarketAgent:
    return MarketAgent(session, price_fetcher=YFinancePriceFetcher())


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
