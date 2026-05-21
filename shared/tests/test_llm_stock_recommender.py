"""
LLM Stock Recommender Tests

LLMStockRecommender 모듈의 단위 테스트 스위트
LLM 호출, 응답 파싱, Fallback 처리 테스트
"""

import pytest
import json
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock
from dataclasses import dataclass

from shared.analysis.llm_stock_recommender import (
    LLMRecommendation,
    MarketAnalysis,
    LLMScreeningResult,
    LLMStockRecommender,
    STOCK_SCREENING_SYSTEM_PROMPT,
    STOCK_SCREENING_USER_PROMPT,
)


# ============================================
# Test Suite: LLMRecommendation
# ============================================


class TestLLMRecommendation:
    """LLMRecommendation 데이터클래스 테스트"""

    def test_default_values(self):
        """기본값 확인"""
        rec = LLMRecommendation(symbol="005930")
        assert rec.symbol == "005930"
        assert rec.name == ""
        assert rec.from_screener is False
        assert rec.priority == "medium"
        assert rec.target_action == ""

    def test_full_initialization(self):
        """모든 필드 초기화"""
        rec = LLMRecommendation(
            symbol="005930",
            name="삼성전자",
            from_screener=True,
            theme="반도체",
            reason="HBM 수요 증가",
            risk="미중 갈등",
            priority="high",
            target_action="눌림목대기",
        )
        assert rec.theme == "반도체"
        assert rec.priority == "high"


# ============================================
# Test Suite: MarketAnalysis / LLMScreeningResult
# ============================================


class TestMarketAnalysis:
    """MarketAnalysis 데이터클래스 테스트"""

    def test_default_values(self):
        """기본 중립 시장 분석"""
        analysis = MarketAnalysis()
        assert analysis.market_sentiment == "neutral"
        assert analysis.leading_themes == []
        assert analysis.key_factors == []


class TestLLMScreeningResult:
    """LLMScreeningResult 데이터클래스 테스트"""

    def test_default_values(self):
        """빈 결과"""
        result = LLMScreeningResult()
        assert result.recommendations == []
        assert result.excluded_symbols == []
        assert result.raw_response == ""


# ============================================
# Mock LLM Provider
# ============================================


@dataclass
class MockLLMResponse:
    """LLM 응답 모의 객체"""
    content: str


class MockLLMProvider:
    """모의 LLM 프로바이더"""

    def __init__(self, response_content: str = ""):
        self._response = response_content

    async def generate(self, prompt: str, system_prompt: str = "", **kwargs) -> MockLLMResponse:
        return MockLLMResponse(content=self._response)


# ============================================
# Test Suite: LLMStockRecommender - Response Parsing
# ============================================


