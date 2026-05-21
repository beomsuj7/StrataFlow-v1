"""
Unit Tests for LLM Feature Modules
===================================

Tests rag/vision/briefing/earnings modules:
- Prompt construction (pure logic)
- Response parsing (pure logic)
- Error handling & fallbacks
- Input validation
"""
import base64
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from shared.core.timezone import KST


# =============================================
# Shared Mock LLM
# =============================================


@dataclass
class MockLLMResponse:
    content: str


class MockLLMAdapter:
    """Fake LLM adapter that returns a configurable response."""

    def __init__(self, response_text="mock response"):
        self._text = response_text
        self.call_count = 0

    async def generate(self, prompt, max_tokens=1000, temperature=0.7, **kw):
        self.call_count += 1
        return MockLLMResponse(content=self._text)

    async def close(self):
        pass


class MockPromptManager:
    """Fake prompt manager that returns simple rendered text."""

    def render(self, template_name, **variables):
        parts = [f"{template_name}:"]
        for k, v in variables.items():
            parts.append(f"  {k}={v}")
        return "\n".join(parts)


# =============================================
# Test: RAG Pipeline -- format_context
# =============================================


class TestRAGFormatContext:
    def _make_rag(self, llm=None, vectorizer=None):
        from app.features.llm.rag import RAGPipeline

        session = AsyncMock()
        rag = RAGPipeline.__new__(RAGPipeline)
        rag.session = session
        rag.llm = llm
        rag.vectorizer = vectorizer
        rag.prompt_manager = MockPromptManager()
        return rag

    def _doc(self, title="News", similarity=0.85, summary="Summary text"):
        return {
            "title": title,
            "published_at": datetime(2026, 1, 15, tzinfo=KST),
            "summary": summary,
            "similarity": similarity,
        }

    def test_empty_documents_returns_fallback(self):
        """Empty doc list -> 'No relevant historical context found.'"""
        rag = self._make_rag()
        result = rag.format_context([])
        assert result == "No relevant historical context found."

    def test_document_formatting(self):
        """Documents are formatted with index, date, title, summary, similarity."""
        rag = self._make_rag()
        result = rag.format_context([self._doc(title="Earnings Beat", similarity=0.92)])
        assert "[1]" in result
        assert "2026-01-15" in result
        assert "Earnings Beat" in result
        assert "0.92" in result

    def test_truncates_at_max_length(self):
        """Stops adding docs when max_length exceeded."""
        rag = self._make_rag()
        docs = [self._doc(title=f"News {i}", summary="A" * 100) for i in range(20)]
        result = rag.format_context(docs, max_length=300)
        assert len(result) <= 300 + 200  # some margin for last doc


class TestRAGValidateSignal:
    def _make_rag(self, vectorizer=None, llm=None):
        from app.features.llm.rag import RAGPipeline

        rag = RAGPipeline.__new__(RAGPipeline)
        rag.session = AsyncMock()
        rag.llm = llm
        rag.vectorizer = vectorizer
        rag.prompt_manager = MockPromptManager()
        return rag

    async def test_no_vectorizer_returns_hold(self):
        """No vectorizer -> recommendation=HOLD, is_valid=False."""
        rag = self._make_rag(vectorizer=None)
        result = await rag.validate_signal_with_history(
            symbol="005930",
            signal_type="BUY",
            current_price=Decimal("70000"),
            indicators="RSI=30, MACD=bullish",
        )
        assert result["recommendation"] == "HOLD"
        assert result["is_valid"] is False


class TestRAGAnswerQuestion:
    def _make_rag(self, vectorizer=None, llm=None):
        from app.features.llm.rag import RAGPipeline

        rag = RAGPipeline.__new__(RAGPipeline)
        rag.session = AsyncMock()
        rag.llm = llm
        rag.vectorizer = vectorizer
        rag.prompt_manager = MockPromptManager()
        return rag

    async def test_no_docs_fallback(self):
        """No docs retrieved -> confidence=0.0 and descriptive default answer."""
        vectorizer = AsyncMock()
        vectorizer.search.return_value = []
        rag = self._make_rag(vectorizer=vectorizer)
        # Mock retrieve_context to return empty
        rag.retrieve_context = AsyncMock(return_value=[])

        result = await rag.answer_question("What happened?")

        assert result["confidence"] == 0.0
        assert result["sources"] == []
        assert "context" in result["answer"].lower() or "don't" in result["answer"].lower()


# =============================================
# Test: Vision Analysis -- Pure Methods
# =============================================


