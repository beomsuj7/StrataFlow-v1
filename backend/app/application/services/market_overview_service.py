"""
Market Overview Application Service

Orchestrates market overview use cases:
  - Market overview (composite)
  - Market indices
  - Top gainers / losers / most active
  - Market sentiment
  - KIS real-time rankings (fluctuation, volume, market cap)

Depends on IMarketOverviewRepository (DI) and optionally TradingService for KIS API.
"""
from __future__ import annotations

from typing import List, Optional

from shared.core.logger import get_logger

from app.domain.entities.market_overview import (
    IndexData,
    MarketOverviewData,
    SentimentData,
    StockMoverData,
    build_index_data,
    build_market_overview,
    build_stock_mover_data,
    compute_sentiment,
)
from app.domain.repositories.market_overview_repository import (
    IMarketOverviewRepository,
    StockRow,
)

logger = get_logger(__name__)


class MarketOverviewService:
    """Application-layer service for market overview endpoints."""

    def __init__(
        self,
        repo: IMarketOverviewRepository,
        trading_service=None,
    ) -> None:
        self._repo = repo
        self._trading = trading_service

    # -- Indices --------------------------------------------
    async def get_indices(self) -> List[IndexData]:
        """Fetch market indices and build domain objects."""
        rows = await self._repo.fetch_indices()
        return [
            build_index_data(
                name=r.name,
                symbol=r.symbol,
                current_price=r.current_price,
                previous_close=r.previous_close,
                last_updated=r.last_updated,
            )
            for r in rows
        ]

    # -- Gainers --------------------------------------------
    async def get_top_gainers(self, limit: int = 10, period: str = "1d") -> List[StockMoverData]:
        rows = await self._repo.fetch_top_gainers(limit, period)
        return [self._row_to_mover(r) for r in rows]

    # -- Losers ---------------------------------------------
    async def get_top_losers(self, limit: int = 10, period: str = "1d") -> List[StockMoverData]:
        rows = await self._repo.fetch_top_losers(limit, period)
        return [self._row_to_mover(r) for r in rows]

    # -- Most Active ----------------------------------------
    async def get_most_active(self, limit: int = 10, period: str = "1d") -> List[StockMoverData]:
        rows = await self._repo.fetch_most_active(limit, period)
        return [self._row_to_mover(r) for r in rows]

    # -- Sentiment ------------------------------------------
    async def get_sentiment(self) -> SentimentData:
        counts = await self._repo.fetch_sentiment_counts()
        return compute_sentiment(
            counts.total, counts.up, counts.down,
            news_sentiment_avg=counts.news_sentiment_avg,
            news_count=counts.news_count,
        )

    # -- Overview (composite) -------------------------------
    async def get_overview(self) -> MarketOverviewData:
        """Composite: indices + gainers + losers + active + sentiment."""
        indices = await self.get_indices()
        gainers = await self.get_top_gainers(limit=5)
        losers = await self.get_top_losers(limit=5)
        active = await self.get_most_active(limit=5)
        sentiment = await self.get_sentiment()
        return build_market_overview(
            indices=indices,
            top_gainers=gainers,
            top_losers=losers,
            most_active=active,
            sentiment=sentiment,
        )

    # -- Helpers --------------------------------------------
    @staticmethod
    def _row_to_mover(r: StockRow) -> StockMoverData:
        return build_stock_mover_data(
            symbol=r.symbol,
            name=r.name,
            current_price=r.current_price,
            previous_close=r.previous_close,
            volume=r.volume,
            market_cap=r.market_cap,
            stock_type=r.stock_type or "COMMON",
            market=r.market or "",
        )

    # ==================================================================
    # KIS-enriched endpoints (require trading_service injection)
    # ==================================================================

    async def get_kis_top_gainers(self, limit: int = 10) -> Optional[List[dict]]:
        """Fetch top gainers from KIS fluctuation ranking API."""
        if not self._trading:
            return None
        try:
            data = await self._trading.get_fluctuation_rank(sort_code="0")
            items = data.get("output", [])[:limit]
            return [
                {
                    "symbol": item.get("mksc_shrn_iscd", item.get("stck_shrn_iscd", "")),
                    "name": item.get("hts_kor_isnm", ""),
                    "price": item.get("stck_prpr", "0"),
                    "change_rate": item.get("prdy_ctrt", "0"),
                    "volume": item.get("acml_vol", "0"),
                }
                for item in items
            ]
        except Exception as exc:
            logger.warning("KIS fluctuation rank (gainers) failed: %s", exc)
            return None

    async def get_kis_top_losers(self, limit: int = 10) -> Optional[List[dict]]:
        """Fetch top losers from KIS fluctuation ranking API."""
        if not self._trading:
            return None
        try:
            data = await self._trading.get_fluctuation_rank(sort_code="1")
            items = data.get("output", [])[:limit]
            return [
                {
                    "symbol": item.get("mksc_shrn_iscd", item.get("stck_shrn_iscd", "")),
                    "name": item.get("hts_kor_isnm", ""),
                    "price": item.get("stck_prpr", "0"),
                    "change_rate": item.get("prdy_ctrt", "0"),
                    "volume": item.get("acml_vol", "0"),
                }
                for item in items
            ]
        except Exception as exc:
            logger.warning("KIS fluctuation rank (losers) failed: %s", exc)
            return None

    async def get_kis_most_active(self, limit: int = 10) -> Optional[List[dict]]:
        """Fetch most active stocks from KIS volume ranking API."""
        if not self._trading:
            return None
        try:
            data = await self._trading.get_volume_rank()
            items = data.get("output", [])[:limit]
            return [
                {
                    "symbol": item.get("mksc_shrn_iscd", item.get("stck_shrn_iscd", "")),
                    "name": item.get("hts_kor_isnm", ""),
                    "price": item.get("stck_prpr", "0"),
                    "volume": item.get("acml_vol", "0"),
                    "turnover": item.get("acml_tr_pbmn", "0"),
                }
                for item in items
            ]
        except Exception as exc:
            logger.warning("KIS volume rank failed: %s", exc)
            return None

    async def get_kis_market_cap_leaders(self, limit: int = 10) -> Optional[List[dict]]:
        """Fetch market cap leaders from KIS ranking API."""
        if not self._trading:
            return None
        try:
            data = await self._trading.get_market_cap_rank()
            items = data.get("output", [])[:limit]
            return [
                {
                    "symbol": item.get("mksc_shrn_iscd", item.get("stck_shrn_iscd", "")),
                    "name": item.get("hts_kor_isnm", ""),
                    "price": item.get("stck_prpr", "0"),
                    "market_cap": item.get("stck_avls", "0"),
                }
                for item in items
            ]
        except Exception as exc:
            logger.warning("KIS market cap rank failed: %s", exc)
            return None

    # ==================================================================
    # Redis-cached KIS data (populated by Crawler)
    # ==================================================================

    @staticmethod
    async def _get_redis_kis_cache(key: str) -> Optional[dict]:
        """Read KIS data from Redis (populated by Crawler scheduler)."""
        try:
            from shared.core.redis_client import get_redis
            import orjson
            redis = await get_redis()
            raw = await redis.get(key)
            if raw:
                return orjson.loads(raw)
        except Exception:
            pass
        return None

    async def get_cached_rankings(self) -> Optional[dict]:
        """Get pre-collected ranking data from Redis cache."""
        return await self._get_redis_kis_cache("kis:market:rankings")

    async def get_cached_investor_data(self) -> Optional[dict]:
        """Get pre-collected investor/program trading data from Redis cache."""
        return await self._get_redis_kis_cache("kis:market:investor")

    async def get_cached_market_info(self) -> Optional[dict]:
        """Get pre-collected index/market info from Redis cache."""
        return await self._get_redis_kis_cache("kis:market:info")

    async def get_kis_indices(self) -> Optional[List[dict]]:
        """Fetch real-time index prices from KIS API."""
        if not self._trading:
            return None
        try:
            indices = []
            for code, name in [("0001", "KOSPI"), ("1001", "KOSDAQ"), ("2001", "KOSPI200")]:
                data = await self._trading.get_index_price(code)
                output = data.get("output", {})
                if output:
                    indices.append({
                        "name": name,
                        "code": code,
                        "price": output.get("bstp_nmix_prpr", "0"),
                        "change": output.get("bstp_nmix_prdy_vrss", "0"),
                        "change_rate": output.get("bstp_nmix_prdy_ctrt", "0"),
                    })
            return indices if indices else None
        except Exception as exc:
            logger.warning("KIS index price failed: %s", exc)
            return None

    async def get_kis_sector_indices(self) -> Optional[List[dict]]:
        """Fetch sector/industry index prices from KIS API (업종별 지수)."""
        if not self._trading:
            return None
        try:
            data = await self._trading.get_index_categories()
            items = data.get("output", [])
            return [
                {
                    "sector": item.get("hts_kor_isnm", ""),
                    "code": item.get("bstp_cls_code", ""),
                    "price": item.get("bstp_nmix_prpr", "0"),
                    "change_rate": item.get("bstp_nmix_prdy_ctrt", "0"),
                }
                for item in items
            ] if items else None
        except Exception as exc:
            logger.warning("KIS sector indices failed: %s", exc)
            return None