class TestResponseParsing:
    """LLM 응답 파싱 테스트"""

    def _make_recommender(self) -> LLMStockRecommender:
        return LLMStockRecommender()

    def test_parse_valid_json(self):
        """정상 JSON 응답 파싱"""
        recommender = self._make_recommender()
        content = json.dumps({
            "market_analysis": {
                "leading_themes": ["AI", "반도체"],
                "market_sentiment": "bullish",
                "key_factors": ["미국 금리 인하 기대"]
            },
            "recommendations": [
                {
                    "symbol": "005930",
                    "name": "삼성전자",
                    "from_screener": True,
                    "theme": "반도체",
                    "reason": "HBM 수요 증가",
                    "risk": "미중 갈등",
                    "priority": "high",
                    "target_action": "매수감시"
                },
                {
                    "symbol": "000660",
                    "name": "SK하이닉스",
                    "from_screener": False,
                    "theme": "AI",
                    "reason": "엔비디아 협력",
                    "risk": "환율",
                    "priority": "medium",
                    "target_action": "돌파감시"
                },
            ],
            "excluded_symbols": [
                {"symbol": "035720", "reason": "수급 악화"}
            ],
        })

        result = recommender._parse_response(content)

        assert result.analysis.market_sentiment == "bullish"
        assert "AI" in result.analysis.leading_themes
        assert len(result.recommendations) == 2
        assert result.recommendations[0].symbol == "005930"
        assert result.recommendations[0].from_screener is True
        assert result.recommendations[0].priority == "high"
        assert result.recommendations[1].symbol == "000660"
        assert len(result.excluded_symbols) == 1

    def test_parse_json_in_code_block(self):
        """```json 코드블록 내 JSON 파싱"""
        recommender = self._make_recommender()
        content = """분석 결과입니다:

```json
{
    "market_analysis": {
        "leading_themes": ["바이오"],
        "market_sentiment": "neutral",
        "key_factors": []
    },
    "recommendations": [
        {"symbol": "068270", "name": "셀트리온", "from_screener": true, "theme": "바이오", "reason": "FDA 승인", "risk": "환율", "priority": "high", "target_action": "매수감시"}
    ],
    "excluded_symbols": []
}
```

추가 분석: 시장이 안정적입니다."""

        result = recommender._parse_response(content)

        assert result.analysis.market_sentiment == "neutral"
        assert len(result.recommendations) == 1
        assert result.recommendations[0].symbol == "068270"

    def test_parse_generic_code_block(self):
        """일반 ``` 코드블록 파싱"""
        recommender = self._make_recommender()
        content = """```
{
    "market_analysis": {"leading_themes": [], "market_sentiment": "bearish", "key_factors": []},
    "recommendations": [],
    "excluded_symbols": []
}
```"""

        result = recommender._parse_response(content)
        assert result.analysis.market_sentiment == "bearish"

    def test_parse_invalid_json(self):
        """잘못된 JSON -- 파싱 실패 시 graceful 처리"""
        recommender = self._make_recommender()
        content = "이것은 JSON이 아닙니다. 그냥 텍스트입니다."

        result = recommender._parse_response(content)

        # 파싱 실패해도 구조체는 반환
        assert isinstance(result, LLMScreeningResult)
        assert len(result.recommendations) == 0
        # key_factors에 에러 메시지 포함
        assert any("파싱 실패" in f for f in result.analysis.key_factors)

    def test_parse_partial_json(self):
        """recommendations만 있는 부분 JSON"""
        recommender = self._make_recommender()
        content = json.dumps({
            "recommendations": [
                {"symbol": "005930", "name": "삼성전자"}
            ]
        })

        result = recommender._parse_response(content)
        assert len(result.recommendations) == 1
        # market_analysis 없으면 기본값
        assert result.analysis.market_sentiment == "neutral"


# ============================================
# Test Suite: LLMStockRecommender - Candidate Formatting
# ============================================


class TestCandidateFormatting:
    """후보 목록 포맷팅 테스트"""

    def test_format_candidates(self):
        """스크리너 후보를 문자열로 포맷팅"""
        recommender = LLMStockRecommender()
        candidates = [
            {"symbol": "005930", "name": "삼성전자", "score": 85.0, "conditions_met": 5, "earnings_growth_pct": 30.0, "ma_alignment": "정배열"},
            {"symbol": "000660", "name": "SK하이닉스", "score": 70.0, "conditions_met": 4, "earnings_growth_pct": 20.0, "ma_alignment": "정배열(초기)"},
        ]

        result = recommender._format_candidates(candidates)

        assert "005930" in result
        assert "삼성전자" in result
        assert "85" in result
        assert "000660" in result

    def test_format_candidates_empty(self):
        """빈 후보 목록"""
        recommender = LLMStockRecommender()
        result = recommender._format_candidates([])
        assert "결과 없음" in result

    def test_format_candidates_max_50(self):
        """최대 50개까지만 포맷팅"""
        recommender = LLMStockRecommender()
        candidates = [
            {"symbol": f"{i:06d}", "name": f"종목{i}", "score": 50.0, "conditions_met": 3}
            for i in range(60)
        ]

        result = recommender._format_candidates(candidates)
        lines = [l for l in result.split("\n") if l.strip()]
        assert len(lines) <= 50

    def test_format_with_korean_keys(self):
        """한국어 키 사용 시 호환"""
        recommender = LLMStockRecommender()
        candidates = [
            {"종목코드": "005930", "종목명": "삼성전자", "종합점수": 85.0, "충족조건수": 5}
        ]
        result = recommender._format_candidates(candidates)
        assert "005930" in result