class TestVisionBuildPrompt:
    def _make_vision(self):
        from app.features.llm.vision import VisionAnalysisService

        svc = VisionAnalysisService.__new__(VisionAnalysisService)
        svc.model = "gpt-4-vision-preview"
        svc.max_tokens = 500
        svc._api_key = None
        svc._client = None
        return svc

    def test_patterns_focus_prompt(self):
        """Patterns focus includes pattern-specific keywords."""
        svc = self._make_vision()
        prompt = svc._build_analysis_prompt(symbol="AAPL", timeframe="1D", focus="patterns")
        assert "Head and Shoulders" in prompt
        assert "Confidence level" in prompt
        assert "for AAPL" in prompt

    def test_levels_focus_prompt(self):
        svc = self._make_vision()
        prompt = svc._build_analysis_prompt(symbol=None, timeframe="4H", focus="levels")
        assert "support" in prompt.lower()
        assert "resistance" in prompt.lower()
        # No symbol -> no "for xxx"
        assert "for " not in prompt.split("chart")[0]  # before "chart"

    def test_trends_focus_prompt(self):
        svc = self._make_vision()
        prompt = svc._build_analysis_prompt(symbol="005930", timeframe="1W", focus="trends")
        assert "trend direction" in prompt.lower() or "primary trend" in prompt.lower()

    def test_volume_focus_prompt(self):
        svc = self._make_vision()
        prompt = svc._build_analysis_prompt(symbol=None, timeframe="1D", focus="volume")
        assert "volume" in prompt.lower()

    def test_default_focus_prompt(self):
        svc = self._make_vision()
        prompt = svc._build_analysis_prompt(symbol=None, timeframe="1D", focus="comprehensive")
        assert "comprehensive" in prompt.lower() or "chart patterns" in prompt.lower()

    def test_no_symbol_in_prompt(self):
        svc = self._make_vision()
        prompt = svc._build_analysis_prompt(symbol=None, timeframe="1D", focus="patterns")
        assert "for " not in prompt.split("chart ")[0]


class TestVisionParseAnalysis:
    def _make_vision(self):
        from app.features.llm.vision import VisionAnalysisService

        svc = VisionAnalysisService.__new__(VisionAnalysisService)
        return svc

    def test_detects_bullish_sentiment(self):
        """3x bullish, 1x bearish -> sentiment='bullish'."""
        svc = self._make_vision()
        text = "The chart shows bullish momentum. This is bullish. Very bullish. One bearish divergence."
        result = svc._parse_analysis(text, "patterns")
        assert result["sentiment"] == "bullish"

    def test_detects_bearish_sentiment(self):
        svc = self._make_vision()
        text = "Bearish signals. Bearish divergence. One bullish candle."
        result = svc._parse_analysis(text, "patterns")
        assert result["sentiment"] == "bearish"

    def test_neutral_sentiment(self):
        svc = self._make_vision()
        text = "The stock is moving sideways."
        result = svc._parse_analysis(text, "patterns")
        assert result["sentiment"] == "neutral"

    def test_extracts_patterns(self):
        """Text containing pattern keywords -> patterns list populated."""
        svc = self._make_vision()
        text = "I see a Double Top forming at $150.\nAlso a Triangle pattern near support."
        result = svc._parse_analysis(text, "patterns")
        pattern_names = [p["pattern"].lower() for p in result["patterns"]]
        assert "double top" in pattern_names
        assert "triangle" in pattern_names

    def test_detects_uptrend(self):
        svc = self._make_vision()
        text = "The stock is in a clear uptrend."
        result = svc._parse_analysis(text, "trends")
        assert result["trend"]["direction"] == "uptrend"

    def test_detects_downtrend(self):
        svc = self._make_vision()
        text = "The stock shows a strong downtrend."
        result = svc._parse_analysis(text, "trends")
        assert result["trend"]["direction"] == "downtrend"

    def test_summary_from_first_paragraph(self):
        svc = self._make_vision()
        text = "Main overview of the chart.\n\nDetailed analysis follows."
        result = svc._parse_analysis(text, "patterns")
        assert result["summary"] == "Main overview of the chart."


class TestVisionAnalyzeChart:
    def _make_vision(self):
        from app.features.llm.vision import VisionAnalysisService

        svc = VisionAnalysisService.__new__(VisionAnalysisService)
        svc.model = "gpt-4-vision-preview"
        svc.max_tokens = 500
        svc._api_key = None
        svc._client = None
        return svc

    async def test_no_image_provided_returns_error(self):
        """No image source -> success=False with error message."""
        svc = self._make_vision()
        result = await svc.analyze_chart()
        assert result["success"] is False
        assert "Must provide" in result["error"]


class TestVisionEncodeImageBytes:
    def _make_vision(self):
        from app.features.llm.vision import VisionAnalysisService

        svc = VisionAnalysisService.__new__(VisionAnalysisService)
        return svc

    def test_base64_roundtrip(self):
        """Encoding bytes -> base64 -> decoding back matches original."""
        svc = self._make_vision()
        original = b"fake image data for testing"
        encoded = svc._encode_image_bytes(original)
        decoded = base64.b64decode(encoded)
        assert decoded == original


