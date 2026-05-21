"""
OpenRouter LLM Adapter

Implements the LLMProvider interface using OpenRouter.ai's unified API,
which is OpenAI-compatible. Supports automatic fallback across multiple
free models.

Free models (in priority order):
    1. inclusionAI: Ring-2.6-1T
    2. OpenAI: gpt-oss-120b
    3. NVIDIA: Nemotron 3 Super
    4. Google: Gemma 4 31B
"""

import asyncio
import json
from typing import Dict, List, Optional, Any

from shared.core.logger import get_logger

try:
    from openai import AsyncOpenAI
except ImportError:
    raise ImportError(
        "OpenAI library not installed. Run: pip install openai"
    )

from .base import (
    LLMProvider,
    LLMResponse,
    SentimentAnalysisResult,
    SentimentType,
    LLMAPIError,
    LLMValidationError,
)

logger = get_logger(__name__)

# Free models on OpenRouter, in fallback priority order
OPENROUTER_FREE_MODELS = [
    "inclusionai/ring-2.6-1t:free",
    "openai/gpt-oss-120b:free",
    "nvidia/nemotron-3-super-120b-a12b:free",
    "google/gemma-4-31b-it:free",
]

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterAdapter(LLMProvider):
    """
    OpenRouter adapter with automatic free-model fallback.

    Uses the OpenAI-compatible API provided by OpenRouter. If the primary
    model fails (rate-limit, downtime, etc.), automatically tries the next
    model in the fallback chain.
    """

    _BACKOFF_BASE = 2.0  # seconds

    def __init__(
        self,
        api_key: str,
        models: Optional[List[str]] = None,
        default_max_tokens: int = 2000,
        default_temperature: float = 0.7,
    ):
        """
        Args:
            api_key: OpenRouter API key.
            models: Ordered list of model IDs to try.
                    Defaults to OPENROUTER_FREE_MODELS.
                    Can also pass a comma-separated string (from env).
            default_max_tokens: Default max output tokens.
            default_temperature: Sampling temperature (0.0-2.0).
        """
        if isinstance(models, str):
            models = [m.strip() for m in models.split(",") if m.strip()]
        self._models = models or list(OPENROUTER_FREE_MODELS)
        self._default_max_tokens = default_max_tokens
        self._default_temperature = default_temperature
        self._active_model = self._models[0]

        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=OPENROUTER_BASE_URL,
            default_headers={
                "HTTP-Referer": "https://strataflow.app",
                "X-Title": "StrataFlow Trading Platform",
            },
        )

        logger.info(
            "OpenRouter adapter initialized: models=%s", self._models,
        )

    # ------------------------------------------------------------------
    # Abstract property implementations
    # ------------------------------------------------------------------

    @property
    def model_name(self) -> str:
        return self._active_model

    @property
    def provider_name(self) -> str:
        return "openrouter"

    # ------------------------------------------------------------------
    # Core generation with fallback
    # ------------------------------------------------------------------

    async def generate(
        self,
        prompt: str,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        system_prompt: Optional[str] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate text, trying each model in the fallback chain."""
        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        last_error: Optional[Exception] = None

        for model_id in self._models:
            try:
                response = await self.client.chat.completions.create(
                    model=model_id,
                    messages=messages,
                    max_tokens=max_tokens or self._default_max_tokens,
                    temperature=temperature or self._default_temperature,
                )

                choice = response.choices[0]
                usage = response.usage

                self._active_model = model_id
                return LLMResponse(
                    content=choice.message.content or "",
                    model=response.model or model_id,
                    tokens_used=usage.total_tokens if usage else 0,
                    finish_reason=choice.finish_reason or "stop",
                    metadata={
                        "prompt_tokens": usage.prompt_tokens if usage else 0,
                        "completion_tokens": usage.completion_tokens if usage else 0,
                        "openrouter_model": model_id,
                    },
                )

            except Exception as exc:
                last_error = exc
                logger.warning(
                    "OpenRouter model %s failed: %s — trying next",
                    model_id, str(exc)[:200],
                )
                await asyncio.sleep(1.0)  # brief pause before next model

        raise LLMAPIError(
            f"All OpenRouter models failed. Last error: {last_error}"
        )

    # ------------------------------------------------------------------
    # Sentiment analysis
    # ------------------------------------------------------------------

    async def analyze_sentiment(
        self,
        text: str,
        context: Optional[str] = None,
    ) -> SentimentAnalysisResult:
        """Analyse financial text sentiment."""
        context_str = f"\n\n맥락: {context}" if context else ""

        system_prompt = (
            "당신은 금융 감성 분석 전문가입니다.\n"
            "금융 뉴스, 보고서, 시장 논평의 감성을 분석합니다.\n"
            "반드시 다음 JSON 형식으로만 응답하세요:\n"
            "{\n"
            '  "sentiment": "bullish" | "bearish" | "neutral",\n'
            '  "confidence": 0.0-1.0,\n'
            '  "positive_score": 0.0-1.0,\n'
            '  "negative_score": 0.0-1.0,\n'
            '  "neutral_score": 0.0-1.0,\n'
            '  "key_phrases": ["핵심문구1", "핵심문구2", ...]\n'
            "}"
        )

        prompt = (
            f"다음 금융 텍스트의 감성을 분석해주세요:{context_str}\n\n"
            f"텍스트:\n{text}\n\nJSON 분석 결과를 반환하세요:"
        )

        try:
            response = await self.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=500,
                temperature=0.3,
            )

            content = response.content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[1] if "\n" in content else content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()

            result = json.loads(content)

            return SentimentAnalysisResult(
                sentiment=SentimentType(result["sentiment"]),
                confidence=float(result["confidence"]),
                positive_score=float(result["positive_score"]),
                negative_score=float(result["negative_score"]),
                neutral_score=float(result["neutral_score"]),
                key_phrases=result.get("key_phrases", []),
            )

        except json.JSONDecodeError as e:
            raise LLMValidationError(f"Invalid JSON from OpenRouter: {e}")
        except KeyError as e:
            raise LLMValidationError(f"Missing field in sentiment JSON: {e}")

    # ------------------------------------------------------------------
    # Summarization
    # ------------------------------------------------------------------

    async def summarize(
        self,
        text: str,
        max_length: Optional[int] = None,
        style: str = "concise",
    ) -> str:
        """Summarize text."""
        style_instruction = {
            "concise": "핵심만 간결하게 3-5문장으로 요약하세요.",
            "detailed": "주요 내용을 상세하게 요약하세요.",
            "bullet_points": "핵심 포인트를 불릿 형식으로 정리하세요.",
        }.get(style, "간결하게 요약하세요.")

        length_hint = f" (최대 {max_length}자)" if max_length else ""

        response = await self.generate(
            prompt=f"다음 텍스트를 요약해주세요{length_hint}:\n\n{text}",
            system_prompt=f"금융 텍스트 요약 전문가입니다. {style_instruction}",
            max_tokens=max_length or 500,
            temperature=0.3,
        )
        return response.content.strip()

    # ------------------------------------------------------------------
    # Entity extraction
    # ------------------------------------------------------------------

    async def extract_entities(
        self,
        text: str,
        entity_types: Optional[List[str]] = None,
    ) -> Dict[str, List[str]]:
        """Extract named entities from text."""
        types_str = ", ".join(entity_types) if entity_types else "기업, 인물, 날짜, 금액, 경제지표"

        system_prompt = (
            "금융 텍스트에서 명명된 엔티티를 추출하는 전문가입니다.\n"
            "반드시 JSON 형식으로만 응답하세요.\n"
            f"추출할 엔티티 유형: {types_str}"
        )

        response = await self.generate(
            prompt=f"다음 텍스트에서 엔티티를 추출하세요:\n\n{text}",
            system_prompt=system_prompt,
            max_tokens=500,
            temperature=0.1,
        )

        content = response.content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1] if "\n" in content else content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {"raw": [content]}