# ============================================
# Test Suite: LLMStockRecommender - Fallback
# ============================================


class TestFallbackResult:
    """LLM 비활성화 / 실패 시 대체 결과 테스트"""

    def test_fallback_result(self):
        """스크리너 결과를 그대로 반환"""
        recommender = LLMStockRecommender()
        candidates = [
            {"symbol": "005930", "name": "삼성전자"},
            {"symbol": "000660", "name": "SK하이닉스"},
        ]

        result = recommender._fallback_result(candidates, target_count=30)

        assert isinstance(result, LLMScreeningResult)
        assert len(result.recommendations) == 2
        assert result.recommendations[0].symbol == "005930"
        assert result.recommendations[0].from_screener is True
        assert "LLM 비활성화" in result.analysis.leading_themes[0]

    def test_fallback_respects_target_count(self):
        """target_count 제한 적용"""
        recommender = LLMStockRecommender()
        candidates = [
            {"symbol": f"{i:06d}", "name": f"종목{i}"} for i in range(50)
        ]

        result = recommender._fallback_result(candidates, target_count=10)
        assert len(result.recommendations) == 10


# ============================================
# Test Suite: LLMStockRecommender - Recommend (Integration)
# ============================================


class TestRecommend:
    """recommend() 메서드 통합 테스트"""

    @pytest.mark.asyncio
    async def test_recommend_with_mock_llm(self):
        """LLM 프로바이더 모의 객체로 정상 추천"""
        llm_response = json.dumps({
            "market_analysis": {
                "leading_themes": ["AI", "반도체"],
                "market_sentiment": "bullish",
                "key_factors": ["엔비디아 실적 호조"]
            },
            "recommendations": [
                {
                    "symbol": "005930",
                    "name": "삼성전자",
                    "from_screener": True,
                    "theme": "반도체",
                    "reason": "HBM3 양산",
                    "risk": "미중 갈등",
                    "priority": "high",
                    "target_action": "매수감시"
                }
            ],
            "excluded_symbols": [],
        })

        mock_llm = MockLLMProvider(response_content=llm_response)
        recommender = LLMStockRecommender(llm_provider=mock_llm)

        candidates = [
            {"symbol": "005930", "name": "삼성전자", "score": 85.0, "conditions_met": 5}
        ]

        result = await recommender.recommend(
            screener_candidates=candidates,
            market_context="코스피 2600 대",
            target_count=30,
        )

        assert isinstance(result, LLMScreeningResult)
        assert result.analysis.market_sentiment == "bullish"
        assert len(result.recommendations) == 1
        assert result.recommendations[0].symbol == "005930"
        assert result.raw_response != ""

    @pytest.mark.asyncio
    async def test_recommend_llm_none_fallback(self):
        """LLM이 None이면 fallback"""
        recommender = LLMStockRecommender(llm_provider=None)

        # _get_llm이 None 반환하도록 설정
        with patch.object(recommender, "_get_llm", new_callable=AsyncMock, return_value=None):
            candidates = [{"symbol": "005930", "name": "삼성전자"}]
            result = await recommender.recommend(
                screener_candidates=candidates,
                target_count=30,
            )

        assert len(result.recommendations) == 1
        assert result.recommendations[0].from_screener is True

    @pytest.mark.asyncio
    async def test_recommend_llm_exception_fallback(self):
        """LLM 호출 중 예외 발생 시 fallback"""
        mock_llm = MagicMock()
        mock_llm.generate = AsyncMock(side_effect=Exception("API Timeout"))

        recommender = LLMStockRecommender(llm_provider=mock_llm)

        candidates = [{"symbol": "005930", "name": "삼성전자"}]
        result = await recommender.recommend(
            screener_candidates=candidates,
            target_count=30,
        )

        # 예외 발생해도 결과 반환 (fallback)
        assert isinstance(result, LLMScreeningResult)
        assert len(result.recommendations) == 1

    @pytest.mark.asyncio
    async def test_recommend_empty_candidates(self):
        """후보 0개일 때"""
        mock_llm = MockLLMProvider(
            response_content=json.dumps({
                "market_analysis": {"leading_themes": [], "market_sentiment": "neutral", "key_factors": []},
                "recommendations": [],
                "excluded_symbols": [],
            })
        )
        recommender = LLMStockRecommender(llm_provider=mock_llm)

        result = await recommender.recommend(
            screener_candidates=[],
            target_count=30,
        )
        assert len(result.recommendations) == 0

    @pytest.mark.asyncio
    async def test_recommend_default_market_context(self):
        """market_context 미제공 시 기본 컨텍스트 사용"""
        mock_llm = MockLLMProvider(
            response_content=json.dumps({
                "market_analysis": {"leading_themes": [], "market_sentiment": "neutral", "key_factors": []},
                "recommendations": [],
                "excluded_symbols": [],
            })
        )
        recommender = LLMStockRecommender(llm_provider=mock_llm)

        result = await recommender.recommend(
            screener_candidates=[],
            market_context="",  # empty -> default
            target_count=30,
        )
        assert isinstance(result, LLMScreeningResult)


