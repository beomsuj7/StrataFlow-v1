"""
Google Gemini LLM Adapter

Implements the LLMProvider interface for Google's Gemini models
(Gemini 2.0 Flash, Gemini 1.5 Pro, etc.).

Uses the official ``google-genai`` SDK (``google-generativeai`` package).
"""

import asyncio
import json
from typing import Dict, List, Optional, Any
from shared.core.logger import get_logger

try:
    import google.generativeai as genai
    from google.api_core.exceptions import ResourceExhausted
except ImportError:
    raise ImportError(
        "Google GenAI library not installed. Run: pip install google-generativeai"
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


class GeminiAdapter(LLMProvider):
    """
    Google Gemini adapter for the trading platform.

    Supports:
    - Gemini 2.0 Flash (fast & cost-effective -- recommended)
    - Gemini 1.5 Pro (higher capability)
    - Gemini 1.5 Flash (balanced)
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.0-flash",
        default_max_tokens: int = 2000,
        default_temperature: float = 0.7,
    ):
        """
        Initialize Gemini adapter.

        Args:
            api_key: Google AI (Gemini) API key
            model: Model identifier (e.g. "gemini-2.0-flash")
            default_max_tokens: Default max output tokens
            default_temperature: Sampling temperature 0.0-2.0
        """
        genai.configure(api_key=api_key)
        self._model_name = model
        self._model = genai.GenerativeModel(model)
        self._default_max_tokens = default_max_tokens
        self._default_temperature = default_temperature

        logger.info(f"Gemini adapter initialized: model={model}")

    # ------------------------------------------------------------------
    # Internal retry helper for 429 / quota errors
    # ------------------------------------------------------------------

    _MAX_RETRIES = 3
    _BACKOFF_BASE = 2.0  # seconds -- doubles each attempt

    async def _generate_with_retry(
        self,
        contents: list[str],
        generation_config: Any,
    ) -> Any:
        """Call Gemini with exponential back-off on ResourceExhausted (429)."""
        last_exc: Optional[Exception] = None
        for attempt in range(1, self._MAX_RETRIES + 1):
            try:
                return await self._model.generate_content_async(
                    contents,
                    generation_config=generation_config,
                )
            except ResourceExhausted as exc:
                last_exc = exc
                if attempt == self._MAX_RETRIES:
                    break
                wait = self._BACKOFF_BASE ** attempt
                logger.warning(
                    "Gemini 429 rate-limited, retrying",
                    attempt=attempt,
                    wait_seconds=wait,
                )
                await asyncio.sleep(wait)
        raise LLMAPIError(f"Gemini API request failed after {self._MAX_RETRIES} retries: {str(last_exc)[:200]}")

    # ------------------------------------------------------------------
    # Core generation
    # ------------------------------------------------------------------

    async def generate(
        self,
        prompt: str,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        system_prompt: Optional[str] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate text using Gemini API."""
        try:
            generation_config = genai.types.GenerationConfig(
                max_output_tokens=max_tokens or self._default_max_tokens,
                temperature=temperature or self._default_temperature,
            )

            # Build content parts
            contents: list[str] = []
            if system_prompt:
                contents.append(f"[System Instructions]\n{system_prompt}\n\n[User]\n{prompt}")
            else:
                contents.append(prompt)

            response = await self._generate_with_retry(
                contents,
                generation_config=generation_config,
            )

            text = response.text or ""
            # Gemini may not expose exact token counts in all SDK versions
            usage = getattr(response, "usage_metadata", None)
            prompt_tokens = getattr(usage, "prompt_token_count", 0) if usage else 0
            completion_tokens = getattr(usage, "candidates_token_count", 0) if usage else 0
            total_tokens = prompt_tokens + completion_tokens

            return LLMResponse(
                content=text,
                model=self._model_name,
                tokens_used=total_tokens,
                finish_reason=_extract_finish_reason(response),
                metadata={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                },
            )

        except LLMAPIError:
            # Already a known quota/retry error — log at warning level
            logger.warning("Gemini API quota exceeded or retry limit reached")
            raise
        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            raise LLMAPIError(f"Gemini API request failed: {e}")

    # ------------------------------------------------------------------
    # Sentiment analysis
    # ------------------------------------------------------------------

    async def analyze_sentiment(
        self,
        text: str,
        context: Optional[str] = None,
    ) -> SentimentAnalysisResult:
        """Analyse financial text sentiment using Gemini."""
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

            # Strip markdown fences if present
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
            logger.error(f"Failed to parse sentiment JSON: {e}")
            raise LLMValidationError(f"Invalid JSON response from Gemini: {e}")
        except KeyError as e:
            logger.error(f"Missing required field in sentiment response: {e}")
            raise LLMValidationError(f"Incomplete sentiment data: {e}")

    # ------------------------------------------------------------------
    # Summarisation
    # ------------------------------------------------------------------

    async def summarize(
        self,
        text: str,
        max_length: Optional[int] = None,
        style: str = "concise",
    ) -> str:
        """Summarise financial text."""
        style_instructions = {
            "concise": "Provide a brief 2-3 sentence summary.",
            "detailed": "Provide a detailed paragraph summary covering all key points.",
            "bullet_points": "Provide a bullet-point summary of the key points.",
        }

        length_hint = f" Maximum length: {max_length} words." if max_length else ""
        system_prompt = (
            "You are a financial analyst summarising market news and reports. "
            "Respond in Korean when the source text is Korean."
        )
        prompt = (
            f"{style_instructions.get(style, style_instructions['concise'])}"
            f"{length_hint}\n\nText:\n{text}\n\nSummary:"
        )

        response = await self.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=max_length or 500,
            temperature=0.5,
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
        """Extract named entities from financial text."""
        types_str = ", ".join(entity_types) if entity_types else "COMPANY, PERSON, DATE, MONEY, TICKER"

        system_prompt = (
            "You are a financial NER (Named-Entity Recognition) expert.\n"
            "Extract entities and return ONLY a valid JSON object.\n"
            "Keys are entity types, values are arrays of strings."
        )
        prompt = (
            f"Extract these entity types: {types_str}\n\n"
            f"Text:\n{text}\n\nReturn the JSON:"
        )

        try:
            response = await self.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=800,
                temperature=0.2,
            )

            content = response.content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[1] if "\n" in content else content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()

            return json.loads(content)

        except json.JSONDecodeError as e:
            logger.error(f"Entity extraction JSON parse error: {e}")
            raise LLMValidationError(f"Invalid JSON from Gemini: {e}")

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def provider_name(self) -> str:
        return "gemini"

    async def close(self) -> None:
        return None


# ======================================================================
# Helpers
# ======================================================================

def _extract_finish_reason(response: Any) -> str:
    """Best-effort extraction of finish reason from Gemini response."""
    try:
        candidate = response.candidates[0]
        reason = getattr(candidate, "finish_reason", None)
        if reason is not None:
            return str(reason).lower().replace("finishreason.", "")
    except (IndexError, AttributeError):
        pass
    return "stop"
