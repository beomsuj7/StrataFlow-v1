"""
Stock Data API Router
Endpoints for stock-related data (summary, quote, indicators, search, financials, corporate actions).

Thin controller -- 비즈니스 로직은 StockService로 위임한다.
"""
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from app.api.dependencies import get_stock_service, get_db_session
from app.api.schemas import (
    StockSummaryResponse,
    StockQuoteResponse,
    StockIndicatorsResponse,
    StockSearchResponse,
)
from app.infrastructure.security import RequireRead

logger = get_logger(__name__)

router = APIRouter(
    prefix="/stocks",
    tags=["Stocks"],
    dependencies=[Depends(RequireRead())],
)


# ============================================================================
# ENDPOINTS
# ============================================================================


@router.get(
    "/summary",
    response_model=List[StockSummaryResponse],
    summary="Get stock summaries",
    description="Get summary information for multiple stocks",
)
async def get_stocks_summary(
    symbols: List[str] = Query(..., description="List of stock symbols"),
    service=Depends(get_stock_service),
) -> List[StockSummaryResponse]:
    """여러 종목의 요약 정보를 조회한다."""
    results = await service.get_summaries(symbols)
    return [
        StockSummaryResponse(
            symbol=r.symbol,
            name=r.name,
            price=float(r.current_price) if r.current_price else 0.0,
            change=r.price_change.change,
            changePercent=r.price_change.change_percent,
            volume=r.volume,
            marketCap=float(r.market_cap) if r.market_cap else None,
            stockType=r.stock_type,
            market=r.market,
        )
        for r in results
    ]


@router.get(
    "/{symbol}/quote",
    response_model=StockQuoteResponse,
    summary="Get stock quote",
    description="Get detailed quote for a single stock",
)
async def get_stock_quote(
    symbol: str,
    service=Depends(get_stock_service),
) -> StockQuoteResponse:
    """종목 상세 시세를 조회한다."""
    q = await service.get_quote(symbol)
    pc = q.price_change
    return StockQuoteResponse(
        symbol=q.symbol,
        name=q.name,
        price=q.current_price,
        open=q.open_price,
        high=q.high_price,
        low=q.low_price,
        close=q.close_price,
        previousClose=q.previous_close,
        change=pc.change,
        changePercent=pc.change_percent,
        volume=q.volume,
        avgVolume=q.avg_volume,
        marketCap=q.market_cap,
        pe=None,
        eps=None,
        dividend=None,
        dividendYield=None,
        week52High=q.week_52_high,
        week52Low=q.week_52_low,
        timestamp=q.last_updated or "",
    )


@router.get(
    "/{symbol}/indicators",
    response_model=StockIndicatorsResponse,
    summary="Get stock technical indicators",
    description="Get technical indicators (SMA, etc.) for a stock",
)
async def get_stock_indicators(
    symbol: str,
    service=Depends(get_stock_service),
) -> StockIndicatorsResponse:
    """기술적 지표를 조회한다."""
    ind = await service.get_indicators(symbol)
    return StockIndicatorsResponse(
        symbol=ind.symbol,
        timestamp=ind.timestamp,
        sma_5=ind.sma_5,
        sma_20=ind.sma_20,
        sma_60=ind.sma_60,
        ema_12=None,
        ema_26=None,
        rsi=None,
        macd=None,
        macd_signal=None,
        macd_hist=None,
        bb_upper=None,
        bb_middle=None,
        bb_lower=None,
        atr=None,
        adx=None,
        obv=None,
        cci=None,
    )


@router.get(
    "/search",
    response_model=List[StockSearchResponse],
    summary="Search stocks",
    description="Search for stocks by symbol or name",
)
async def search_stocks(
    query: str = Query(..., min_length=1, description="Search query"),
    limit: int = Query(10, ge=1, le=100, description="Maximum results"),
    service=Depends(get_stock_service),
) -> List[StockSearchResponse]:
    """종목을 검색한다."""
    scored = await service.search(query, limit)
    return [
        StockSearchResponse(
            symbol=r.symbol,
            name=r.name,
            market=r.market,
            type=r.stock_type,
            score=score,
        )
        for r, score in scored
    ]


@router.get(
    "/{symbol}/financials",
    summary="Get stock financial data",
    description="Get quarterly and annual financial statements for a stock",
)
async def get_stock_financials(
    symbol: str,
    report_type: Optional[str] = Query(
        None, description="Filter by QUARTERLY or ANNUAL",
    ),
    limit: int = Query(
        8, description="Number of most recent periods to return", le=40,
    ),
    service=Depends(get_stock_service),
):
    """종목 재무제표를 조회한다."""
    return await service.get_financials(
        symbol, report_type=report_type, limit=limit,
    )