# =============================================
# Test: Daily Briefing Generator
# =============================================


class TestDailyBriefing:
    def _make_briefing(self, llm=None):
        from app.features.llm.briefing import DailyBriefingGenerator

        gen = DailyBriefingGenerator.__new__(DailyBriefingGenerator)
        gen.session = AsyncMock()
        gen.llm = llm
        gen.prompt_manager = MockPromptManager()
        return gen

    async def test_generate_briefing_no_llm_returns_fallback(self):
        """No LLM adapter -> data-driven fallback briefing dict."""
        gen = self._make_briefing(llm=None)
        gen.get_market_summary = AsyncMock(return_value="KOSPI: +0.5%")
        gen.get_top_news = AsyncMock(return_value=[])
        gen.get_portfolio_status = AsyncMock(return_value="Portfolio: W10M")
        result = await gen.generate_briefing()
        assert "error" not in result
        assert "date" in result
        assert "briefing" in result
        assert isinstance(result["briefing"], str)
        assert "format" in result
        assert "generated_at" in result

    async def test_generate_briefing_success_structure(self):
        """With LLM, returns dict with date, briefing, format, etc."""
        llm = MockLLMAdapter("Today's market briefing content")
        gen = self._make_briefing(llm=llm)
        # Mock data-gathering methods
        gen.get_market_summary = AsyncMock(return_value="KOSPI: +1.2%")
        gen.get_top_news = AsyncMock(return_value=[])
        gen.get_portfolio_status = AsyncMock(return_value="Portfolio: W10M")

        result = await gen.generate_briefing(target_date=date(2026, 3, 1))

        assert result["date"] == "2026-03-01"
        assert "briefing" in result
        assert result["format"] == "markdown"
        assert "generated_at" in result

    async def test_get_market_summary_db_error_returns_unavailable(self):
        """DB exception -> 'Market data unavailable.'"""
        gen = self._make_briefing()
        gen.session.execute = AsyncMock(side_effect=RuntimeError("connection lost"))

        result = await gen.get_market_summary(target_date=date(2026, 1, 1))

        assert result == "Market data unavailable."

    async def test_get_top_news_db_error_returns_empty(self):
        """DB exception -> empty list."""
        gen = self._make_briefing()
        gen.session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        result = await gen.get_top_news()

        assert result == []


# =============================================
# Test: Earnings Summarizer
# =============================================


class TestEarningsSummarizer:
    def _make_earnings(self, llm=None):
        from app.features.llm.earnings import EarningsSummarizer

        es = EarningsSummarizer.__new__(EarningsSummarizer)
        es.session = AsyncMock()
        es.llm = llm
        es.prompt_manager = MockPromptManager()
        es.http_client = AsyncMock()
        return es

    async def test_fetch_transcript_unknown_source_returns_none(self):
        """Unknown source -> None."""
        es = self._make_earnings()
        result = await es.fetch_transcript("005930", 2026, 1, source="INVALID_SOURCE")
        assert result is None

    async def test_fetch_transcript_dart_source(self):
        """DART source routes to _fetch_from_dart (placeholder returns None)."""
        es = self._make_earnings()
        result = await es.fetch_transcript("005930", 2026, 1, source="DART")
        assert result is None  # Placeholder implementation

    async def test_summarize_transcript_no_llm_returns_error(self):
        """No LLM adapter -> error dict."""
        es = self._make_earnings(llm=None)
        result = await es.summarize_transcript("Samsung", "005930", 2026, 1, "transcript text")
        assert "error" in result
        assert "LLM not available" in result["error"]

    async def test_summarize_transcript_truncation(self):
        """Transcript > max_length gets truncated with [...truncated] suffix."""
        llm = MockLLMAdapter("Summary result")
        es = self._make_earnings(llm=llm)

        long_transcript = "A" * 10000
        # The method should truncate and still work
        result = await es.summarize_transcript(
            "Samsung", "005930", 2026, 1, long_transcript, max_length=500
        )
        # Should proceed without error (LLM called with truncated text)
        assert llm.call_count == 1

    async def test_summarize_earnings_call_no_transcript(self):
        """When transcript is None -> error dict."""
        es = self._make_earnings(llm=MockLLMAdapter())
        # Make fetch_transcript return None
        es.fetch_transcript = AsyncMock(return_value=None)

        result = await es.summarize_earnings_call("005930", "Samsung", 2026, 1)

        assert "error" in result
        assert "not available" in result["error"].lower() or "Transcript" in result["error"]