# ============================================
# Test Suite: LLMStockRecommender - Property
# ============================================


class TestLastResult:
    """last_result 속성 테스트"""

    def test_last_result_none_initially(self):
        """초기값 None"""
        recommender = LLMStockRecommender()
        assert recommender.last_result is None

    @pytest.mark.asyncio
    async def test_last_result_updated_after_recommend(self):
        """recommend() 호출 후 last_result 업데이트"""
        mock_llm = MockLLMProvider(
            response_content=json.dumps({
                "market_analysis": {"leading_themes": [], "market_sentiment": "neutral", "key_factors": []},
                "recommendations": [{"symbol": "005930", "name": "테스트"}],
                "excluded_symbols": [],
            })
        )
        recommender = LLMStockRecommender(llm_provider=mock_llm)

        await recommender.recommend(screener_candidates=[], target_count=30)
        assert recommender.last_result is not None
        assert len(recommender.last_result.recommendations) == 1


# ============================================
# Test Suite: Prompt Templates
# ============================================


class TestPromptTemplates:
    """프롬프트 템플릿 테스트"""

    def test_system_prompt_exists(self):
        """시스템 프롬프트가 비어있지 않음"""
        assert len(STOCK_SCREENING_SYSTEM_PROMPT) > 100
        assert "애널리스트" in STOCK_SCREENING_SYSTEM_PROMPT
        assert "JSON" in STOCK_SCREENING_SYSTEM_PROMPT

    def test_user_prompt_template_variables(self):
        """유저 프롬프트 템플릿 변수 포함 확인"""
        assert "${current_date}" in STOCK_SCREENING_USER_PROMPT
        assert "${candidate_count}" in STOCK_SCREENING_USER_PROMPT
        assert "${candidate_list}" in STOCK_SCREENING_USER_PROMPT
        assert "${market_context}" in STOCK_SCREENING_USER_PROMPT
        assert "${target_count}" in STOCK_SCREENING_USER_PROMPT

    def test_user_prompt_rendering(self):
        """유저 프롬프트 렌더링"""
        from string import Template

        rendered = Template(STOCK_SCREENING_USER_PROMPT).safe_substitute(
            current_date="2025년 1월 1일",
            candidate_count="5",
            candidate_list="테스트 후보",
            market_context="코스피 2600",
            target_count="30",
        )
        assert "2025년 1월 1일" in rendered
        assert "테스트 후보" in rendered
        assert "코스피 2600" in rendered
