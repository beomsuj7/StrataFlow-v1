"""
AI API Router

Endpoints for LLM-powered intelligence features:
- Market insights generation
- Stock recommendations
- News sentiment analysis
- News summarization
- Trade decision explanation (order history + contextual LLM)

Implements Project Goal #3: LLM-based decision support system.
"""

import dataclasses
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.ai_service import AIService, MarketInsight, StockRecommendationResult
from app.application.services.ai_analysis_service import SentimentHistoryStore
from app.api.dependencies import get_ai_service, get_sentiment_store, get_order_repository, get_db_session
from app.api.dependencies import get_daily_briefing_generator
from app.infrastructure.security import RequireRead
from app.domain.entities.ai_analysis import (
    build_article_sentiment_details,
    build_stock_analysis,
    count_article_sentiments,
    determine_overall_sentiment,
    score_opportunities,
)
from shared.core.timezone import KST
from shared.core.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/ai", tags=["AI"], dependencies=[Depends(RequireRead())])


# =====================================
# Request/Response Schemas
# =====================================

class MarketInsightRequest(BaseModel):
    """Request for market insight generation"""
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "symbols": ["005930", "000660", "035720"],
                    "lookback_hours": 24
                },
                {
                    "lookback_hours": 72
                }
            ]
        },
    )

    symbols: Optional[List[str]] = Field(
        None,
        description="Optional list of stock symbols to focus on"
    )
    lookback_hours: int = Field(
        24,
        ge=1,
        le=168,
        description="Hours of historical data to analyze (1-168)"
    )


class MarketInsightResponse(BaseModel):
    """Market insight response"""
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "sentiment": "BULLISH",
                "sentiment_score": 65,
                "market_summary": "Tech sector showing strong momentum with positive earnings reports...",
                "key_sectors": [{"name": "Technology", "momentum": "high"}],
                "opportunities": [{"symbol": "005930", "reason": "Strong fundamentals"}],
                "risk_factors": ["Global inflation concerns"],
                "short_term_strategy": "Focus on tech and semiconductor stocks",
                "generated_at": "2026-02-04T10:30:00Z",
                "model_name": "claude-3-5-sonnet-20241022"
            }
        },
    )

    sentiment: str = Field(..., description="Overall market sentiment: BULLISH, BEARISH, or NEUTRAL")
    sentiment_score: int = Field(..., ge=-100, le=100, description="Sentiment score (-100 to 100)")
    market_summary: str = Field(..., description="AI-generated market summary")
    key_sectors: List[dict] = Field(..., description="Top performing sectors")
    opportunities: List[dict] = Field(..., description="Investment opportunities identified")
    risk_factors: List[str] = Field(..., description="Key risk factors")
    short_term_strategy: str = Field(..., description="Recommended short-term strategy")
    generated_at: str = Field(..., description="ISO timestamp of generation")
    model_name: str = Field(..., description="LLM model used for generation")


class StockRecommendationRequest(BaseModel):
    """Request for stock recommendations"""
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "strategy": "growth",
                    "risk_tolerance": "high",
                    "budget": 50000000,
                    "symbols": ["005930", "000660", "035720", "051910"]
                },
                {
                    "strategy": "dividend",
                    "risk_tolerance": "low",
                    "budget": 100000000
                }
            ]
        },
    )

    strategy: str = Field(
        "growth",
        description="Investment strategy: growth, value, dividend, momentum"
    )
    risk_tolerance: str = Field(
        "medium",
        description="Risk tolerance: low, medium, high"
    )
    budget: float = Field(
        10000000,
        gt=0,
        description="Investment budget in KRW"
    )
    symbols: Optional[List[str]] = Field(
        None,
        description="Optional symbol pool to choose from"
    )


class StockRecommendationResponse(BaseModel):
    """Stock recommendation response"""
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "recommendations": [
                    {
                        "symbol": "005930",
                        "name": "Samsung Electronics",
                        "allocation_pct": 40.0,
                        "allocation_krw": 20000000,
                        "reason": "Strong semiconductor business, AI chip demand"
                    }
                ],
                "strategy": "growth",
                "risk_tolerance": "high",
                "budget": 50000000,
                "summary": "Recommended portfolio focuses on tech leaders with AI exposure",
                "generated_at": "2026-02-04T10:30:00Z"
            }
        },
    )

    recommendations: List[dict] = Field(..., description="List of recommended stocks with analysis")
    strategy: str = Field(..., description="Strategy used for recommendations")
    risk_tolerance: str = Field(..., description="Risk tolerance level applied")
    budget: float = Field(..., description="Investment budget in KRW")
    summary: str = Field(..., description="AI-generated summary of recommendations")
    generated_at: str = Field(..., description="ISO timestamp of generation")


class NewsSentimentResponse(BaseModel):
    """News sentiment analysis response"""
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "overall_sentiment": "BULLISH",
                "aggregate_scores": {"positive": 15, "neutral": 5, "negative": 3},
                "articles_analyzed": 23,
                "detailed_sentiments": [
                    {
                        "article_id": "123",
                        "title": "?�성?�자 ?�적 ?�조",
                        "sentiment": "BULLISH",
                        "score": 85
                    }
                ]
            }
        },
    )

    overall_sentiment: str = Field(..., description="Aggregated sentiment: BULLISH, BEARISH, or NEUTRAL")
    aggregate_scores: dict = Field(..., description="Sentiment scores by category")
    articles_analyzed: int = Field(..., ge=0, description="Number of articles analyzed")
    detailed_sentiments: List[dict] = Field(..., description="Per-article sentiment details")


