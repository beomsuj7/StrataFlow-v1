"""
Stock Query Repository -- SQLAlchemy Implementation

주식 조회 전용 리포지토리의 PostgreSQL 구현체.
기존 StockRepository의 raw SQL과 인라인 쿼리를 이 계층으로 이동하였다.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import desc, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models import StockModel, StockFinancialsModel

from app.domain.entities.stock_query import (
    StockQuoteDetail,
    StockSearchResultData,
    StockSummaryData,
    TechnicalIndicatorsData,
)
from shared.core.timezone import KST
from app.domain.repositories.stock_query_repository import (
    IStockQueryRepository,
)
logger = logging.getLogger(__name__)

class StockQueryRepository(IStockQueryRepository):
    """주식 조회 SQLAlchemy 구현체."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # get_summaries
    # ------------------------------------------------------------------

    async def get_summaries(
        self, symbols: list[str],
    ) -> list[StockSummaryData]:
        query = select(StockModel).where(StockModel.symbol.in_(symbols))
        result = await self._session.execute(query)
        stocks = result.scalars().all()

        return [
            StockSummaryData(
                symbol=s.symbol,
                name=s.name,
                current_price=s.current_price,
                previous_close=s.previous_close,
                volume=s.volume or 0,
                market_cap=s.market_cap,
                stock_type=s.stock_type or "COMMON",
                market=s.market or "",
            )
            for s in stocks
        ]

    # ------------------------------------------------------------------
    # get_quote
    # ------------------------------------------------------------------

    async def get_quote(self, symbol: str) -> Optional[StockQuoteDetail]:
        query = select(StockModel).where(StockModel.symbol == symbol)
        result = await self._session.execute(query)
        stock = result.scalars().first()

        if stock is None:
            return None

        # 52-week high/low from market_data
        w52_high = stock.high_price if stock.high_price else Decimal("0")
        w52_low = stock.low_price if stock.low_price else Decimal("0")

        try:
            query_52w = text("""
                SELECT
                    MAX(high) as week_52_high,
                    MIN(low) as week_52_low
                FROM market_data
                WHERE symbol = :symbol
                  AND timestamp >= NOW() - INTERVAL '52 weeks'
            """)
            result_52w = await self._session.execute(
                query_52w, {"symbol": symbol},
            )
            row = result_52w.fetchone()
            if row and row.week_52_high and row.week_52_low:
                w52_high = Decimal(str(row.week_52_high))
                w52_low = Decimal(str(row.week_52_low))
        except Exception as e:
            logger.warning("Failed to fetch 52-week range for %s: %s", symbol, e)

        return StockQuoteDetail(
            symbol=stock.symbol,
            name=stock.name or symbol,
            current_price=stock.current_price if stock.current_price else Decimal("0"),
            open_price=stock.open_price if stock.open_price else Decimal("0"),
            high_price=stock.high_price if stock.high_price else Decimal("0"),
            low_price=stock.low_price if stock.low_price else Decimal("0"),
            close_price=stock.close_price if stock.close_price else Decimal("0"),
            previous_close=stock.previous_close if stock.previous_close else Decimal("0"),
            volume=stock.volume or 0,
            avg_volume=getattr(stock, "average_volume", None) or stock.volume or 0,
            market_cap=stock.market_cap if stock.market_cap else None,
            week_52_high=w52_high,
            week_52_low=w52_low,
            last_updated=(
                stock.last_updated.isoformat()
                if getattr(stock, "last_updated", None)
                else datetime.now(KST).isoformat()
            ),
        )

    # ------------------------------------------------------------------
    # get_indicators_raw_prices / get_latest_indicator_timestamp
    # ------------------------------------------------------------------

    async def get_indicators_raw_prices(
        self, symbol: str, limit: int = 200,
    ) -> list[Decimal]:
        try:
            query = text("""
                SELECT close
                FROM market_data
                WHERE symbol = :symbol AND timeframe = '1d'
                ORDER BY timestamp DESC
                LIMIT :limit
            """)
            result = await self._session.execute(
                query, {"symbol": symbol, "limit": limit},
            )
            rows = result.fetchall()
        except Exception as exc:
            logger.error("Failed to fetch closing prices for %s: %s", symbol, exc)
            rows = []

        # 역순 (오래된->최신) 으로 반환
        return [r.close for r in reversed(rows)]

    async def get_latest_indicator_timestamp(
        self, symbol: str,
    ) -> Optional[str]:
        try:
            query = text("""
                SELECT timestamp
                FROM market_data
                WHERE symbol = :symbol AND timeframe = '1d'
                ORDER BY timestamp DESC
                LIMIT 1
            """)
            result = await self._session.execute(query, {"symbol": symbol})
            row = result.fetchone()
            if row and row.timestamp:
                return row.timestamp.isoformat()
        except Exception as e:
            logger.warning("Failed to fetch latest timestamp for %s: %s", symbol, e)
        return None

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------

    async def search(
        self, query: str, limit: int = 10,
    ) -> list[StockSearchResultData]:
        q_like = f"%{query}%"
        stmt = (
            select(StockModel)
            .where(
                StockModel.symbol.ilike(q_like)
                | StockModel.name.ilike(q_like)
            )
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        stocks = result.scalars().all()

        return [
            StockSearchResultData(
                symbol=s.symbol,
                name=s.name,
                market=s.market or "",
                stock_type=(
                    s.stock_type.lower()
                    if getattr(s, "stock_type", None)
                    else "common"
                ),
                volume=s.volume or 0,
                is_tradable=getattr(s, "is_tradable", True),
            )
            for s in stocks
        ]

    # ------------------------------------------------------------------
    # get_financials
    # ------------------------------------------------------------------

    async def get_financials(
        self,
        symbol: str,
        *,
        report_type: Optional[str] = None,
        limit: int = 8,
    ) -> list[dict]:
        query = select(StockFinancialsModel).where(
            StockFinancialsModel.symbol == symbol,
        )

        if report_type:
            query = query.where(
                StockFinancialsModel.report_type == report_type,
            )

        query = query.order_by(
            desc(StockFinancialsModel.report_date),
        ).limit(limit)

        result = await self._session.execute(query)
        financials = result.scalars().all()

        return [self._financial_to_dict(r) for r in financials]

    @staticmethod
    def _financial_to_dict(record) -> dict:
        """StockFinancialsModel -> dict 변환."""

        def _dec(val) -> Optional[float]:
            return float(val) if val is not None else None

        return {
            "symbol": record.symbol,
            "company_name": record.company_name,
            "fiscal_year": record.fiscal_year,
            "fiscal_quarter": record.fiscal_quarter,
            "report_date": (
                record.report_date.isoformat() if record.report_date else None
            ),
            "filing_date": (
                record.filing_date.isoformat() if record.filing_date else None
            ),
            "report_type": record.report_type,
            "currency": record.currency,
            "revenue": _dec(record.revenue),
            "operating_income": _dec(record.operating_income),
            "net_income": _dec(record.net_income),
            "ebitda": _dec(record.ebitda),
            "gross_profit": _dec(record.gross_profit),
            "eps": _dec(record.eps),
            "eps_diluted": _dec(record.eps_diluted),
            "shares_outstanding": _dec(record.shares_outstanding),
            "total_assets": _dec(record.total_assets),
            "total_liabilities": _dec(record.total_liabilities),
            "total_equity": _dec(record.total_equity),
            "cash_and_equivalents": _dec(record.cash_and_equivalents),
            "total_debt": _dec(record.total_debt),
            "operating_cash_flow": _dec(record.operating_cash_flow),
            "investing_cash_flow": _dec(record.investing_cash_flow),
            "financing_cash_flow": _dec(record.financing_cash_flow),
            "free_cash_flow": _dec(record.free_cash_flow),
            "capital_expenditure": _dec(record.capital_expenditure),
            "roe": _dec(record.roe),
            "roa": _dec(record.roa),
            "debt_to_equity_ratio": _dec(record.debt_to_equity_ratio),
            "current_ratio": _dec(record.current_ratio),
            "quick_ratio": _dec(record.quick_ratio),
            "operating_margin": _dec(record.operating_margin),
            "net_profit_margin": _dec(record.net_profit_margin),
            "revenue_growth_yoy": _dec(record.revenue_growth_yoy),
            "net_income_growth_yoy": _dec(record.net_income_growth_yoy),
            "eps_growth_yoy": _dec(record.eps_growth_yoy),
            "source": record.source,
            "is_audited": record.is_audited,
            "is_consolidated": record.is_consolidated,
            "is_restated": record.is_restated,
            "notes": record.notes,
        }
