"""
Unit tests for ``backend.app.domain.entities.ai_analysis``

Tests constants, frozen VOs, and pure functions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pytest

from app.domain.entities.ai_analysis import (
    BULLISH_THRESHOLD,
    BEARISH_THRESHOLD,
    VALID_SENTIMENTS,
    SENTIMENT_RECOMMENDATION_MAP,
    NEGATIVE_KEYWORDS,
    MAX_SENTIMENT_HISTORY,
    DEFAULT_OPPORTUNITY_SCORE_DECAY,
    SentimentCounts,
    OverallSentiment,
    ArticleSentimentDetail,
    StockAnalysisResult,
    ScoredOpportunity,
    SentimentSnapshot,
    TradeExplanation,
    TradeIndicatorSnapshot,
    TradeNewsSentiment,
    count_article_sentiments,
    determine_overall_sentiment,
    build_article_sentiment_details,
    classify_risk_factors,
    derive_recommendation,
    build_stock_analysis,
    compute_base_opportunity_score,
    score_opportunities,
    filter_sentiment_history,
    build_trade_explanation_prompt,
    parse_trade_explanation_response,
)


# --- Fake article for testing ------------------------------------
@dataclass
class FakeArticle:
    id: Optional[str] = "art-1"
    title: str = "Test Article"
    sentiment: Optional[str] = None
    sentiment_score: Optional[float] = None
    published_at: Optional[str] = "2026-02-22T10:00:00"


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
class TestConstants:
    def test_bullish_threshold(self):
        assert BULLISH_THRESHOLD == 1.5

    def test_bearish_threshold(self):
        assert BEARISH_THRESHOLD == 1.5

    def test_valid_sentiments(self):
        assert VALID_SENTIMENTS == {"BULLISH", "BEARISH", "NEUTRAL"}

    def test_recommendation_map(self):
        assert SENTIMENT_RECOMMENDATION_MAP == {"BULLISH": "buy", "BEARISH": "sell", "NEUTRAL": "hold"}

    def test_negative_keywords_is_frozenset(self):
        assert isinstance(NEGATIVE_KEYWORDS, frozenset)

    def test_max_sentiment_history(self):
        assert MAX_SENTIMENT_HISTORY == 1000

    def test_default_decay(self):
        assert DEFAULT_OPPORTUNITY_SCORE_DECAY == 3


# ------------------------------------------------------------------
# VO immutability
# ------------------------------------------------------------------
class TestVOImmutability:
    def test_sentiment_counts_frozen(self):
        c = SentimentCounts(positive=1, negative=2, neutral=3)
        with pytest.raises(AttributeError):
            c.positive = 99

    def test_scored_opportunity_frozen(self):
        o = ScoredOpportunity(symbol="005930", reason="test", total_score=80, sentiment="BULLISH", type="ai", timestamp="t")
        with pytest.raises(AttributeError):
            o.total_score = 0

    def test_stock_analysis_result_frozen(self):
        r = StockAnalysisResult(symbol="X", analysis="a", sentiment="bullish", key_metrics={}, pros=[], cons=[], recommendation="buy")
        with pytest.raises(AttributeError):
            r.recommendation = "sell"

    def test_sentiment_snapshot_frozen(self):
        s = SentimentSnapshot(timestamp="t", sentiment="BULLISH", score=80, source="test")
        with pytest.raises(AttributeError):
            s.score = 0


# ------------------------------------------------------------------
# count_article_sentiments
# ------------------------------------------------------------------
class TestCountArticleSentiments:
    def test_all_positive(self):
        articles = [FakeArticle(sentiment="positive"), FakeArticle(sentiment="Positive High")]
        c = count_article_sentiments(articles)
        assert c.positive == 2
        assert c.negative == 0
        assert c.neutral == 0

    def test_all_negative(self):
        articles = [FakeArticle(sentiment="negative"), FakeArticle(sentiment="very negative")]
        c = count_article_sentiments(articles)
        assert c.negative == 2

    def test_mixed(self):
        articles = [
            FakeArticle(sentiment="positive"),
            FakeArticle(sentiment="negative"),
            FakeArticle(sentiment=None),
        ]
        c = count_article_sentiments(articles)
        assert c.positive == 1
        assert c.negative == 1
        assert c.neutral == 1

    def test_empty(self):
        c = count_article_sentiments([])
        assert c == SentimentCounts(0, 0, 0)

    def test_none_sentiment_is_neutral(self):
        articles = [FakeArticle(sentiment=None)]
        c = count_article_sentiments(articles)
        assert c.neutral == 1


# ------------------------------------------------------------------
# determine_overall_sentiment
# ------------------------------------------------------------------
class TestDetermineOverallSentiment:
    def test_bullish(self):
        assert determine_overall_sentiment(SentimentCounts(10, 3, 5)) == "BULLISH"

    def test_bearish(self):
        assert determine_overall_sentiment(SentimentCounts(2, 10, 5)) == "BEARISH"

    def test_neutral_balanced(self):
        assert determine_overall_sentiment(SentimentCounts(5, 5, 5)) == "NEUTRAL"

    def test_edge_exactly_at_threshold(self):
        # positive == negative * 1.5 -> NOT greater, so NEUTRAL
        assert determine_overall_sentiment(SentimentCounts(6, 4, 0)) == "NEUTRAL"

    def test_just_above_bullish(self):
        # 7 > 4 * 1.5 (6.0) -> BULLISH
        assert determine_overall_sentiment(SentimentCounts(7, 4, 0)) == "BULLISH"

    def test_zero_counts(self):
        assert determine_overall_sentiment(SentimentCounts(0, 0, 0)) == "NEUTRAL"


# ------------------------------------------------------------------
# build_article_sentiment_details
# ------------------------------------------------------------------
class TestBuildArticleSentimentDetails:
    def test_basic(self):
        articles = [FakeArticle(id="1", title="Test", sentiment="positive", sentiment_score=0.85)]
        details = build_article_sentiment_details(articles)
        assert len(details) == 1
        assert details[0].article_id == "1"
        assert details[0].score == 85

    def test_none_id(self):
        articles = [FakeArticle(id=None)]
        details = build_article_sentiment_details(articles)
        assert details[0].article_id == "unknown"

    def test_none_sentiment_score_defaults_50(self):
        articles = [FakeArticle(sentiment_score=None)]
        details = build_article_sentiment_details(articles)
        assert details[0].score == 50

    def test_none_sentiment_defaults_neutral(self):
        articles = [FakeArticle(sentiment=None)]
        details = build_article_sentiment_details(articles)
        assert details[0].sentiment == "NEUTRAL"

    def test_returns_article_sentiment_detail_type(self):
        articles = [FakeArticle()]
        details = build_article_sentiment_details(articles)
        assert isinstance(details[0], ArticleSentimentDetail)


# ------------------------------------------------------------------
# classify_risk_factors
# ------------------------------------------------------------------
class TestClassifyRiskFactors:
    def test_mixed(self):
        factors = ["Strong earnings growth", "하락 리스크 존재", "New product launch"]
        pros, cons = classify_risk_factors(factors)
        assert "Strong earnings growth" in pros
        assert "하락 리스크 존재" in cons

    def test_all_risks(self):
        factors = ["risk factor A", "우려 사항"]
        pros, cons = classify_risk_factors(factors, short_term_strategy="Buy tech")
        assert pros == ["Buy tech"]
        assert len(cons) == 2

    def test_no_factors(self):
        pros, cons = classify_risk_factors([])
        assert pros == ["N/A"]
        assert cons == ["No significant risks identified"]

    def test_no_risks_with_strategy(self):
        pros, cons = classify_risk_factors(["Good news"], "Hold steady")
        assert "Good news" in pros
        assert cons == ["No significant risks identified"]


# ------------------------------------------------------------------
# derive_recommendation
# ------------------------------------------------------------------
class TestDeriveRecommendation:
    def test_bullish(self):
        assert derive_recommendation("BULLISH") == "buy"

    def test_bearish(self):
        assert derive_recommendation("BEARISH") == "sell"

    def test_neutral(self):
        assert derive_recommendation("NEUTRAL") == "hold"

    def test_none_defaults_to_hold(self):
        assert derive_recommendation(None) == "hold"

    def test_unknown_defaults_to_hold(self):
        assert derive_recommendation("UNKNOWN") == "hold"


# ------------------------------------------------------------------
# build_stock_analysis
# ------------------------------------------------------------------
class TestBuildStockAnalysis:
    def test_basic(self):
        result = build_stock_analysis(
            symbol="005930",
            market_summary="Strong momentum",
            sentiment="BULLISH",
            sentiment_score=75,
            opportunities=[{"symbol": "005930", "reason": "earnings"}, {"symbol": "000660", "reason": "x"}],
            risk_factors=["Global risk concerns"],
            short_term_strategy="Buy semiconductor",
        )
        assert isinstance(result, StockAnalysisResult)
        assert result.symbol == "005930"
        assert result.recommendation == "buy"
        assert result.sentiment == "bullish"
        assert result.key_metrics["opportunities_count"] == 1

    def test_no_opportunities(self):
        result = build_stock_analysis(
            symbol="X", market_summary="", sentiment="NEUTRAL",
            sentiment_score=0, opportunities=None, risk_factors=None,
            short_term_strategy=None,
        )
        assert result.recommendation == "hold"
        assert result.key_metrics["opportunities_count"] == 0


# ------------------------------------------------------------------
# compute_base_opportunity_score
# ------------------------------------------------------------------
class TestComputeBaseOpportunityScore:
    def test_max_sentiment(self):
        assert compute_base_opportunity_score(100) == 100

    def test_min_sentiment(self):
        assert compute_base_opportunity_score(-100) == 0

    def test_zero_sentiment(self):
        assert compute_base_opportunity_score(0) == 50

    def test_clamped_above(self):
        assert compute_base_opportunity_score(200) == 100

    def test_clamped_below(self):
        assert compute_base_opportunity_score(-300) == 0


# ------------------------------------------------------------------
# score_opportunities
# ------------------------------------------------------------------
class TestScoreOpportunities:
    def test_basic_scoring(self):
        opps = [{"symbol": "A", "reason": "r1"}, {"symbol": "B", "reason": "r2"}]
        result = score_opportunities(
            raw_opportunities=opps, sentiment_score=60, sentiment_label="BULLISH",
            timestamp="t",
        )
        assert len(result) == 2
        assert result[0].total_score > result[1].total_score

    def test_min_score_filter(self):
        opps = [{"symbol": f"S{i}", "reason": "r"} for i in range(20)]
        result = score_opportunities(
            raw_opportunities=opps, sentiment_score=0, sentiment_label="NEUTRAL",
            min_score=48,
        )
        assert all(o.total_score >= 48 for o in result)

    def test_limit(self):
        opps = [{"symbol": f"S{i}", "reason": "r"} for i in range(10)]
        result = score_opportunities(
            raw_opportunities=opps, sentiment_score=100, sentiment_label="BULLISH",
            limit=3,
        )
        assert len(result) == 3

    def test_empty_opportunities(self):
        result = score_opportunities(
            raw_opportunities=[], sentiment_score=50, sentiment_label="NEUTRAL",
        )
        assert result == []

    def test_non_dict_items_skipped(self):
        result = score_opportunities(
            raw_opportunities=["not_a_dict", 42, {"symbol": "X", "reason": "r"}],
            sentiment_score=50, sentiment_label="NEUTRAL",
        )
        assert len(result) == 1


# ------------------------------------------------------------------
# filter_sentiment_history
# ------------------------------------------------------------------
class TestFilterSentimentHistory:
    @pytest.fixture
    def snapshots(self):
        return [
            SentimentSnapshot(timestamp="2026-02-22T09:00:00", sentiment="BULLISH", score=60, source="ai"),
            SentimentSnapshot(timestamp="2026-02-22T10:00:00", sentiment="NEUTRAL", score=50, source="ai"),
            SentimentSnapshot(timestamp="2026-02-22T11:00:00", sentiment="BEARISH", score=30, source="ai"),
            SentimentSnapshot(timestamp="2026-02-22T12:00:00", sentiment="BULLISH", score=70, source="ai"),
        ]

    def test_filter_by_cutoff(self, snapshots):
        result = filter_sentiment_history(snapshots, cutoff_iso="2026-02-22T10:30:00")
        assert len(result) == 2  # 11:00 and 12:00

    def test_most_recent_first(self, snapshots):
        result = filter_sentiment_history(snapshots, cutoff_iso="2026-02-22T00:00:00")
        assert result[0].timestamp == "2026-02-22T12:00:00"

    def test_limit(self, snapshots):
        result = filter_sentiment_history(snapshots, cutoff_iso="2026-02-22T00:00:00", limit=2)
        assert len(result) == 2

    def test_empty(self):
        result = filter_sentiment_history([], cutoff_iso="2026-01-01T00:00:00")
        assert result == []


# ------------------------------------------------------------------
# Trade Explanation VOs
# ------------------------------------------------------------------
class TestTradeIndicatorSnapshot:
    def test_frozen(self):
        ind = TradeIndicatorSnapshot(name="RSI(14)", value=32.5, interpretation="과매도")
        with pytest.raises(AttributeError):
            ind.name = "MACD"  # type: ignore[misc]

    def test_fields(self):
        ind = TradeIndicatorSnapshot(name="MACD", value=1.15, interpretation="골든크로스")
        assert ind.name == "MACD"
        assert ind.value == 1.15
        assert ind.interpretation == "골든크로스"


class TestTradeNewsSentiment:
    def test_frozen(self):
        ns = TradeNewsSentiment(score=0.6, headlines=["뉴스1"])
        with pytest.raises(AttributeError):
            ns.score = 0.8  # type: ignore[misc]

    def test_fields(self):
        ns = TradeNewsSentiment(score=-0.3, headlines=["헤드라인A", "헤드라인B"])
        assert ns.score == -0.3
        assert len(ns.headlines) == 2


class TestTradeExplanation:
    def test_frozen(self):
        te = TradeExplanation(
            explanation="test", confidence=0.7,
            indicators=[TradeIndicatorSnapshot(name="RSI", value=30, interpretation="과매도")],
        )
        with pytest.raises(AttributeError):
            te.confidence = 0.9  # type: ignore[misc]

    def test_optional_news_sentiment_default_none(self):
        te = TradeExplanation(explanation="x", confidence=0.5, indicators=[])
        assert te.news_sentiment is None

    def test_with_news_sentiment(self):
        ns = TradeNewsSentiment(score=0.4, headlines=["긍정 뉴스"])
        te = TradeExplanation(
            explanation="분석", confidence=0.8,
            indicators=[], news_sentiment=ns,
        )
        assert te.news_sentiment is not None
        assert te.news_sentiment.score == 0.4


# ------------------------------------------------------------------
# build_trade_explanation_prompt
# ------------------------------------------------------------------
class TestBuildTradeExplanationPrompt:
    def test_basic_prompt_contains_order_info(self):
        prompt = build_trade_explanation_prompt(
            order_id="abc-123",
            symbol="005930",
            side="BUY",
            order_type="LIMIT",
            quantity=100,
            status="FILLED",
            created_at="2026-02-24T10:00:00",
        )
        assert "abc-123" in prompt
        assert "005930" in prompt
        assert "BUY" in prompt
        assert "LIMIT" in prompt
        assert "100" in prompt
        assert "FILLED" in prompt

    def test_includes_price_when_provided(self):
        prompt = build_trade_explanation_prompt(
            order_id="x", symbol="S", side="SELL",
            order_type="LIMIT", quantity=50,
            status="FILLED", created_at="2026-02-24T10:00:00",
            price="75000", filled_price="74800",
        )
        assert "75000" in prompt
        assert "74800" in prompt

    def test_includes_strategy_name(self):
        prompt = build_trade_explanation_prompt(
            order_id="x", symbol="S", side="BUY",
            order_type="MARKET", quantity=10,
            status="FILLED", created_at="2026-02-24T10:00:00",
            strategy_name="VWAP",
        )
        assert "VWAP" in prompt

    def test_no_news_context_shows_fallback(self):
        prompt = build_trade_explanation_prompt(
            order_id="x", symbol="S", side="BUY",
            order_type="MARKET", quantity=10,
            status="FILLED", created_at="2026-02-24T10:00:00",
        )
        assert "관련 뉴스 없음" in prompt

    def test_with_news_context(self):
        prompt = build_trade_explanation_prompt(
            order_id="x", symbol="005930", side="BUY",
            order_type="MARKET", quantity=10,
            status="FILLED", created_at="2026-02-24T10:00:00",
            news_context="1. 삼성전자 실적 호조\n2. 반도체 수요 증가",
        )
        assert "삼성전자 실적 호조" in prompt
        assert "관련 뉴스 없음" not in prompt

    def test_json_structure_hint_present(self):
        prompt = build_trade_explanation_prompt(
            order_id="x", symbol="S", side="BUY",
            order_type="MARKET", quantity=10,
            status="FILLED", created_at="2026-02-24T10:00:00",
        )
        assert '"explanation"' in prompt
        assert '"confidence"' in prompt
        assert '"indicators"' in prompt
        assert '"news_sentiment"' in prompt


# ------------------------------------------------------------------
# parse_trade_explanation_response
# ------------------------------------------------------------------
class TestParseTradeExplanationResponse:
    def test_valid_full_response(self):
        raw = {
            "explanation": "## 매매 근거\n\n이 매매는...",
            "confidence": 75,
            "indicators": [
                {"name": "RSI(14)", "value": 32.5, "interpretation": "과매도 근접"},
                {"name": "MACD", "value": 1.15, "interpretation": "골든크로스"},
            ],
            "news_sentiment": {
                "score": 0.6,
                "headlines": ["긍정 뉴스 1", "긍정 뉴스 2"],
            },
        }
        result = parse_trade_explanation_response(raw)
        assert isinstance(result, TradeExplanation)
        assert result.explanation == "## 매매 근거\n\n이 매매는..."
        assert result.confidence == 0.75  # 75/100
        assert len(result.indicators) == 2
        assert result.indicators[0].name == "RSI(14)"
        assert result.news_sentiment is not None
        assert result.news_sentiment.score == 0.6
        assert len(result.news_sentiment.headlines) == 2

    def test_confidence_clamped_to_0_1(self):
        raw = {"explanation": "x", "confidence": 150, "indicators": []}
        result = parse_trade_explanation_response(raw)
        assert result.confidence == 1.0

        raw2 = {"explanation": "x", "confidence": -20, "indicators": []}
        result2 = parse_trade_explanation_response(raw2)
        assert result2.confidence == 0.0

    def test_missing_explanation_raises(self):
        with pytest.raises(ValueError, match="explanation"):
            parse_trade_explanation_response({"confidence": 50})

    def test_empty_explanation_raises(self):
        with pytest.raises(ValueError, match="explanation"):
            parse_trade_explanation_response({"explanation": "", "confidence": 50})

    def test_non_dict_raises(self):
        with pytest.raises(ValueError, match="JSON 객체"):
            parse_trade_explanation_response("not a dict")  # type: ignore[arg-type]

    def test_missing_indicators_defaults_empty(self):
        raw = {"explanation": "ok", "confidence": 50}
        result = parse_trade_explanation_response(raw)
        assert result.indicators == []

    def test_news_sentiment_optional(self):
        raw = {"explanation": "ok", "confidence": 50, "indicators": []}
        result = parse_trade_explanation_response(raw)
        assert result.news_sentiment is None

    def test_news_sentiment_score_clamped(self):
        raw = {
            "explanation": "ok", "confidence": 50, "indicators": [],
            "news_sentiment": {"score": 5.0, "headlines": []},
        }
        result = parse_trade_explanation_response(raw)
        assert result.news_sentiment is not None
        assert result.news_sentiment.score == 1.0

    def test_invalid_indicator_skipped(self):
        raw = {
            "explanation": "ok", "confidence": 50,
            "indicators": [
                {"name": "RSI", "value": 30, "interpretation": "과매도"},
                "invalid_string_entry",
                42,
            ],
        }
        result = parse_trade_explanation_response(raw)
        assert len(result.indicators) == 1

    def test_default_confidence_when_missing(self):
        raw = {"explanation": "ok", "indicators": []}
        result = parse_trade_explanation_response(raw)
        assert result.confidence == 0.5  # default 50/100