class EntityExtractionRequest(BaseModel):
    """Request for entity extraction from text"""
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "text": "삼성전자와 SK하이닉스가 반도체 시장을 주도하고 있다.",
                    "max_entities": 10
                },
                {
                    "text": "현대자동차의 전기차 판매가 급증했으며, LG에너지솔루션도 좋은 실적을 기록했다.",
                    "max_entities": 5
                }
            ]
        },
    )

    text: str = Field(..., min_length=1, description="Text to extract stock entities from")
    max_entities: int = Field(10, ge=1, le=50, description="Maximum number of entities to return")


class EntityExtractionResponse(BaseModel):
    """Entity extraction response"""
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entities": [
                    {
                        "detected_name": "삼성전자",
                        "stock_code": "005930",
                        "stock_name": "삼성전자보통주",
                        "confidence": 1.0,
                        "match_type": "exact"
                    },
                    {
                        "detected_name": "SK하이닉스",
                        "stock_code": "000660",
                        "stock_name": "SK하이닉스",
                        "confidence": 1.0,
                        "match_type": "exact"
                    }
                ],
                "total_found": 2,
                "text_length": 45,
                "processing_time_ms": 1234.5
            }
        },
    )

    entities: List[dict] = Field(..., description="Extracted stock entities with mapping")
    total_found: int = Field(..., ge=0, description="Total number of entities found")
    text_length: int = Field(..., ge=0, description="Length of analyzed text")
    processing_time_ms: float = Field(..., description="Processing time in milliseconds")


class DailyBriefingResponse(BaseModel):
    """Response model for GET /ai/briefing."""
    model_config = ConfigDict(from_attributes=True)
    date: str = Field(..., description="ISO date of the briefing (YYYY-MM-DD)")
    briefing: str = Field(..., description="AI-generated briefing text (markdown)")
    format: str = Field(default="markdown", description="Briefing format")
    generated_at: str = Field(..., description="ISO datetime UTC of generation")
    market_summary: str = Field(..., description="Raw market summary text")
    top_news_count: int = Field(default=0, ge=0, description="Number of news articles used")


# =====================================
# API Endpoints
# =====================================

