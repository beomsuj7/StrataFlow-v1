"""
LLM Stock Recommender -- AI 기반 종목 추천 서비스

LLM을 활용하여 시장 트렌드 분석 및 종목 추천을 수행합니다.
스크리너 결과와 결합하여 최종 30종목 관심리스트를 생성합니다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)

# ------------------------------------------------------------------------------
# Data Models
# ------------------------------------------------------------------------------

STOCK_SCREENING_SYSTEM_PROMPT = """당신은 한국 주식시장 전문 애널리스트입니다.
현재 시장의 주도 테마, 섹터 동향, 거시경제 상황을 분석하여 
단기~스윙(1일~2주) 관점에서 유망한 종목을 추천합니다.

**분석 기준:**
1. 현재 시장의 주도 테마 (AI, 반도체, 바이오, 2차전지, 방산 등)
2. 글로벌 매크로 환경 (미국 금리, 환율, 유가 등)
3. 한국 시장 특수 상황 (수급, 정책, 이벤트)
4. 기술적 분석 관점의 매수 적기 종목

**응답 규칙:**
- 반드시 JSON 형식으로 응답
- 각 종목에 대해 추천 이유를 구체적으로 설명
- 리스크 요인도 함께 명시
- 종목코드는 KRX 6자리 코드 사용"""

STOCK_SCREENING_USER_PROMPT = """현재 날짜: ${current_date}

**기본 스크리닝에서 선별된 후보 종목 (${candidate_count}개):**
${candidate_list}

**최근 시장 동향:**
${market_context}

위 후보 종목들을 분석하고, 추가로 현재 시장 주도 테마에 부합하는 종목을 포함하여
최종 ${target_count}개의 관심종목을 추천해주세요.