# ============================================================================
# EARNINGS SUMMARY SCHEMAS
# ============================================================================


class EarningsSummaryResponse(BaseModel):
    """Earnings summary for a stock in a given period."""
    symbol: str
    company: Optional[str] = None
    year: int
    quarter: int
    summary: Optional[str] = None
    source: Optional[str] = None
    generated_at: Optional[str] = None
    error: Optional[str] = None


# ============================================================================
# EARNINGS SUMMARY ENDPOINT
# ============================================================================


@router.get(
    "/{symbol}/earnings-summary",
    summary="Get earnings summary for a stock",
    description="Generate an AI-powered or structured financial summary for a stock quarter",
    response_model=EarningsSummaryResponse,
)
async def get_earnings_summary(
    symbol: str,
    year: int = Query(..., description="Fiscal year", ge=2000, le=2100),
    quarter: int = Query(..., description="Fiscal quarter 1-4", ge=1, le=4),
    db: AsyncSession = Depends(get_db_session),
):
    """종목 실적 요약을 반환한다 (LLM 가용 시 AI 요약, 미가용 시 구조화 데이터)."""
    from app.features.llm.earnings import EarningsSummarizer

    summarizer = EarningsSummarizer(session=db)
    try:
        result = await summarizer.summarize_earnings_call(
            symbol=symbol,
            company=symbol,  # Will be overridden by DB lookup
            year=year,
            quarter=quarter,
            source="DART",
        )
        return EarningsSummaryResponse(
            symbol=symbol,
            company=result.get("company", symbol),
            year=year,
            quarter=quarter,
            summary=result.get("summary"),
            source=result.get("source", "llm"),
            generated_at=result.get("generated_at"),
            error=result.get("error"),
        )
    except Exception as e:
        logger.error(f"Earnings summary error for {symbol}: {e}", exc_info=True)
        return EarningsSummaryResponse(
            symbol=symbol,
            year=year,
            quarter=quarter,
            error=str(e),
        )
    finally:
        await summarizer.close()


# ============================================================================
# CORPORATE ACTIONS SCHEMAS
# ============================================================================


class CorporateActionResponse(BaseModel):
    """Single corporate action item."""
    id: int
    symbol: str
    action_type: str
    ex_date: Optional[str] = None
    record_date: Optional[str] = None
    payment_date: Optional[str] = None
    split_ratio: Optional[float] = None
    dividend_amount: Optional[float] = None
    dividend_currency: Optional[str] = None
    stock_dividend_ratio: Optional[float] = None
    rights_ratio: Optional[float] = None
    subscription_price: Optional[float] = None
    bonus_ratio: Optional[float] = None
    adjustment_factor: Optional[float] = None
    is_processed: bool = False
    source: Optional[str] = None
    notes: Optional[str] = None

    class Config:
        from_attributes = True


class CorporateActionsListResponse(BaseModel):
    """List response for corporate actions."""
    symbol: str
    total: int
    actions: List[CorporateActionResponse]


# ============================================================================
# CORPORATE ACTIONS ENDPOINT
# ============================================================================


@router.get(
    "/{symbol}/corporate-actions",
    summary="Get corporate actions for a stock",
    description="Get dividend, split, rights issue history for a stock symbol",
    response_model=CorporateActionsListResponse,
)
async def get_stock_corporate_actions(
    symbol: str,
    action_type: Optional[str] = Query(
        None,
        description="Filter by type: SPLIT, REVERSE_SPLIT, DIVIDEND, STOCK_DIVIDEND, RIGHTS_ISSUE, BONUS_ISSUE",
    ),
    limit: int = Query(
        50, description="Maximum number of actions to return", le=200,
    ),
    db: AsyncSession = Depends(get_db_session),
):
    """종목의 기업 이벤트(배당, 분할 등) 이력을 조회한다."""
    from shared.database.repositories.corporate_actions_repo import CorporateActionsRepository
    from shared.database.models.enums import CorporateActionTypeDB

    repo = CorporateActionsRepository(db)

    type_filter = None
    if action_type:
        try:
            type_filter = [CorporateActionTypeDB(action_type)]
        except ValueError:
            pass

    actions = await repo.get_corporate_actions(
        symbol=symbol,
        action_types=type_filter,
    )

    # Limit results
    actions = actions[:limit]

    def _to_str(dt) -> Optional[str]:
        if dt is None:
            return None
        return dt.isoformat() if hasattr(dt, 'isoformat') else str(dt)

    def _to_float(val) -> Optional[float]:
        if val is None:
            return None
        return float(val)

    return CorporateActionsListResponse(
        symbol=symbol,
        total=len(actions),
        actions=[
            CorporateActionResponse(
                id=a.id,
                symbol=a.symbol,
                action_type=a.action_type if isinstance(a.action_type, str) else a.action_type.value,
                ex_date=_to_str(a.ex_date),
                record_date=_to_str(a.record_date),
                payment_date=_to_str(a.payment_date),
                split_ratio=_to_float(a.split_ratio),
                dividend_amount=_to_float(a.dividend_amount),
                dividend_currency=a.dividend_currency,
                stock_dividend_ratio=_to_float(a.stock_dividend_ratio),
                rights_ratio=_to_float(a.rights_ratio),
                subscription_price=_to_float(a.subscription_price),
                bonus_ratio=_to_float(a.bonus_ratio),
                adjustment_factor=_to_float(a.adjustment_factor),
                is_processed=a.is_processed,
                source=a.source,
                notes=a.notes,
            )
            for a in actions
        ],
    )


