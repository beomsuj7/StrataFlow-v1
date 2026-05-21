"""
Market Overview Repository -- SQLAlchemy Implementation

Concrete infrastructure implementation of IMarketOverviewRepository.
"""
from __future__ import annotations

from typing import List

from sqlalchemy import case, desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models import StockModel, StockTypeDB
from shared.database.models.market import MarketDataModel

from app.domain.repositories.market_overview_repository import (
    IMarketOverviewRepository,
    SentimentCounts,
    StockRow,
)

_PERIOD_DAYS = {"1d": 1, "1w": 7, "1m": 30}


class MarketOverviewRepository(IMarketOverviewRepository):
    """SQLAlchemy-based market overview data access."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    def _to_row(self, model: StockModel) -> StockRow:
        return StockRow(
            symbol=model.symbol,
            name=model.name,
            current_price=model.current_price,
            previous_close=model.previous_close,
            volume=model.volume,
            market_cap=model.market_cap,
            last_updated=model.last_updated.isoformat() if model.last_updated else None,
            stock_type=model.stock_type,
            market=model.market,
        )

    def _to_row_with_hist(self, model: StockModel, hist_close) -> StockRow:
        """Build StockRow but override previous_close with historical close."""
        return StockRow(
            symbol=model.symbol,
            name=model.name,
            current_price=model.current_price,
            previous_close=hist_close,
            volume=model.volume,
            market_cap=model.market_cap,
            last_updated=model.last_updated.isoformat() if model.last_updated else None,
            stock_type=model.stock_type,
            market=model.market,
        )

    def _to_row_with_volume(self, model: StockModel, total_volume: int) -> StockRow:
        """Build StockRow but override volume with aggregated total."""
        return StockRow(
            symbol=model.symbol,
            name=model.name,
            current_price=model.current_price,
            previous_close=model.previous_close,
            volume=total_volume,
            market_cap=model.market_cap,
            last_updated=model.last_updated.isoformat() if model.last_updated else None,
            stock_type=model.stock_type,
            market=model.market,
        )

    # ------------------------------------------------------------------
    async def fetch_indices(self) -> List[StockRow]:
        result = await self._session.execute(
            select(StockModel)
            .where(StockModel.stock_type == StockTypeDB.INDEX)
            .where(StockModel.is_tradable == True)  # noqa: E712
        )
        return [self._to_row(m) for m in result.scalars().all()]

    # ------------------------------------------------------------------
    async def _historical_close_subquery(self, days: int):
        """Subquery: most recent close price per symbol from N+ days ago."""
        # Rank rows per symbol by timestamp desc, pick the first one that's >= N days old
        ranked = (
            select(
                MarketDataModel.symbol,
                MarketDataModel.close,
                func.row_number()
                    .over(
                        partition_by=MarketDataModel.symbol,
                        order_by=MarketDataModel.timestamp.desc(),
                    )
                    .label("rn"),
            )
            .where(MarketDataModel.timeframe == "1d")
            .where(MarketDataModel.timestamp <= func.now() - text(f"INTERVAL '{days} days'"))
            .subquery()
        )
        return select(ranked.c.symbol, ranked.c.close).where(ranked.c.rn == 1).subquery()

    # ------------------------------------------------------------------
    async def fetch_top_gainers(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        if period == "1d":
            result = await self._session.execute(
                select(StockModel)
                .where(StockModel.is_tradable == True)  # noqa: E712
                .where(StockModel.stock_type != StockTypeDB.INDEX)
                .where(StockModel.current_price.isnot(None))
                .where(StockModel.previous_close.isnot(None))
                .where(StockModel.previous_close > 0)
                .where(StockModel.current_price > StockModel.previous_close)
                .order_by(
                    desc(
                        (StockModel.current_price - StockModel.previous_close)
                        / StockModel.previous_close
                    )
                )
                .limit(limit)
            )
            return [self._to_row(m) for m in result.scalars().all()]

        days = _PERIOD_DAYS.get(period, 7)
        hist = await self._historical_close_subquery(days)
        stmt = (
            select(StockModel, hist.c.close.label("hist_close"))
            .join(hist, StockModel.symbol == hist.c.symbol)
            .where(StockModel.is_tradable == True)  # noqa: E712
            .where(StockModel.stock_type != StockTypeDB.INDEX)
            .where(StockModel.current_price.isnot(None))
            .where(hist.c.close > 0)
            .where(StockModel.current_price > hist.c.close)
            .order_by(
                desc(
                    (StockModel.current_price - hist.c.close) / hist.c.close
                )
            )
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        rows = result.all()
        return [self._to_row_with_hist(stock, hist_close) for stock, hist_close in rows]

    # ------------------------------------------------------------------
    async def fetch_top_losers(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        if period == "1d":
            result = await self._session.execute(
                select(StockModel)
                .where(StockModel.is_tradable == True)  # noqa: E712
                .where(StockModel.stock_type != StockTypeDB.INDEX)
                .where(StockModel.current_price.isnot(None))
                .where(StockModel.previous_close.isnot(None))
                .where(StockModel.previous_close > 0)
                .where(StockModel.current_price < StockModel.previous_close)
                .order_by(
                    (StockModel.current_price - StockModel.previous_close)
                    / StockModel.previous_close
                )
                .limit(limit)
            )
            return [self._to_row(m) for m in result.scalars().all()]

        days = _PERIOD_DAYS.get(period, 7)
        hist = await self._historical_close_subquery(days)
        stmt = (
            select(StockModel, hist.c.close.label("hist_close"))
            .join(hist, StockModel.symbol == hist.c.symbol)
            .where(StockModel.is_tradable == True)  # noqa: E712
            .where(StockModel.stock_type != StockTypeDB.INDEX)
            .where(StockModel.current_price.isnot(None))
            .where(hist.c.close > 0)
            .where(StockModel.current_price < hist.c.close)
            .order_by(
                (StockModel.current_price - hist.c.close) / hist.c.close
            )
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        rows = result.all()
        return [self._to_row_with_hist(stock, hist_close) for stock, hist_close in rows]

    # ------------------------------------------------------------------
    async def fetch_most_active(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        if period == "1d":
            result = await self._session.execute(
                select(StockModel)
                .where(StockModel.is_tradable == True)  # noqa: E712
                .where(StockModel.stock_type != StockTypeDB.INDEX)
                .where(StockModel.volume.isnot(None))
                .where(StockModel.current_price.isnot(None))
                .order_by(desc(StockModel.volume))
                .limit(limit)
            )
            return [self._to_row(m) for m in result.scalars().all()]

        # For 1w/1m: sum volume from market_data over the period
        days = _PERIOD_DAYS.get(period, 7)
        vol_sub = (
            select(
                MarketDataModel.symbol,
                func.sum(MarketDataModel.volume).label("total_volume"),
            )
            .where(MarketDataModel.timeframe == "1d")
            .where(MarketDataModel.timestamp >= func.now() - text(f"INTERVAL '{days} days'"))
            .group_by(MarketDataModel.symbol)
            .subquery()
        )
        stmt = (
            select(StockModel, vol_sub.c.total_volume)
            .join(vol_sub, StockModel.symbol == vol_sub.c.symbol)
            .where(StockModel.is_tradable == True)  # noqa: E712
            .where(StockModel.stock_type != StockTypeDB.INDEX)
            .where(StockModel.current_price.isnot(None))
            .order_by(desc(vol_sub.c.total_volume))
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        rows = result.all()
        return [self._to_row_with_volume(stock, int(total_vol)) for stock, total_vol in rows]

    # ------------------------------------------------------------------
    async def fetch_sentiment_counts(self) -> SentimentCounts:
        # Stock price-based sentiment
        result = await self._session.execute(
            select(
                func.count().label("total"),
                func.sum(
                    case(
                        (StockModel.current_price > StockModel.previous_close, 1),
                        else_=0,
                    )
                ).label("up"),
                func.sum(
                    case(
                        (StockModel.current_price < StockModel.previous_close, 1),
                        else_=0,
                    )
                ).label("down"),
            )
            .where(StockModel.is_tradable == True)  # noqa: E712
            .where(StockModel.stock_type != StockTypeDB.INDEX)
            .where(StockModel.current_price.isnot(None))
            .where(StockModel.previous_close.isnot(None))
        )
        row = result.first()
        total = row.total if row and row.total else 0
        up = (row.up or 0) if row else 0
        down = (row.down or 0) if row else 0

        # News sentiment from recent articles (last 24 hours)
        news_result = await self._session.execute(
            text("""
                SELECT AVG(sentiment_score) as avg_score, COUNT(*) as cnt
                FROM news_articles
                WHERE sentiment_score IS NOT NULL
                  AND published_at > NOW() - INTERVAL '24 hours'
            """)
        )
        news_row = news_result.first()
        news_avg = float(news_row.avg_score) if news_row and news_row.avg_score else 0.5
        news_count = int(news_row.cnt) if news_row and news_row.cnt else 0

        return SentimentCounts(
            total=total, up=up, down=down,
            news_sentiment_avg=news_avg, news_count=news_count,
        )
