"""
OpenAI LLM Adapter

Implements the LLMProvider interface for OpenAI's GPT models
(GPT-4, GPT-3.5-turbo, etc.).
"""

import json
from typing import Dict, List, Optional, Any
from shared.core.logger import get_logger

try:
    import openai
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
    LLMValidationError
)

logger = get_logger(__name__)


class OpenAIAdapter(LLMProvider):
    """
    OpenAI GPT adapter for the trading platform.
    
    Supports:
    - GPT-4 (recommended for complex financial analysis)
    - GPT-3.5-turbo (faster, cost-effective for simpler tasks)
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4",
        default_max_tokens: int = 2000,
        default_temperature: float = 0.7,
        organization: Optional[str] = None
    ):
        """
        Initialize OpenAI adapter.
        
        Args:
            api_key: OpenAI API key
            model: Model identifier (e.g., "gpt-4", "gpt-3.5-turbo")
            default_max_tokens: Default max tokens for generation
            default_temperature: Default temperature (0.0-2.0)
            organization: OpenAI organization ID (optional)
        """
        self.client = AsyncOpenAI(
            api_key=api_key,
            organization=organization
        )
        self._model = model
        self._default_max_tokens = default_max_tokens
        self._default_temperature = default_temperature
        
        logger.info(f"OpenAI adapter initialized: model={model}")
    
    async def generate(
        self,
        prompt: str,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> LLMResponse:
        """
        Generate text using OpenAI Chat Completions API.
        
        Args:
            prompt: User message/prompt
            max_tokens: Override default max tokens
            temperature: Override default temperature
            system_prompt: Optional system message for context
            **kwargs: Additional OpenAI API parameters
        
        Returns:
            LLMResponse with generated content
        """
        try:
            messages = []
            
            if system_prompt:
                messages.append({
                    "role": "system",
                    "content": system_prompt
                })
            
            messages.append({
                "role": "user",
                "content": prompt
            })
            
            response = await self.client.chat.completions.create(
                model=self._model,
                messages=messages,
                max_tokens=max_tokens or self._default_max_tokens,
                temperature=temperature or self._default_temperature,
                **kwargs
            )
            
            choice = response.choices[0]
            
            return LLMResponse(
                content=choice.message.content,
                model=response.model,
                tokens_used=response.usage.total_tokens,
                finish_reason=choice.finish_reason,
                metadata={
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens
                }
            )
            
        except openai.APIError as e:
            logger.error(f"OpenAI API error: {e}")
            raise LLMAPIError(f"OpenAI API request failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error in OpenAI generate: {e}")
            raise LLMAPIError(f"Unexpected error: {str(e)}")
    
    async def analyze_sentiment(
        self,
        text: str,
        context: Optional[str] = None
    ) -> SentimentAnalysisResult:
        """
        Analyze financial text sentiment using GPT.
        
        Uses a structured prompt to extract sentiment and confidence scores.
        """
        context_str = f"\n\nContext: {context}" if context else ""
        
        system_prompt = """You are a financial sentiment analysis expert.
Analyze the sentiment of financial news, reports, and market commentary.
Return ONLY a valid JSON object with this exact structure:
{
  "sentiment": "bullish" | "bearish" | "neutral",
  "confidence": 0.0-1.0,
  "positive_score": 0.0-1.0,
  "negative_score": 0.0-1.0,
  "neutral_score": 0.0-1.0,
  "key_phrases": ["phrase1", "phrase2", ...]
}"""
        
        prompt = f"""Analyze sentiment for this financial text:{context_str}

Text:
{text}

Return the JSON analysis:"""
        
        try:
            response = await self.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=500,
                temperature=0.3  # Lower temperature for consistency
            )
            
            # Parse JSON response
            result = json.loads(response.content)
            
            return SentimentAnalysisResult(
                sentiment=SentimentType(result["sentiment"]),
                confidence=float(result["confidence"]),
                positive_score=float(result["positive_score"]),
                negative_score=float(result["negative_score"]),
                neutral_score=float(result["neutral_score"]),
                key_phrases=result.get("key_phrases", [])
            )
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse sentiment JSON: {e}")
            raise LLMValidationError(f"Invalid JSON response from LLM: {str(e)}")
        except KeyError as e:
            logger.error(f"Missing required field in sentiment response: {e}")
            raise LLMValidationError(f"Incomplete sentiment data: {str(e)}")
    
    async def summarize(
        self,
        text: str,
        max_length: Optional[int] = None,
        style: str = "concise"
    ) -> str:
        """
        Summarize financial text (news, earnings reports, etc.).
        """
        style_instructions = {
            "concise": "Provide a brief 2-3 sentence summary.",
            "detailed": "Provide a comprehensive summary with key details.",
            "bullet_points": "Summarize using 5-7 bullet points."
        }
        
        instruction = style_instructions.get(style, style_instructions["concise"])
        length_constraint = f" Keep it under {max_length} words." if max_length else ""
        
        system_prompt = f"""You are a financial news summarization expert.
Summarize financial text clearly and accurately.
{instruction}{length_constraint}
Focus on key facts, figures, and market implications."""
        
        prompt = f"""Summarize this financial text:

{text}"""
        
        response = await self.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=max_length or 500,
            temperature=0.5
        )
        
        return response.content.strip()
    
    async def extract_entities(
        self,
        text: str,
        entity_types: Optional[List[str]] = None
    ) -> Dict[str, List[str]]:
        """
        Extract named entities from financial text.
        """
        entity_types_str = ", ".join(entity_types) if entity_types else "all relevant entities"
        
        system_prompt = f"""You are a financial entity extraction expert.
Extract {entity_types_str} from the text.
Return ONLY a valid JSON object mapping entity types to lists of entities.
Example: {{"COMPANY": ["Apple Inc", "Microsoft"], "MONEY": ["$100M"]}}"""
        
        prompt = f"""Extract entities from this text:

{text}

Return the JSON result:"""
        
        try:
            response = await self.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=800,
                temperature=0.2
            )
            
            result = json.loads(response.content)
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse entity extraction JSON: {e}")
            raise LLMValidationError(f"Invalid JSON response: {str(e)}")
    
    @property
    def model_name(self) -> str:
        return self._model
    
    @property
    def provider_name(self) -> str:
        return "openai"