# ============================================================================
# DISCLOSURES (DART 공시 목록)
# ============================================================================


class DisclosureResponse(BaseModel):
    """Individual DART disclosure item"""
    id: int
    title: str
    url: Optional[str] = None
    source: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[str] = None


class DisclosureListResponse(BaseModel):
    """DART disclosure list response"""
    symbol: str
    total: int
    disclosures: List[DisclosureResponse]


@router.get(
    "/{symbol}/disclosures",
    response_model=DisclosureListResponse,
    summary="Get DART disclosures",
    description="종목의 DART 공시 목록을 조회한다.",
)
async def get_stock_disclosures(
    symbol: str,
    limit: int = Query(default=50, ge=1, le=200, description="Maximum disclosures"),
    db: AsyncSession = Depends(get_db_session),
) -> DisclosureListResponse:
    """Fetch stored DART disclosures for a stock symbol."""
    try:
        from shared.database.repositories.news_article_repo import NewsArticleRepository

        repo = NewsArticleRepository(db)
        rows = await repo.get_disclosures(symbol, limit=limit)

        disclosures = [
            DisclosureResponse(
                id=r.id,
                title=r.title,
                url=r.url,
                source=r.source,
                author=r.author,
                published_at=r.published_at.isoformat() if r.published_at else None,
            )
            for r in rows
        ]

        return DisclosureListResponse(
            symbol=symbol,
            total=len(disclosures),
            disclosures=disclosures,
        )
    except Exception as e:
        logger.error("Failed to fetch disclosures for %s: %s", symbol, e)
        return DisclosureListResponse(symbol=symbol, total=0, disclosures=[])


# ============================================================================
# Symbol Mapping Endpoints
# ============================================================================


class SymbolMappingResponse(BaseModel):
    """Single symbol mapping entry."""
    standard_code: str
    ticker_name: str
    isin_code: Optional[str] = None
    short_code: Optional[str] = None
    exchange: str
    market_type: Optional[str] = None
    dart_corp_code: Optional[str] = None
    is_active: bool


class SymbolMappingListResponse(BaseModel):
    """Paginated list of symbol mappings."""
    total: int
    mappings: List[SymbolMappingResponse]