**응답 형식 (JSON):**
```json
{
    "market_analysis": {
        "leading_themes": ["테마1", "테마2", "테마3"],
        "market_sentiment": "bullish/neutral/bearish",
        "key_factors": ["요인1", "요인2"]
    },
    "recommendations": [
        {
            "symbol": "005930",
            "name": "삼성전자",
            "from_screener": true,
            "theme": "반도체",
            "reason": "추천 이유 상세",
            "risk": "리스크 요인",
            "priority": "high/medium/low",
            "target_action": "매수감시/눌림목대기/돌파감시"
        }
    ],
    "excluded_symbols": [
        {
            "symbol": "000660",
            "reason": "제외 이유"
        }
    ]
}
```"""


@dataclass
class LLMRecommendation:
    """LLM 추천 종목 정보"""

    symbol: str
    name: str = ""
    from_screener: bool = False  # 스크리너에서 선별된 종목인지
    theme: str = ""
    reason: str = ""
    risk: str = ""
    priority: str = "medium"  # high / medium / low
    target_action: str = ""  # 매수감시 / 눌림목대기 / 돌파감시


@dataclass
class MarketAnalysis:
    """시장 분석 결과"""

    leading_themes: list[str] = field(default_factory=list)
    market_sentiment: str = "neutral"
    key_factors: list[str] = field(default_factory=list)


@dataclass
class LLMScreeningResult:
    """LLM 스크리닝 최종 결과"""

    analysis: MarketAnalysis = field(default_factory=MarketAnalysis)
    recommendations: list[LLMRecommendation] = field(default_factory=list)
    excluded_symbols: list[dict] = field(default_factory=list)
    raw_response: str = ""
    created_at: datetime = field(default_factory=datetime.now)


# ------------------------------------------------------------------------------
# LLM Stock Recommender
# ------------------------------------------------------------------------------


class LLMStockRecommender:
    """
    LLM 기반 종목 추천 서비스
    
    스크리너에서 선별된 후보 종목을 LLM이 분석하여:
    1. 현재 시장 주도 테마와의 부합도 평가
    2. 추가 유망 종목 제안
    3. 리스크가 높은 종목 제외 추천
    """

    def __init__(self, llm_provider=None):
        """
        Args:
            llm_provider: LLMProvider 인스턴스 (None이면 설정에서 자동 생성)
        """
        self._llm = llm_provider
        self._last_result: Optional[LLMScreeningResult] = None

    async def _get_llm(self):
        """LLM 프로바이더를 지연 초기화합니다."""
        if self._llm is not None:
            return self._llm

        try:
            from shared.core.config import settings

            if not settings.llm_enabled:
                logger.warning("LLM is disabled in settings. Using mock recommendations.")
                return None

            if settings.llm_provider == "gemini":
                from shared.clients.llm.gemini_adapter import GeminiAdapter

                self._llm = GeminiAdapter(
                    api_key=settings.gemini_api_key,
                    model=getattr(settings, "llm_model", "gemini-2.0-flash"),
                )
            elif settings.llm_provider == "openai":
                from shared.clients.llm.openai_adapter import OpenAIAdapter

                self._llm = OpenAIAdapter(
                    api_key=settings.openai_api_key,
                    model=settings.llm_model,
                )
            elif settings.llm_provider == "claude":
                from shared.clients.llm.claude_adapter import ClaudeAdapter

                self._llm = ClaudeAdapter(
                    api_key=settings.claude_api_key,
                    model=settings.llm_model,
                )
            else:
                logger.warning("Unknown LLM provider: %s", settings.llm_provider)
                return None

            return self._llm

        except Exception as e:
            logger.error("Failed to initialize LLM provider: %s", str(e))
            return None

    async def recommend(
        self,
        screener_candidates: list[dict],
        market_context: str = "",
        target_count: int = 30,
    ) -> LLMScreeningResult:
        """
        스크리너 후보를 LLM이 분석하여 최종 추천 종목을 선정합니다.
        
        Args:
            screener_candidates: 스크리너에서 선별된 종목 리스트 
                [{symbol, name, score, ...}, ...]
            market_context: 시장 상황 설명 (최근 뉴스, 지수 동향 등)
            target_count: 목표 종목 수 (기본 30개)
            
        Returns:
            LLMScreeningResult: 분석 결과 + 추천 종목
        """
        logger.info(
            "Starting LLM recommendation with %d candidates, target=%d",
            len(screener_candidates),
            target_count,
        )

        llm = await self._get_llm()

        if llm is None:
            # LLM 비활성화 -- 스크리너 결과를 그대로 반환
            return self._fallback_result(screener_candidates, target_count)

        try:
            # 후보 목록 포맷팅
            candidate_list = self._format_candidates(screener_candidates)

            if not market_context:
                market_context = self._get_default_market_context()

            # 프롬프트 렌더링
            from string import Template

            user_prompt = Template(STOCK_SCREENING_USER_PROMPT).safe_substitute(
                current_date=datetime.now().strftime("%Y년 %m월 %d일"),
                candidate_count=len(screener_candidates),
                candidate_list=candidate_list,
                market_context=market_context,
                target_count=target_count,
            )

            # LLM 호출
            response = await llm.generate(
                prompt=user_prompt,
                system_prompt=STOCK_SCREENING_SYSTEM_PROMPT,
                max_tokens=4000,
                temperature=0.4,
            )

            # 결과 파싱
            result = self._parse_response(response.content)
            result.raw_response = response.content
            self._last_result = result

            logger.info(
                "LLM recommendation complete: %d stocks, themes=%s, sentiment=%s",
                len(result.recommendations),
                result.analysis.leading_themes,
                result.analysis.market_sentiment,
            )

            return result

        except Exception as e:
            logger.error("LLM recommendation failed: %s", str(e), exc_info=True)
            return self._fallback_result(screener_candidates, target_count)

    def _format_candidates(self, candidates: list[dict]) -> str:
        """스크리너 후보를 LLM 입력용 문자열로 포맷팅"""
        lines = []
        for i, c in enumerate(candidates[:50], 1):  # 최대 50개까지
            symbol = c.get("symbol", c.get("종목코드", ""))
            name = c.get("name", c.get("종목명", ""))
            score = c.get("score", c.get("종합점수", 0))
            conditions = c.get("conditions_met", c.get("충족조건수", 0))
            earnings = c.get("earnings_growth_pct", c.get("영업이익증가율(%)", 0))
            ma_align = c.get("ma_alignment", c.get("이동평균배열", "N/A"))

            lines.append(
                f"{i}. [{symbol}] {name} -- 점수:{score}, "
                f"조건:{conditions}/5, 영업이익증가:{earnings}%, "
                f"이평배열:{ma_align}"
            )

        return "\n".join(lines) if lines else "(스크리너 결과 없음)"

    def _get_default_market_context(self) -> str:
        """기본 시장 상황 설명 (API 데이터 없을 때)"""
        return (
            "현재 시장 상황에 대한 구체적 데이터가 없습니다. "
            "일반적인 한국 시장 분석을 기반으로 추천해주세요."
        )

    def _parse_response(self, content: str) -> LLMScreeningResult:
        """LLM 응답을 파싱합니다."""
        result = LLMScreeningResult()

        try:
            # JSON 블록 추출 (코드 블록 내부일 수 있음)
            json_str = content
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                json_str = content.split("```")[1].split("```")[0]

            data = json.loads(json_str.strip())

            # 시장 분석 파싱
            if "market_analysis" in data:
                ma = data["market_analysis"]
                result.analysis = MarketAnalysis(
                    leading_themes=ma.get("leading_themes", []),
                    market_sentiment=ma.get("market_sentiment", "neutral"),
                    key_factors=ma.get("key_factors", []),
                )

            # 추천 종목 파싱
            if "recommendations" in data:
                for rec in data["recommendations"]:
                    result.recommendations.append(
                        LLMRecommendation(
                            symbol=str(rec.get("symbol", "")),
                            name=str(rec.get("name", "")),
                            from_screener=bool(rec.get("from_screener", False)),
                            theme=str(rec.get("theme", "")),
                            reason=str(rec.get("reason", "")),
                            risk=str(rec.get("risk", "")),
                            priority=str(rec.get("priority", "medium")),
                            target_action=str(rec.get("target_action", "")),
                        )
                    )

            # 제외 종목 파싱
            if "excluded_symbols" in data:
                result.excluded_symbols = data["excluded_symbols"]

        except (json.JSONDecodeError, KeyError, IndexError) as e:
            logger.warning("Failed to parse LLM response as JSON: %s", str(e))
            # 파싱 실패 시 원본 텍스트를 분석 결과에 저장
            result.analysis.key_factors = [f"LLM 응답 파싱 실패: {str(e)}"]

        return result

    def _fallback_result(
        self, candidates: list[dict], target_count: int
    ) -> LLMScreeningResult:
        """LLM 비활성화 또는 실패 시 스크리너 결과를 그대로 사용"""
        result = LLMScreeningResult()
        result.analysis = MarketAnalysis(
            leading_themes=["(LLM 비활성화 -- 스크리너 결과만 사용)"],
            market_sentiment="neutral",
            key_factors=["LLM 분석 불가 -- 기술적 스크리닝 결과 기반"],
        )

        for c in candidates[:target_count]:
            symbol = c.get("symbol", c.get("종목코드", ""))
            name = c.get("name", c.get("종목명", ""))
            result.recommendations.append(
                LLMRecommendation(
                    symbol=symbol,
                    name=name,
                    from_screener=True,
                    theme="(auto)",
                    reason="기술적 스크리닝 조건 충족",
                    priority="medium",
                    target_action="감시",
                )
            )

        return result

    @property
    def last_result(self) -> Optional[LLMScreeningResult]:
        return self._last_result
