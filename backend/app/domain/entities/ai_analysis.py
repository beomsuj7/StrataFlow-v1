"""
AI Analysis -- Domain Value Objects and Pure Functions

Extracts sentiment analysis, stock analysis, and opportunity scoring
logic from the ``ai`` router into testable, infrastructure-free units.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence


# --- Constants ---------------------------------------------------
BULLISH_THRESHOLD = 1.5
"""Positive count must exceed negative × this factor to be BULLISH."""

BEARISH_THRESHOLD = 1.5
"""Negative count must exceed positive × this factor to be BEARISH."""

VALID_SENTIMENTS = frozenset({"BULLISH", "BEARISH", "NEUTRAL"})

SENTIMENT_RECOMMENDATION_MAP: Dict[str, str] = {
    "BULLISH": "buy",
    "BEARISH": "sell",
    "NEUTRAL": "hold",
}

NEGATIVE_KEYWORDS = frozenset({
    "리스크", "risk", "하락", "우려", "약세",
})

MAX_SENTIMENT_HISTORY = 1000
DEFAULT_OPPORTUNITY_SCORE_DECAY = 3
"""Points deducted per opportunity rank position."""


# --- Value Objects (frozen) --------------------------------------
@dataclass(frozen=True, slots=True)
class SentimentCounts:
    """Aggregated positive / negative / neutral article counts."""

    positive: int
    negative: int
    neutral: int


@dataclass(frozen=True, slots=True)
class OverallSentiment:
    """Derived overall market sentiment from article counts."""

    label: str  # BULLISH | BEARISH | NEUTRAL
    counts: SentimentCounts


@dataclass(frozen=True, slots=True)
class ArticleSentimentDetail:
    """Sentiment detail for a single article."""

    article_id: str
    title: str
    sentiment: str
    score: int
    published_at: str


@dataclass(frozen=True, slots=True)
class StockAnalysisResult:
    """Per-stock analysis derived from a market insight."""

    symbol: str
    analysis: str
    sentiment: str
    key_metrics: Dict[str, Any]
    pros: List[str]
    cons: List[str]
    recommendation: str


@dataclass(frozen=True, slots=True)
class ScoredOpportunity:
    """An investment opportunity with a computed score."""

    symbol: str
    reason: str
    total_score: int
    sentiment: str
    type: str
    timestamp: str


@dataclass(frozen=True, slots=True)
class SentimentSnapshot:
    """A recorded sentiment data point."""

    timestamp: str
    sentiment: str
    score: int
    source: str
    details: Dict[str, Any] = field(default_factory=dict)


# --- Pure Functions ----------------------------------------------

def count_article_sentiments(
    articles: Sequence[Any],
) -> SentimentCounts:
    """Count positive / negative / neutral articles.

    Each article object must have a ``sentiment`` attribute (str or None).
    """
    positive = 0
    negative = 0
    for article in articles:
        sentiment = getattr(article, "sentiment", None)
        if sentiment and "positive" in sentiment.lower():
            positive += 1
        elif sentiment and "negative" in sentiment.lower():
            negative += 1
    neutral = len(articles) - positive - negative
    return SentimentCounts(positive=positive, negative=negative, neutral=neutral)


def determine_overall_sentiment(counts: SentimentCounts) -> str:
    """Derive BULLISH / BEARISH / NEUTRAL from article counts."""
    if counts.positive > counts.negative * BULLISH_THRESHOLD:
        return "BULLISH"
    if counts.negative > counts.positive * BEARISH_THRESHOLD:
        return "BEARISH"
    return "NEUTRAL"


def build_article_sentiment_details(
    articles: Sequence[Any],
) -> List[ArticleSentimentDetail]:
    """Build per-article sentiment detail list.

    Each article must have ``id``, ``title``, ``sentiment``,
    ``sentiment_score``, and ``published_at`` attributes.
    """
    details: List[ArticleSentimentDetail] = []
    for article in articles:
        aid = str(article.id) if getattr(article, "id", None) else "unknown"
        score_raw = getattr(article, "sentiment_score", None)
        score = int(score_raw * 100) if score_raw is not None else 50
        published = getattr(article, "published_at", None)
        published_str = published.isoformat() if hasattr(published, "isoformat") else str(published or "")
        details.append(
            ArticleSentimentDetail(
                article_id=aid,
                title=getattr(article, "title", ""),
                sentiment=getattr(article, "sentiment", None) or "NEUTRAL",
                score=score,
                published_at=published_str,
            )
        )
    return details


def classify_risk_factors(
    risk_factors: Sequence[str],
    short_term_strategy: Optional[str] = None,
) -> tuple[List[str], List[str]]:
    """Split risk factors into *pros* and *cons*.

    Returns ``(pros, cons)`` lists.
    """
    pros: List[str] = []
    cons: List[str] = []
    for factor in risk_factors:
        if any(kw in factor.lower() for kw in NEGATIVE_KEYWORDS):
            cons.append(factor)
        else:
            pros.append(factor)
    if not pros:
        pros = [short_term_strategy] if short_term_strategy else ["N/A"]
    if not cons:
        cons = ["No significant risks identified"]
    return pros, cons


def derive_recommendation(sentiment: Optional[str]) -> str:
    """Map a sentiment label to a buy/sell/hold recommendation."""
    return SENTIMENT_RECOMMENDATION_MAP.get(sentiment or "", "hold")


def build_stock_analysis(
    *,
    symbol: str,
    market_summary: str,
    sentiment: Optional[str],
    sentiment_score: int,
    opportunities: Optional[List[Dict[str, Any]]],
    risk_factors: Optional[List[str]],
    short_term_strategy: Optional[str],
) -> StockAnalysisResult:
    """Assemble a ``StockAnalysisResult`` from market insight data."""
    symbol_opps = [
        o for o in (opportunities or [])
        if isinstance(o, dict) and o.get("symbol") == symbol
    ]
    pros, cons = classify_risk_factors(
        risk_factors or [], short_term_strategy
    )
    recommendation = derive_recommendation(sentiment)
    return StockAnalysisResult(
        symbol=symbol,
        analysis=market_summary,
        sentiment=sentiment.lower() if sentiment else "neutral",
        key_metrics={
            "sentiment_score": sentiment_score,
            "risk_factors_count": len(risk_factors or []),
            "opportunities_count": len(symbol_opps),
        },
        pros=pros,
        cons=cons,
        recommendation=recommendation,
    )


def compute_base_opportunity_score(sentiment_score: int) -> int:
    """Convert a ``-100..100`` sentiment score into a ``0..100`` base score."""
    return max(0, min(100, (sentiment_score + 100) // 2))


def score_opportunities(
    *,
    raw_opportunities: Sequence[Dict[str, Any]],
    sentiment_score: int,
    sentiment_label: str,
    min_score: int = 0,
    limit: int = 20,
    timestamp: str = "",
    decay: int = DEFAULT_OPPORTUNITY_SCORE_DECAY,
) -> List[ScoredOpportunity]:
    """Rank and score raw opportunities from a market insight."""
    base = compute_base_opportunity_score(sentiment_score)
    results: List[ScoredOpportunity] = []
    for idx, opp in enumerate(raw_opportunities):
        if not isinstance(opp, dict):
            continue
        score = max(0, base - idx * decay)
        if score < min_score:
            continue
        results.append(
            ScoredOpportunity(
                symbol=opp.get("symbol", "N/A"),
                reason=opp.get("reason", ""),
                total_score=score,
                sentiment=sentiment_label,
                type="ai_insight",
                timestamp=timestamp,
            )
        )
        if len(results) >= limit:
            break
    return results


def filter_sentiment_history(
    snapshots: Sequence[SentimentSnapshot],
    *,
    cutoff_iso: str,
    limit: int = 100,
) -> List[SentimentSnapshot]:
    """Filter snapshots by cutoff timestamp and limit (most-recent first)."""
    filtered = [s for s in snapshots if s.timestamp >= cutoff_iso]
    return list(reversed(filtered[-limit:]))


# --- Trade Explanation Value Objects & Pure Functions -------------

@dataclass(frozen=True, slots=True)
class TradeIndicatorSnapshot:
    """기술 지표 스냅샷 (진입 시점의 지표 값)."""

    name: str
    value: float
    interpretation: str


@dataclass(frozen=True, slots=True)
class TradeNewsSentiment:
    """매매 시점의 뉴스 감성 요약."""

    score: float  # -1.0 ~ +1.0
    headlines: List[str]


@dataclass(frozen=True, slots=True)
class TradeExplanation:
    """AI가 생성한 매매 결정 설명.

    프론트엔드 ``AITradeExplainerModal`` 컴포넌트가 소비하는
    응답 구조와 1:1 대응한다.
    """

    explanation: str  # Markdown 형식 LLM 응답
    confidence: float  # 0.0 ~ 1.0
    indicators: List[TradeIndicatorSnapshot]
    news_sentiment: Optional[TradeNewsSentiment] = None


def build_trade_explanation_prompt(
    *,
    order_id: str,
    symbol: str,
    side: str,
    order_type: str,
    quantity: int,
    price: Optional[str] = None,
    filled_price: Optional[str] = None,
    status: str,
    strategy_name: Optional[str] = None,
    created_at: str,
    news_context: str = "",
) -> str:
    """주문 정보와 뉴스 컨텍스트로 LLM 프롬프트를 구성한다.

    순수 함수 -- 외부 의존성 없음.

    Args:
        order_id: 주문 UUID.
        symbol: 종목 코드.
        side: 매수/매도 방향 (BUY/SELL).
        order_type: 주문 유형 (MARKET/LIMIT/STOP 등).
        quantity: 주문 수량.
        price: 지정 가격 (지정가 주문일 때).
        filled_price: 실제 체결 평균가.
        status: 주문 상태.
        strategy_name: 전략 이름 (봇 매매일 경우).
        created_at: 주문 생성 시각 ISO 문자열.
        news_context: 포맷된 뉴스 텍스트.

    Returns:
        LLM에 전달할 프롬프트 문자열.
    """
    price_info = ""
    if price:
        price_info += f"- 지정 가격: W{price}\n"
    if filled_price:
        price_info += f"- 체결 평균가: W{filled_price}\n"

    strategy_info = f"- 전략: {strategy_name}\n" if strategy_name else ""

    return f"""다음 주식 매매 결정을 분석하고 설명해주세요.