@router.get(
    "/mappings/search",
    response_model=SymbolMappingListResponse,
    summary="Search symbol mappings",
    description="Search by stock name, code, or ISIN. Returns active mappings by default.",
)
async def search_symbol_mappings(
    q: str = Query(..., min_length=1, max_length=50, description="Search query"),
    active_only: bool = Query(True, description="Only active stocks"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    db: AsyncSession = Depends(get_db_session),
) -> SymbolMappingListResponse:
    """종목코드 매핑 검색 -- 이름.코드.ISIN 부분 일치."""
    from shared.database.repositories.symbol_mapping_repo import SymbolMappingRepository

    try:
        repo = SymbolMappingRepository(db)
        rows = await repo.search(q, active_only=active_only, limit=limit)

        mappings = [
            SymbolMappingResponse(
                standard_code=r.standard_code,
                ticker_name=r.ticker_name,
                isin_code=r.isin_code,
                short_code=r.short_code,
                exchange=r.exchange,
                market_type=r.market_type,
                dart_corp_code=r.dart_corp_code,
                is_active=r.is_active,
            )
            for r in rows
        ]

        return SymbolMappingListResponse(total=len(mappings), mappings=mappings)
    except Exception as e:
        logger.error("Symbol mapping search failed: %s", e)
        return SymbolMappingListResponse(total=0, mappings=[])


@router.get(
    "/mappings/{standard_code}",
    response_model=SymbolMappingResponse,
    summary="Get symbol mapping by code",
    description="Look up a single symbol mapping by its 6-digit standard code.",
)
async def get_symbol_mapping(
    standard_code: str,
    db: AsyncSession = Depends(get_db_session),
) -> SymbolMappingResponse:
    """종목코드 매핑 단건 조회."""
    from shared.database.repositories.symbol_mapping_repo import SymbolMappingRepository
    from fastapi import HTTPException

    repo = SymbolMappingRepository(db)
    mapping = await repo.get_by_standard_code(standard_code)
    if mapping is None:
        raise HTTPException(status_code=404, detail="Symbol mapping not found")

    return SymbolMappingResponse(
        standard_code=mapping.standard_code,
        ticker_name=mapping.ticker_name,
        isin_code=mapping.isin_code,
        short_code=mapping.short_code,
        exchange=mapping.exchange,
        market_type=mapping.market_type,
        dart_corp_code=mapping.dart_corp_code,
        is_active=mapping.is_active,
    )


# ============================================================================
# News Sentiment (종목별 뉴스 감성)
# ============================================================================


class StockSentimentItem(BaseModel):
    """News sentiment item for a stock."""
    id: int
    article_title: Optional[str] = None
    source: Optional[str] = None
    sentiment_score: Optional[float] = None
    sentiment_label: Optional[str] = None
    published_at: Optional[str] = None


class StockSentimentResponse(BaseModel):
    symbol: str
    sentiments: List[StockSentimentItem]
    total: int


@router.get(
    "/{symbol}/sentiment",
    response_model=StockSentimentResponse,
    summary="Get news sentiment for stock",
    description="특정 종목의 뉴스 감성 분석 결과를 조회한다.",
)
async def get_stock_sentiment(
    symbol: str,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
) -> StockSentimentResponse:
    """Fetch sentiment analysis results for a stock."""
    try:
        from shared.database.repositories.sentiment_repo import SentimentRepository

        repo = SentimentRepository(db)
        items = await repo.get_by_symbol(symbol, limit=limit)

        return StockSentimentResponse(
            symbol=symbol,
            sentiments=[
                StockSentimentItem(
                    id=s.id,
                    article_title=s.article_title,
                    source=s.source,
                    sentiment_score=float(s.sentiment_score) if s.sentiment_score else None,
                    sentiment_label=s.sentiment_label,
                    published_at=s.published_at.isoformat() if s.published_at else None,
                )
                for s in items
            ],
            total=len(items),
        )
    except Exception as e:
        logger.error("Failed to fetch sentiment for %s: %s", symbol, e)
        return StockSentimentResponse(symbol=symbol, sentiments=[], total=0)


# ============================================================================
# News Articles (종목별 뉴스 기사)
# ============================================================================


class StockNewsItem(BaseModel):
    id: int
    title: str
    url: Optional[str] = None
    source: Optional[str] = None
    category: Optional[str] = None
    sentiment_score: Optional[float] = None
    published_at: Optional[str] = None


class StockNewsResponse(BaseModel):
    symbol: str
    articles: List[StockNewsItem]
    total: int


@router.get(
    "/{symbol}/news",
    response_model=StockNewsResponse,
    summary="Get news articles for stock",
    description="특정 종목의 뉴스 기사 목록을 조회한다.",
)
async def get_stock_news(
    symbol: str,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
) -> StockNewsResponse:
    """Fetch news articles for a stock."""
    try:
        from shared.database.repositories.news_article_repo import NewsArticleRepository

        repo = NewsArticleRepository(db)
        items = await repo.get_by_symbol(symbol, limit=limit)

        return StockNewsResponse(
            symbol=symbol,
            articles=[
                StockNewsItem(
                    id=a.id,
                    title=a.title,
                    url=a.url,
                    source=a.source,
                    category=a.category,
                    sentiment_score=float(a.sentiment_score) if a.sentiment_score else None,
                    published_at=a.published_at.isoformat() if a.published_at else None,
                )
                for a in items
            ],
            total=len(items),
        )
    except Exception as e:
        logger.error("Failed to fetch news for %s: %s", symbol, e)
        return StockNewsResponse(symbol=symbol, articles=[], total=0)
