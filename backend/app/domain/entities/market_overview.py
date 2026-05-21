"""
Market Overview Domain Entities & Pure Functions

Value Objects:
  - IndexData: single market index
  - StockMoverData: gainer / loser / most-active entry
  - SentimentData: market sentiment + Fear & Greed index
  - MarketOverviewData: composite overview

Pure Functions:
  - compute_price_change: price change and change%
  - build_index_data: ORM fields -> IndexData
  - build_stock_mover_data: ORM fields -> StockMoverData
  - compute_sentiment: up/down/total -> SentimentData
  - build_market_overview: composite builder
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# -- Constants --------------------------------------------------

BULLISH_THRESHOLD = 55.0
BEARISH_THRESHOLD = 55.0
DEFAULT_FEAR_GREED = 50


# -- Value Objects ----------------------------------------------

@dataclass(frozen=True)
class PriceChange:
    """Price change data (reusable sub-VO).

    change is Decimal (monetary delta); change_percent is float (ratio).
    """
    change: Decimal
    change_percent: float


@dataclass(frozen=True)
class IndexData:
    """Single market index data.

    value/change are Decimal (monetary); change_percent is float (ratio).
    """
    name: str
    code: str
    value: Decimal
    change: Decimal
    change_percent: float
    timestamp: str


@dataclass(frozen=True)
class StockMoverData:
    """Stock mover (gainers / losers / most-active).

    price/change/market_cap are Decimal (monetary); change_percent is float (ratio).
    """
    symbol: str
    name: str
    price: Decimal
    change: Decimal
    change_percent: float
    volume: int
    market_cap: Optional[Decimal] = None
    stock_type: str = "COMMON"
    market: str = ""


@dataclass(frozen=True)
class SentimentData:
    """Market sentiment aggregation."""
    overall: str  # "bullish" | "bearish" | "neutral"
    bullish_percent: float
    bearish_percent: float
    neutral_percent: float
    fear_greed_index: int
    updated_at: str


@dataclass(frozen=True)
class MarketOverviewData:
    """Complete market overview composite."""
    indices: List[IndexData]
    top_gainers: List[StockMoverData]
    top_losers: List[StockMoverData]
    most_active: List[StockMoverData]
    sentiment: SentimentData
    updated_at: str


# -- Pure Functions ---------------------------------------------

def compute_price_change(
    current_price: Optional[Decimal],
    previous_close: Optional[Decimal],
) -> PriceChange:
    """Compute absolute change and change percentage.

    Returns PriceChange(Decimal("0"), 0.0) when data is insufficient.
    All monetary values are Decimal -- never float.
    """
    if current_price is None or previous_close is None or previous_close == Decimal("0"):
        return PriceChange(change=Decimal("0"), change_percent=0.0)
    change = current_price - previous_close
    pct = float(change / previous_close * 100)
    return PriceChange(change=round(change, 2), change_percent=round(pct, 2))


def build_index_data(
    *,
    name: str,
    symbol: str,
    current_price: Optional[Decimal],
    previous_close: Optional[Decimal],
    last_updated: Optional[str],
) -> IndexData:
    """Build IndexData from raw stock fields."""
    pc = compute_price_change(current_price, previous_close)
    return IndexData(
        name=name,
        code=symbol,
        value=current_price if current_price is not None else Decimal("0"),
        change=pc.change,
        change_percent=pc.change_percent,
        timestamp=last_updated or _now_kst().isoformat(),
    )


def build_stock_mover_data(
    *,
    symbol: str,
    name: str,
    current_price: Optional[Decimal],
    previous_close: Optional[Decimal],
    volume: Optional[int],
    market_cap: Optional[Decimal],
    stock_type: str = "COMMON",
    market: str = "",
) -> StockMoverData:
    """Build StockMoverData from raw stock fields."""
    price = current_price if current_price is not None else Decimal("0")
    pc = compute_price_change(current_price, previous_close)
    return StockMoverData(
        symbol=symbol,
        name=name,
        price=price,
        change=pc.change,
        change_percent=pc.change_percent,
        volume=volume or 0,
        market_cap=market_cap,
        stock_type=stock_type,
        market=market,
    )


def compute_sentiment(
    total: int,
    up: int,
    down: int,
    news_sentiment_avg: float = 0.5,
    news_count: int = 0,
) -> SentimentData:
    """Compute market sentiment from stock up/down counts + news sentiment.

    Blends stock price movements (60%) with news sentiment (40%)
    when news articles are available. Returns neutral defaults when total is 0.
    """
    now_iso = _now_kst().isoformat()

    if total == 0 and news_count == 0:
        return SentimentData(
            overall="neutral",
            bullish_percent=0.0,
            bearish_percent=0.0,
            neutral_percent=0.0,
            fear_greed_index=DEFAULT_FEAR_GREED,
            updated_at=now_iso,
        )

    # Stock-based sentiment
    if total > 0:
        neutral = total - up - down
        stock_bp = round(up / total * 100, 1)
        stock_brp = round(down / total * 100, 1)
        stock_np = round(neutral / total * 100, 1)
    else:
        stock_bp = 0.0
        stock_brp = 0.0
        stock_np = 0.0

    # News-based sentiment (sentiment_score: 0=negative, 0.5=neutral, 1=positive)
    if news_count >= 5:
        news_bp = round(max(0.0, (news_sentiment_avg - 0.5) * 200), 1)  # 0~100
        news_brp = round(max(0.0, (0.5 - news_sentiment_avg) * 200), 1)  # 0~100
        news_np = round(max(0.0, 100 - news_bp - news_brp), 1)

        # Blend: 60% stock, 40% news
        bp = round(stock_bp * 0.6 + news_bp * 0.4, 1)
        brp = round(stock_brp * 0.6 + news_brp * 0.4, 1)
        np_ = round(100 - bp - brp, 1)
    else:
        bp = stock_bp
        brp = stock_brp
        np_ = stock_np

    if bp > BULLISH_THRESHOLD:
        overall = "bullish"
    elif brp > BEARISH_THRESHOLD:
        overall = "bearish"
    else:
        overall = "neutral"

    # Fear & Greed Index: (bullish% - bearish% + 100) / 2 -> 0-100 scale
    fear_greed = max(0, min(100, int((bp - brp + 100) / 2)))

    return SentimentData(
        overall=overall,
        bullish_percent=bp,
        bearish_percent=brp,
        neutral_percent=np_,
        fear_greed_index=fear_greed,
        updated_at=now_iso,
    )


def build_market_overview(
    *,
    indices: List[IndexData],
    top_gainers: List[StockMoverData],
    top_losers: List[StockMoverData],
    most_active: List[StockMoverData],
    sentiment: SentimentData,
) -> MarketOverviewData:
    """Build composite market overview."""
    return MarketOverviewData(
        indices=indices,
        top_gainers=top_gainers,
        top_losers=top_losers,
        most_active=most_active,
        sentiment=sentiment,
        updated_at=_now_kst().isoformat(),
    )
