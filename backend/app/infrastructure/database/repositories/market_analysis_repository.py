"""
Market Analysis Repository -- SQLAlchemy Implementation

Concrete infrastructure implementation of IMarketAnalysisRepository.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models.market import MarketDataModel
from shared.database.models.stock import StockModel

from app.domain.repositories.market_analysis_repository import IMarketAnalysisRepository
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class MarketAnalysisRepository(IMarketAnalysisRepository):
    """SQLAlchemy-based market analysis data access."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    async def fetch_close_prices(
        self,
        symbols: List[str],
        period_days: int,
        timeframe: str = "1d",
    ) -> Dict[str, List[Decimal]]:
        # Use naive datetime for 'timestamp without time zone' columns
        cutoff = _now_kst() - timedelta(days=period_days)

        result = await self._session.execute(
            select(
                MarketDataModel.symbol,
                MarketDataModel.timestamp,
                MarketDataModel.close,
            )
            .where(
                and_(
                    MarketDataModel.symbol.in_(symbols),
                    MarketDataModel.timeframe == timeframe,
                    MarketDataModel.timestamp >= cutoff,
                )
            )
            .order_by(MarketDataModel.symbol, MarketDataModel.timestamp)
        )
        rows = result.all()

        price_map: Dict[str, List[Decimal]] = {s: [] for s in symbols}
        for symbol, _ts, close in rows:
            if symbol in price_map:
                price_map[symbol].append(close)

        # Fallback: for symbols with no OHLCV data, use stocks.current_price
        # and stocks.previous_close so heatmap still renders a value.
        empty_symbols = [s for s, prices in price_map.items() if len(prices) < 2]
        if empty_symbols:
            stock_result = await self._session.execute(
                select(
                    StockModel.symbol,
                    StockModel.current_price,
                    StockModel.previous_close,
                ).where(StockModel.symbol.in_(empty_symbols))
            )
            for sym, cur_price, prev_close in stock_result.all():
                if cur_price is not None and prev_close is not None:
                    price_map[sym] = [prev_close, cur_price]
                elif cur_price is not None:
                    price_map[sym] = [cur_price, cur_price]

        return price_map

    # ------------------------------------------------------------------
    async def fetch_available_symbols(
        self,
        period_days: int,
        min_data_points: int,
        timeframe: str = "1d",
    ) -> List[str]:
        # Use naive datetime for 'timestamp without time zone' columns
        cutoff = _now_kst() - timedelta(days=period_days)

        result = await self._session.execute(
            select(MarketDataModel.symbol)
            .where(
                and_(
                    MarketDataModel.timeframe == timeframe,
                    MarketDataModel.timestamp >= cutoff,
                )
            )
            .group_by(MarketDataModel.symbol)
            .having(func.count(MarketDataModel.id) >= min_data_points)
        )
        return [row[0] for row in result.all()]