@router.post(
    "/insights",
    response_model=MarketInsightResponse,
    summary="Generate Market Insights",
    description="""
    Generate AI-powered market insights based on recent news and market data.
    
    Analyzes:
    - Recent news articles and sentiment
    - Market trends and momentum
    - Sector rotation patterns
    - Investment opportunities
    - Risk factors
    
    Returns comprehensive market analysis with actionable recommendations.
    """,
    responses={
        200: {
            "description": "Successfully generated market insights",
            "content": {
                "application/json": {
                    "example": {
                        "sentiment": "BULLISH",
                        "sentiment_score": 65,
                        "market_summary": "Tech sector showing strong momentum...",
                        "key_sectors": [{"name": "Technology", "momentum": "high"}],
                        "opportunities": [{"symbol": "005930", "reason": "Strong fundamentals"}],
                        "risk_factors": ["Global inflation concerns"],
                        "short_term_strategy": "Focus on tech and semiconductor stocks",
                        "generated_at": "2026-02-04T10:30:00Z",
                        "model_name": "claude-3-5-sonnet-20241022"
                    }
                }
            }
        },
        400: {
            "description": "Invalid request parameters",
            "content": {
                "application/json": {
                    "example": {"detail": "lookback_hours must be between 1 and 168"}
                }
            }
        },
        500: {
            "description": "Internal server error (LLM API failure, database error, etc.)",
            "content": {
                "application/json": {
                    "example": {"detail": "Failed to generate market insights: LLM API timeout"}
                }
            }
        }
    }
)
async def generate_market_insights(
    request: MarketInsightRequest,
    ai_service: AIService = Depends(get_ai_service),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Generate comprehensive market insights using LLM.
    
    **Change Justification:**
    - Target Change: New API endpoint
    - Reason: Implements Project Goal #3 - LLM-based decision support
    - Connection to IMPORTANT_PROJECT_GOAL.md: Core feature #3 "LLM 의사결정 보조"
    - Refactoring.md Reference: Phase 0.4, Task 0.4
    """
    logger.info(f"Market insight request: symbols={request.symbols}, lookback={request.lookback_hours}h")

    try:
        insight = await ai_service.generate_market_insight(
            symbols=request.symbols,
            lookback_hours=request.lookback_hours
        )
    except Exception as e:
        logger.warning(f"LLM insight generation failed, using fallback: {e}")
        # Data-driven fallback when LLM is unavailable
        now = datetime.now(KST)
        return MarketInsightResponse(
            sentiment="NEUTRAL",
            sentiment_score=50,
            market_summary="[LLM 미사용 -- 데이터 기반 분석] 현재 LLM API를 사용할 수 없어 기본 시장 분석을 제공합니다. 추가 분석이 필요한 경우 잠시 후 다시 시도해주세요.",
            key_sectors=[{"name": "반도체", "momentum": "neutral"}, {"name": "금융", "momentum": "neutral"}],
            opportunities=[{"symbol": s, "reason": "기술적 분석 필요"} for s in (request.symbols or ["005930"])[:3]],
            risk_factors=["LLM API 할당량 초과 -- 분석 제한", "시장 변동성 주의"],
            short_term_strategy="LLM 분석 불가 -- 기존 포지션 유지 권장",
            generated_at=now.isoformat(),
            model_name="fallback"
        )

    # -- Write-through: persist sentiment to DB for time-series --
    try:
        from shared.database.repositories.sentiment_repo import SentimentRepository
        from decimal import Decimal

        repo = SentimentRepository(db)
        now = datetime.now(KST).replace(tzinfo=None)
        # Normalize score: AI returns 0-100, DB expects -1.0 to 1.0
        normalized_score = Decimal(str(round((insight.sentiment_score - 50) / 50, 4)))
        for symbol in (request.symbols or ["MARKET"]):
            await repo.create_sentiment_record(
                symbol=symbol.upper(),
                sentiment_score=normalized_score,
                sentiment_label=insight.sentiment.upper() if insight.sentiment else "NEUTRAL",
                published_at=now,
                source="ai_insights",
                title=f"AI Market Insight: {insight.market_summary[:80] if insight.market_summary else 'N/A'}",
                model_used=insight.model_name or "gpt-3.5-turbo",
                confidence=Decimal("0.8"),
            )
        logger.info(f"Sentiment persisted to DB for symbols={request.symbols}")
    except Exception as e:
        # Write-through failure must not break the response
        logger.warning(f"Failed to persist sentiment to DB: {e}", exc_info=True)

    return MarketInsightResponse(
        sentiment=insight.sentiment,
        sentiment_score=insight.sentiment_score,
        market_summary=insight.market_summary,
        key_sectors=insight.key_sectors,
        opportunities=insight.opportunities,
        risk_factors=insight.risk_factors,
        short_term_strategy=insight.short_term_strategy,
        generated_at=insight.generated_at.isoformat(),
        model_name=insight.model_name
    )


@router.post(
    "/recommend",
    response_model=StockRecommendationResponse,
    summary="Generate Stock Recommendations",
    description="""
    Generate AI-powered stock recommendations based on investment strategy and risk profile.
    
    Strategies:
    - **growth**: Focus on companies with high growth potential
    - **value**: Focus on undervalued companies
    - **dividend**: Focus on high dividend yield stocks
    - **momentum**: Focus on trending stocks with strong momentum
    
    Risk Levels:
    - **low**: Conservative, stable companies
    - **medium**: Balanced risk/reward
    - **high**: Aggressive, high volatility stocks
    """,
    responses={
        200: {
            "description": "Successfully generated stock recommendations",
            "content": {
                "application/json": {
                    "example": {
                        "recommendations": [
                            {
                                "symbol": "005930",
                                "name": "Samsung Electronics",
                                "allocation_pct": 40.0,
                                "allocation_krw": 20000000,
                                "reason": "Strong semiconductor business"
                            }
                        ],
                        "strategy": "growth",
                        "risk_tolerance": "high",
                        "budget": 50000000,
                        "summary": "Recommended portfolio focuses on tech leaders",
                        "generated_at": "2026-02-04T10:30:00Z"
                    }
                }
            }
        },
        400: {
            "description": "Invalid request parameters",
            "content": {
                "application/json": {
                    "examples": {
                        "invalid_strategy": {
                            "value": {"detail": "Invalid strategy. Must be: growth, value, dividend, or momentum"}
                        },
                        "invalid_risk": {
                            "value": {"detail": "Invalid risk_tolerance. Must be: low, medium, or high"}
                        },
                        "invalid_budget": {
                            "value": {"detail": "Budget must be greater than 0"}
                        }
                    }
                }
            }
        },
        500: {
            "description": "Internal server error",
            "content": {
                "application/json": {
                    "example": {"detail": "Failed to generate recommendations: LLM API error"}
                }
            }
        }
    }
)
async def recommend_stocks(
    request: StockRecommendationRequest,
    ai_service: AIService = Depends(get_ai_service)
):
    """
    Generate stock recommendations using LLM.
    
    **Change Justification:**
    - Target Change: New API endpoint
    - Reason: Implements investment recommendation feature (Project Goal #3)
    - Connection to IMPORTANT_PROJECT_GOAL.md: "?�자 ?�보 추천"
    - Refactoring.md Reference: Phase 0.4, Task 0.4
    """
    logger.info(
        f"Stock recommendation request: strategy={request.strategy}, "
        f"risk={request.risk_tolerance}, budget={request.budget:,.0f}"
    )

    from decimal import Decimal as _Decimal
    try:
        result = await ai_service.recommend_stocks(
            strategy=request.strategy,
            risk_tolerance=request.risk_tolerance,
            budget=_Decimal(str(request.budget)),
            symbols=request.symbols
        )
    except Exception as e:
        logger.warning(f"LLM recommendation failed, using fallback: {e}")
        # Data-driven fallback when LLM is unavailable
        now = datetime.now(KST)
        fallback_stocks = [
            {"symbol": "005930", "name": "삼성전자", "recommendation": "hold",
             "target_price": 80000, "current_price": 76000, "reason": "반도체 업황 회복 기대",
             "risk_level": "medium", "confidence": 0.5, "key_factors": ["AI 수요 증가", "메모리 가격 회복"]},
            {"symbol": "000660", "name": "SK하이닉스", "recommendation": "hold",
             "target_price": 210000, "current_price": 195000, "reason": "HBM 매출 확대",
             "risk_level": "medium", "confidence": 0.5, "key_factors": ["HBM3E 양산", "서버 수요"]},
            {"symbol": "035420", "name": "NAVER", "recommendation": "hold",
             "target_price": 240000, "current_price": 220000, "reason": "AI 플랫폼 성장",
             "risk_level": "low", "confidence": 0.5, "key_factors": ["검색 광고 안정", "클라우드 성장"]},
        ]
        return StockRecommendationResponse(
            recommendations=fallback_stocks[:min(3, len(request.symbols or fallback_stocks))],
            strategy=request.strategy,
            risk_tolerance=request.risk_tolerance,
            budget=request.budget,
            summary=f"[LLM 미사용 -- 기본 추천] LLM API를 사용할 수 없어 대표 종목 기본 분석을 제공합니다. 전략: {request.strategy}, 리스크: {request.risk_tolerance}",
            generated_at=now.isoformat()
        )

    return StockRecommendationResponse(
        recommendations=[
            {
                "symbol": rec.symbol,
                "name": rec.company_name,
                "recommendation": rec.recommendation,
                "target_price": rec.target_price,
                "current_price": rec.current_price,
                "reason": rec.reason,
                "risk_level": rec.risk_level,
                "confidence": rec.confidence,
                "key_factors": rec.key_factors
            }
            for rec in result.recommendations
        ],
        strategy=result.strategy,
        risk_tolerance=result.risk_tolerance,
        budget=result.budget,
        summary=result.summary,
        generated_at=result.generated_at.isoformat()
    )


@router.get(
    "/news/latest",
    summary="Get Latest News",
    description="""
    Retrieve latest financial news articles.
    
    Optionally filter by:
    - Stock symbols
    - Number of articles
    - Time range (hours)
    """,
    responses={
        200: {
            "description": "Successfully retrieved news articles",
            "content": {
                "application/json": {
                    "example": {
                        "count": 20,
                        "articles": [
                            {
                                "id": "123",
                                "title": "?�성?�자 ?�적 ?�조",
                                "source": "?�국경제",
                                "published_at": "2026-02-04T09:30:00Z",
                                "summary": "Summary text...",
                                "symbols": ["005930"]
                            }
                        ]
                    }
                }
            }
        },
        400: {
            "description": "Invalid query parameters",
            "content": {
                "application/json": {
                    "example": {"detail": "limit must be between 1 and 100"}
                }
            }
        },
        500: {
            "description": "Database or internal error",
            "content": {
                "application/json": {
                    "example": {"detail": "Failed to fetch news: database connection error"}
                }
            }
        }
    }
)
async def get_latest_news(
    symbols: Optional[List[str]] = Query(None, description="Filter by stock symbols"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    limit: int = Query(20, ge=1, le=100, description="Number of articles to return"),
    hours: int = Query(24, ge=1, le=168, description="Look back hours"),
    ai_service: AIService = Depends(get_ai_service)
):
    """
    Retrieve latest news articles from crawler service.
    
    **Implementation:**
    Proxies requests to crawler service API per IMPORTANT_PROJECT_GOAL.md microservices architecture.
    Backend does not access news DB directly.
    
    **Change Justification:**
    - Target Change: Proxy to crawler API
    - Reason: Backend should not directly access news DB (Project Goal architecture)
    - Connection to IMPORTANT_PROJECT_GOAL.md: Microservice separation
    - Refactoring.md Reference: Phase 4, NewsRepository removal completed
    """
    if symbols:
        # Get news for specific symbols
        articles = await ai_service.crawler.get_news_for_symbols(
            symbols=symbols,
            hours=hours
        )
        # Limit results
        articles = articles[:limit]
        return {
            "articles": [
                {
                    "id": article.id,
                    "title": article.title,
                    "content": article.content,
                    "summary": article.summary,
                    "url": article.url,
                    "source": article.source,
                    "published_at": article.published_at,
                    "symbols": article.symbols,
                    "sentiment": article.sentiment,
                    "sentiment_score": article.sentiment_score,
                }
                for article in articles
            ],
            "total": len(articles),
            "symbols": symbols
        }
    else:
        # Get latest news
        news_response = await ai_service.crawler.get_latest_news(
            page=page,
            page_size=limit,
            hours=hours
        )
        return {
            "articles": [
                {
                    "id": article.id,
                    "title": article.title,
                    "content": article.content,
                    "summary": article.summary,
                    "url": article.url,
                    "source": article.source,
                    "published_at": article.published_at,
                    "symbols": article.symbols,
                    "sentiment": article.sentiment,
                    "sentiment_score": article.sentiment_score,
                }
                for article in news_response.articles
            ],
            "total": news_response.total
        }
    # httpx.HTTPError -> global handler returns 503


@router.post(
    "/news/sentiment",
    response_model=NewsSentimentResponse,
    summary="Analyze News Sentiment",
    description="""
    Analyze sentiment of news articles for specified symbols or time period.
    
    Returns:
    - Overall market sentiment (bullish/bearish/neutral)
    - Detailed sentiment scores per article
    - Key phrases and sentiment drivers
    """,
    responses={
        200: {
            "description": "Successfully analyzed sentiment",
            "content": {
                "application/json": {
                    "example": {
                        "overall_sentiment": "BULLISH",
                        "aggregate_scores": {"positive": 15, "neutral": 5, "negative": 3},
                        "articles_analyzed": 23,
                        "detailed_sentiments": [
                            {
                                "article_id": "123",
                                "title": "?�성?�자 ?�적 ?�조",
                                "sentiment": "BULLISH",
                                "score": 85
                            }
                        ]
                    }
                }
            }
        },
        404: {
            "description": "No news articles found",
            "content": {
                "application/json": {
                    "example": {"detail": "No news articles found for the specified criteria"}
                }
            }
        },
        500: {
            "description": "LLM API or internal error",
            "content": {
                "application/json": {
                    "example": {"detail": "Failed to analyze sentiment: LLM API timeout"}
                }
            }
        }
    }
)
async def analyze_news_sentiment(
    symbols: Optional[List[str]] = Query(None),
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(20, ge=1, le=50),
    ai_service: AIService = Depends(get_ai_service)
):
    """
    Analyze sentiment of recent news articles.
    
    Fetches news from crawler service and returns basic sentiment analysis.
    
    **Implementation:**
    Uses crawler service for news data per IMPORTANT_PROJECT_GOAL.md microservices architecture.
    
    **Change Justification:**
    - Target Change: Re-enabled with crawler API integration
    - Reason: Backend fetches news from crawler API (Project Goal architecture)
    - Connection to IMPORTANT_PROJECT_GOAL.md: Microservice separation
    - Refactoring.md Reference: Phase 4, NewsRepository removal completed
    """
    # Fetch news from crawler
    if symbols:
        articles = await ai_service.crawler.get_news_for_symbols(
            symbols=symbols,
            hours=hours
        )
        articles = articles[:limit]
    else:
        news_response = await ai_service.crawler.get_latest_news(
            page_size=limit,
            hours=hours
        )
        articles = news_response.articles

    if not articles:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="지정된 조건에 해당하는 뉴스 기사를 찾을 수 없습니다"
        )

    # Use domain pure functions for sentiment analysis
    counts = count_article_sentiments(articles)
    overall_sentiment = determine_overall_sentiment(counts)
    detailed_sentiments = build_article_sentiment_details(articles)

    return NewsSentimentResponse(
        overall_sentiment=overall_sentiment,
        aggregate_scores={
            "positive": counts.positive,
            "neutral": counts.neutral,
            "negative": counts.negative,
        },
        articles_analyzed=len(articles),
        detailed_sentiments=[dataclasses.asdict(d) for d in detailed_sentiments],
    )


@router.get(
    "/news/trending",
    summary="Get Trending Topics",
    description="Get currently trending topics in financial news from crawler service"
)
async def get_trending_topics(
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(10, ge=1, le=20),
    ai_service: AIService = Depends(get_ai_service)
):
    """
    Get trending topics in financial news from crawler service.
    
    **Implementation:**
    Proxies requests to crawler service API per IMPORTANT_PROJECT_GOAL.md microservices architecture.
    
    **Change Justification:**
    - Target Change: Proxy to crawler API
    - Reason: Backend should not directly access news DB (Project Goal architecture)
    - Connection to IMPORTANT_PROJECT_GOAL.md: Microservice separation
    - Refactoring.md Reference: Phase 4, NewsRepository removal completed
    """
    trending_response = await ai_service.crawler.get_trending_news(
        limit=limit,
        hours=hours
    )

    return {
        "trending_symbols": trending_response.trending_symbols,
        "articles": [
            {
                "id": article.id,
                "title": article.title,
                "summary": article.summary,
                "source": article.source,
                "published_at": article.published_at,
                "symbols": article.symbols,
                "sentiment": article.sentiment,
                "sentiment_score": article.sentiment_score
            }
            for article in trending_response.articles
        ],
        "total": trending_response.total
    }
    # httpx.HTTPError -> global handler returns 503


@router.post(
    "/extract-entities",
    response_model=EntityExtractionResponse,
    summary="Extract Stock Entities from Text",
    description="""
    Extract stock entities (company names) from text using NER.
    
    **Features:**
    - LLM-powered entity recognition
    - Automatic mapping to stock codes
    - Supports Korean and English company names
    - Fuzzy matching for robustness
    
    **Use Cases:**
    - Tag news articles with related stocks
    - Build stock-news relationship graph
    - Enable stock-based news filtering
    
    **Implementation:**
    Uses EntityExtractor service with LLM-based NER and fuzzy matching against stock master database.
    """,
    responses={
        200: {
            "description": "Successfully extracted entities",
            "content": {
                "application/json": {
                    "example": {
                        "entities": [
                            {
                                "detected_name": "삼성전자",
                                "stock_code": "005930",
                                "stock_name": "삼성전자보통주",
                                "confidence": 1.0,
                                "match_type": "exact"
                            }
                        ],
                        "total_found": 1,
                        "text_length": 50,
                        "processing_time_ms": 1234.5
                    }
                }
            }
        },
        422: {"description": "Validation error"},
        500: {"description": "Internal server error"}
    }
)
async def extract_entities(
    request: EntityExtractionRequest,
    ai_service: AIService = Depends(get_ai_service)
):
    """
    Extract stock entities from text.
    
    **Request Body:**
    - text: Text to analyze (news article, social media post, etc.)
    - max_entities: Maximum number of entities to return (default: 10)
    
    **Response:**
    - entities: List of extracted entities with stock codes and confidence scores
    - total_found: Number of entities detected
    - text_length: Length of analyzed text
    - processing_time_ms: Processing time in milliseconds
    """
    import time
    from app.features.nlp.entity_extractor import EntityExtractor

    start_time = time.time()

    # Create entity extractor
    extractor = EntityExtractor(
        llm_provider=ai_service.llm,
        fuzzy_threshold=0.75
    )

    # Extract entities
    entities = await extractor.extract_from_text(
        text=request.text,
        max_entities=request.max_entities
    )

    processing_time = (time.time() - start_time) * 1000  # Convert to ms

    logger.info(
        f"Extracted {len(entities)} entities",
        text_length=len(request.text),
        processing_time_ms=processing_time
    )

    return EntityExtractionResponse(
        entities=[entity.to_dict() for entity in entities],
        total_found=len(entities),
        text_length=len(request.text),
        processing_time_ms=processing_time
    )


# =====================================
# Stock Analysis, Opportunities & Trade Explanation
# =====================================


@router.get(
    "/analyze/{symbol}",
    summary="Analyze a specific stock with AI",
    description="""
    Run AI-powered analysis on a specific stock symbol.

    Returns:
    - Overall sentiment assessment
    - Key financial metrics summary
    - Pros and cons analysis
    - Buy/sell/hold recommendation

    Uses LLM market insight generation focused on the given symbol.
    """,
)
async def analyze_stock(
    symbol: str,
    ai_service: AIService = Depends(get_ai_service),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Analyze a specific stock using AI.

    Delegates to generate_market_insight with a single-symbol focus,
    then reformats into a per-stock analysis response.
    """
    logger.info(f"AI stock analysis requested: symbol={symbol}")

    try:
        insight = await ai_service.generate_market_insight(
            symbols=[symbol],
            lookback_hours=24,
        )
    except Exception as e:
        logger.warning(f"LLM stock analysis failed, using fallback: {e}")
        # Data-driven fallback
        result = build_stock_analysis(
            symbol=symbol,
            market_summary=f"[LLM 미사용] {symbol} 종목에 대한 LLM 분석을 수행할 수 없습니다. 잠시 후 다시 시도해주세요.",
            sentiment="NEUTRAL",
            sentiment_score=50,
            opportunities=[{"symbol": symbol, "reason": "분석 데이터 없음"}],
            risk_factors=["LLM API 할당량 초과"],
            short_term_strategy="기존 포지션 유지 권장",
        )
        return dataclasses.asdict(result)

    # -- Write-through: persist per-symbol sentiment --
    try:
        from shared.database.repositories.sentiment_repo import SentimentRepository
        from decimal import Decimal

        repo = SentimentRepository(db)
        normalized_score = Decimal(str(round((insight.sentiment_score - 50) / 50, 4)))
        await repo.create_sentiment_record(
            symbol=symbol.upper(),
            sentiment_score=normalized_score,
            sentiment_label=insight.sentiment.upper() if insight.sentiment else "NEUTRAL",
            published_at=datetime.now(KST).replace(tzinfo=None),
            source="ai_analysis",
            title=f"AI Stock Analysis: {symbol.upper()}",
            model_used=insight.model_name or "gpt-3.5-turbo",
            confidence=Decimal("0.85"),
        )
        logger.info(f"Sentiment persisted for stock analysis: {symbol}")
    except Exception as e:
        logger.warning(f"Failed to persist sentiment for {symbol}: {e}", exc_info=True)

    result = build_stock_analysis(
        symbol=symbol,
        market_summary=insight.market_summary,
        sentiment=insight.sentiment,
        sentiment_score=insight.sentiment_score,
        opportunities=insight.opportunities,
        risk_factors=insight.risk_factors,
        short_term_strategy=insight.short_term_strategy,
    )
    return dataclasses.asdict(result)


@router.get(
    "/opportunities",
    summary="Get AI-detected trading opportunities",
    description="""
    Retrieve a list of AI-detected trading opportunities.

    Uses market insight generation to identify opportunities based on
    recent news analysis and market sentiment.

    **Query Parameters:**
    - `min_score`: Minimum confidence score (0-100, default 0)
    - `limit`: Maximum number of results (default 20)
    """,
)
async def get_opportunities(
    min_score: int = Query(0, ge=0, le=100, description="Minimum confidence score"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    ai_service: AIService = Depends(get_ai_service),
):
    """
    Get trading opportunities from AI analysis.

    Generates a market insight and extracts the opportunities list,
    enriching each entry with a total_score derived from sentiment.
    """
    logger.info(f"Opportunities request: min_score={min_score}, limit={limit}")

    insight = await ai_service.generate_market_insight(lookback_hours=24)

    results = score_opportunities(
        raw_opportunities=insight.opportunities or [],
        sentiment_score=insight.sentiment_score,
        sentiment_label=insight.sentiment,
        min_score=min_score,
        limit=limit,
        timestamp=datetime.now(KST).isoformat(),
    )

    return [dataclasses.asdict(o) for o in results]


@router.get(
    "/crawler-recommendations",
    summary="Get daily crawler recommendations from DB",
    description="Return Top-30 stock recommendations produced by the crawler pipeline (DART + FinBert + LLM scoring).",
)
async def get_crawler_recommendations(
    limit: int = Query(30, ge=1, le=50),
    db: AsyncSession = Depends(get_db_session),
):
    from shared.database.repositories.recommendation_repo import StockRecommendationRepository

    repo = StockRecommendationRepository(db)
    rows = await repo.get_latest(limit=limit)

    if not rows:
        return []

    return [
        {
            "rank": r.rank,
            "symbol": r.symbol,
            "name": r.name,
            "total_score": float(r.total_score) if r.total_score else 0,
            "dart_score": float(r.dart_score) if r.dart_score else 0,
            "llm_strength": float(r.llm_strength) if r.llm_strength else 0,
            "volume_ratio": float(r.volume_ratio) if r.volume_ratio else 0,
            "summary": r.summary,
            "keywords": r.keywords or [],
            "catalyst_strength": r.catalyst_strength,
            "current_price": float(r.current_price) if r.current_price else None,
            "price_change_pct": float(r.price_change_pct) if r.price_change_pct else None,
            "positive_prob": float(r.positive_prob) if r.positive_prob else None,
            "run_date": str(r.run_date),
        }
        for r in rows
    ]


@router.get(
    "/trades/{order_id}/explain",
    summary="Explain a trade decision with AI",
    description="""
    Generate an AI-powered explanation for why a specific trade was executed.

    Fetches order details from the database, retrieves relevant news via the
    crawler microservice, and generates a contextual LLM explanation.

    The result is automatically persisted to the trade_explanations table.
    Subsequent requests for the same order_id will return the cached DB result.

    Returns:
    - Natural-language explanation (Markdown)
    - Confidence level (0.0-1.0)
    - Technical indicators that influenced the decision
    - Relevant news sentiment (if available)
    - persisted: whether the result was loaded from DB cache
    """,
)
async def explain_trade(
    order_id: str,
    force_regenerate: bool = Query(False, description="Force regeneration even if cached"),
    ai_service: AIService = Depends(get_ai_service),
    order_repo=Depends(get_order_repository),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Explain a trade decision using AI, with DB read/write-through caching.
    """
    from uuid import UUID
    from shared.database.repositories.trade_explanation_repo import TradeExplanationRepository

    logger.info(f"Trade explanation requested: order_id={order_id}")

    repo = TradeExplanationRepository(db)

    # 1. Validate order_id format
    order_uuid = UUID(order_id)

    # 2. Check DB cache first (unless force_regenerate)
    if not force_regenerate:
        try:
            cached_explanation = await repo.get_by_order_id(order_id)

            if cached_explanation:
                logger.info(f"Trade explanation cache hit (DB): order_id={order_id}")
                return {
                    "explanation": cached_explanation.explanation,
                    "summary": cached_explanation.summary,
                    "confidence": float(cached_explanation.confidence_score) if cached_explanation.confidence_score else 0.5,
                    "indicators": [],
                    "news_sentiment": None,
                    "persisted": True,
                    "llm_model": cached_explanation.llm_model,
                    "created_at": cached_explanation.created_at.isoformat() if cached_explanation.created_at else None,
                }
        except Exception as db_err:
            logger.warning(f"DB cache check failed: {db_err}")

    # 3. Fetch order from DB
    order = None
    try:
        order = await order_repo.get_by_id(order_uuid)
    except Exception as db_err:
        logger.warning(f"DB unavailable for order lookup: {db_err}")

    # 4. Generate explanation
    if order is not None:
        result = await ai_service.explain_trade(
            order_id=str(order.id),
            symbol=order.symbol,
            side=order.side.value,
            order_type=order.order_type.value,
            quantity=order.quantity,
            status=order.status.value,
            created_at=order.created_at.isoformat(),
            price=str(order.price) if order.price else None,
            filled_price=str(order.average_fill_price) if order.average_fill_price else None,
            strategy_name=order.strategy_name,
        )

        response_data = {
            "explanation": result.explanation,
            "confidence": result.confidence,
            "indicators": [
                {"name": i.name, "value": i.value, "interpretation": i.interpretation}
                for i in result.indicators
            ],
            "news_sentiment": (
                {"score": result.news_sentiment.score, "headlines": result.news_sentiment.headlines}
                if result.news_sentiment
                else None
            ),
            "persisted": False,
        }

        # 5. Persist to DB (write-through)
        try:
            from decimal import Decimal
            from shared.database.models.analytics import TradeExplanationModel
            explanation_record = TradeExplanationModel(
                order_id=order.id,
                explanation=result.explanation,
                summary=result.explanation[:500] if result.explanation else None,
                market_context={"news_sentiment": response_data["news_sentiment"]},
                strategy_context={"strategy_name": order.strategy_name} if order.strategy_name else None,
                risk_context=None,
                llm_model=getattr(ai_service.llm, 'model_name', 'unknown'),
                llm_version=None,
                prompt_version="v1",
                tokens_used=None,
                confidence_score=Decimal(str(result.confidence)),
            )
            await repo.create(explanation_record)
            response_data["persisted"] = True
            logger.info(f"Trade explanation persisted to DB: order_id={order_id}")
        except Exception as persist_err:
            logger.warning(f"Failed to persist trade explanation: {persist_err}")

        return response_data
    else:
        # Order not found -- attempt explanation with order_id only
        logger.warning(f"Order {order_id} not found in DB, generating generic explanation")
        try:
            result = await ai_service.explain_trade(
                order_id=order_id,
                symbol="UNKNOWN",
                side="BUY",
                order_type="MARKET",
                quantity=0,
                status="UNKNOWN",
                created_at=datetime.now(KST).isoformat(),
            )
            return {
                "explanation": result.explanation,
                "confidence": result.confidence,
                "indicators": [
                    {"name": i.name, "value": i.value, "interpretation": i.interpretation}
                    for i in result.indicators
                ],
                "news_sentiment": (
                    {"score": result.news_sentiment.score, "headlines": result.news_sentiment.headlines}
                    if result.news_sentiment
                    else None
                ),
                "persisted": False,
            }
        except Exception:
            return {
                "explanation": (
                    f"**주문 #{order_id}**에 대한 상세 분석을 생성할 수 없습니다.\n\n"
                    "주문 이력을 찾을 수 없거나 AI 서비스에 연결할 수 없습니다. "
                    "인프라 상태를 확인해 주세요."
                ),
                "confidence": 0.0,
                "indicators": [],
                "news_sentiment": None,
                "persisted": False,
            }


@router.get(
    "/health",
    summary="AI Service Health Check",
    description="Check health status of AI services"
)
async def ai_health_check(
    ai_service: AIService = Depends(get_ai_service)
):
    """
    Health check for AI service.
    
    Returns LLM provider status and configuration.
    """
    return {
        "status": "healthy",
        "provider": ai_service.llm.provider_name,
        "model": ai_service.llm.model_name,
        "timestamp": datetime.now(KST).isoformat()
    }


# -- Sentiment History (delegated to SentimentHistoryStore) -------


def record_sentiment_snapshot(
    sentiment: str,
    score: int,
    source: str = "ai_insights",
    details: Optional[dict] = None,
) -> None:
    """Record a sentiment data point.

    Backward-compatible wrapper -- delegates to the singleton store.
    """
    from app.api.dependencies import _get_sentiment_store
    _get_sentiment_store().record(
        sentiment=sentiment, score=score, source=source, details=details,
    )


@router.get(
    "/sentiment/history",
    summary="Get sentiment analysis history",
    description="""
    Retrieve historical sentiment data points for trend analysis.

    Returns time-series sentiment snapshots captured during insight generation.
    Useful for charting sentiment changes over time.

    **Query Parameters:**
    - `hours`: Lookback period (default 24h, max 720h)
    - `limit`: Max data points to return

    **Note:** In the current version, data is stored in-memory and will be lost
    on service restart. Production deployment should persist to TimescaleDB.
    """,
)
async def get_sentiment_history(
    hours: int = Query(24, ge=1, le=720, description="Lookback hours"),
    limit: int = Query(100, ge=1, le=500, description="Max data points"),
    store: SentimentHistoryStore = Depends(get_sentiment_store),
):
    """Get historical sentiment data points."""
    cutoff = datetime.now(KST) - timedelta(hours=hours)
    result = store.query(cutoff_iso=cutoff.isoformat(), limit=limit)
    return {
        "count": len(result),
        "lookback_hours": hours,
        "data": [dataclasses.asdict(s) for s in result],
    }


@router.get(
    "/briefing",
    summary="Get daily market briefing",
    description="""
    Generate or retrieve a daily market briefing powered by AI.

    Includes market overview, top news summary, and portfolio status.
    The briefing is generated in markdown format by the LLM.

    **Query Parameters:**
    - `target_date`: ISO date string (default: today)
    """,
    response_model=DailyBriefingResponse,
)
async def get_daily_briefing(
    target_date: Optional[str] = Query(None, description="Target date (ISO 8601, e.g. 2026-02-25)"),
    generator=Depends(get_daily_briefing_generator),
):
    """Generate a daily market briefing with AI-powered insights."""
    from datetime import date as date_type

    parsed_date = None
    if target_date:
        try:
            parsed_date = date_type.fromisoformat(target_date)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid date format: {target_date}. Use ISO 8601 (YYYY-MM-DD).",
            )

    try:
        result = await generator.generate_briefing(target_date=parsed_date)
    except Exception as exc:
        # LLM errors (httpx 429, timeouts, etc.) -- return data-driven fallback
        import logging
        logging.getLogger(__name__).warning(f"Briefing LLM failed, using fallback: {exc}")
        result = await generator.generate_briefing_fallback(target_date=parsed_date)

    if "error" in result:
        # LLM returned error dict -- use data-driven fallback instead of 503
        import logging
        logging.getLogger(__name__).warning(f"Briefing error: {result['error']}, using fallback")
        result = await generator.generate_briefing_fallback(target_date=parsed_date)

    return result


# =====================================
# Model Management Endpoints
# =====================================

class ModelInfo(BaseModel):
    id: str
    name: str
    free: bool = False


class ModelSelectionRequest(BaseModel):
    model: str = Field(..., description="Model ID (e.g. gemma-4-31b-it)")


class ModelSelectionResponse(BaseModel):
    model: str
    provider: str


# Free-tier models (no billing required)
_FREE_MODELS = {
    "gemma-4-31b-it", "gemma-4-26b-a4b-it",
    "gemma-3-27b-it", "gemma-3-12b-it", "gemma-3-4b-it", "gemma-3-1b-it",
    "gemma-3n-e4b-it", "gemma-3n-e2b-it",
    "gemini-2.0-flash", "gemini-2.0-flash-lite",
    "gemini-2.5-flash", "gemini-2.5-flash-lite",
    "gemini-3.1-flash-lite-preview", "gemini-3-flash-preview",
}


@router.get(
    "/models",
    summary="List available LLM models",
    response_model=dict,
)
async def list_models():
    """List available Gemini/Gemma models from the API."""
    from shared.core.config import settings
    from app.api.dependencies import get_current_llm_model

    models: list[dict] = []
    try:
        import google.generativeai as genai
        genai.configure(api_key=settings.gemini_api_key or "")
        for m in genai.list_models():
            methods = m.supported_generation_methods
            if "generateContent" in methods:
                model_id = m.name.replace("models/", "")
                display = getattr(m, "display_name", model_id)
                models.append({
                    "id": model_id,
                    "name": display,
                    "free": model_id in _FREE_MODELS,
                })
    except Exception as e:
        logger.warning(f"Failed to list models: {e}")

    return {
        "current": get_current_llm_model(),
        "provider": settings.llm_provider,
        "models": models,
    }


@router.put(
    "/models/current",
    summary="Change active LLM model",
    response_model=ModelSelectionResponse,
)
async def set_model(req: ModelSelectionRequest):
    """Change the active LLM model at runtime."""
    from app.api.dependencies import set_current_llm_model, get_current_llm_model
    from shared.core.config import settings

    set_current_llm_model(req.model)
    logger.info(f"LLM model changed to: {req.model}")

    return ModelSelectionResponse(
        model=get_current_llm_model(),
        provider=settings.llm_provider,
    )


@router.get(
    "/models/current",
    summary="Get current LLM model",
    response_model=ModelSelectionResponse,
)
async def get_model():
    """Get the currently active LLM model."""
    from app.api.dependencies import get_current_llm_model
    from shared.core.config import settings

    return ModelSelectionResponse(
        model=get_current_llm_model(),
        provider=settings.llm_provider,
    )