**주문 정보:**
- 주문 ID: {order_id}
- 종목: {symbol}
- 방향: {side}
- 유형: {order_type}
- 수량: {quantity}주
{price_info}{strategy_info}- 상태: {status}
- 주문 시각: {created_at}

**최근 관련 뉴스:**
{news_context if news_context else "관련 뉴스 없음"}

**분석 요구사항:**
1. 이 매매 결정의 근거를 Markdown 형식으로 자연어 설명 (한국어)
2. 매매 진입 시점의 기술적 지표 추정 (RSI, MACD, 볼린저 밴드 등)
3. 뉴스 감성이 매매에 미친 영향 분석
4. 이 매매의 AI 신뢰도 (0~100)

아래 JSON 형식으로 응답하세요:
{{
  "explanation": "## 매매 근거\\n\\n설명...",
  "confidence": 75,
  "indicators": [
    {{"name": "RSI(14)", "value": 32.5, "interpretation": "과매도 근접"}},
    {{"name": "MACD", "value": 1.15, "interpretation": "골든크로스 신호"}},
    {{"name": "BB Width", "value": 0.045, "interpretation": "변동성 축소 -- 돌파 가능성"}}
  ],
  "news_sentiment": {{
    "score": 0.6,
    "headlines": ["관련 헤드라인 1", "관련 헤드라인 2"]
  }}
}}"""


def parse_trade_explanation_response(raw: Dict[str, Any]) -> TradeExplanation:
    """LLM JSON 응답을 ``TradeExplanation`` VO로 변환한다.

    순수 함수 -- JSON 파싱 실패 시 ``ValueError`` 발생.

    Args:
        raw: LLM이 반환한 JSON 딕셔너리.

    Returns:
        ``TradeExplanation`` frozen 데이터클래스.

    Raises:
        ValueError: 필수 필드 누락 또는 잘못된 타입.
    """
    if not isinstance(raw, dict):
        raise ValueError("LLM 응답이 유효한 JSON 객체가 아닙니다")

    explanation_text = raw.get("explanation", "")
    if not explanation_text:
        raise ValueError("LLM 응답에 'explanation' 필드가 비어 있습니다")

    confidence_raw = raw.get("confidence", 50)
    confidence = max(0.0, min(1.0, float(confidence_raw) / 100.0))

    indicators: List[TradeIndicatorSnapshot] = []
    for ind in raw.get("indicators", []):
        if isinstance(ind, dict):
            indicators.append(
                TradeIndicatorSnapshot(
                    name=str(ind.get("name", "Unknown")),
                    value=float(ind.get("value", 0.0)),
                    interpretation=str(ind.get("interpretation", "")),
                )
            )

    news_sentiment: Optional[TradeNewsSentiment] = None
    ns_raw = raw.get("news_sentiment")
    if isinstance(ns_raw, dict):
        score = float(ns_raw.get("score", 0.0))
        score = max(-1.0, min(1.0, score))
        headlines = [str(h) for h in ns_raw.get("headlines", []) if h]
        news_sentiment = TradeNewsSentiment(score=score, headlines=headlines)

    return TradeExplanation(
        explanation=explanation_text,
        confidence=confidence,
        indicators=indicators,
        news_sentiment=news_sentiment,
    )
