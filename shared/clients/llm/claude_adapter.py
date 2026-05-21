"""
Anthropic Claude LLM Adapter

Implements the LLMProvider interface for Anthropic's Claude models
(Claude 3 Opus, Sonnet, Haiku).
"""

import json
from typing import Dict, List, Optional, Any
from shared.core.logger import get_logger

try:
    import anthropic
    from anthropic import AsyncAnthropic
except ImportError:
    raise ImportError(
        "Anthropic library not installed. Run: pip install anthropic"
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


class ClaudeAdapter(LLMProvider):
    """
    Anthropic Claude adapter for the trading platform.
    
    Supports:
    - Claude 3 Opus (most capable, best for complex analysis)
    - Claude 3 Sonnet (balanced performance/cost)
    - Claude 3 Haiku (fastest, most cost-effective)
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "claude-3-sonnet-20240229",
        default_max_tokens: int = 2000,
        default_temperature: float = 0.7
    ):
        """
        Initialize Claude adapter.
        
        Args:
            api_key: Anthropic API key
            model: Model identifier (e.g., "claude-3-opus-20240229")
            default_max_tokens: Default max tokens for generation
            default_temperature: Default temperature (0.0-1.0)
        """
        self.client = AsyncAnthropic(api_key=api_key)
        self._model = model
        self._default_max_tokens = default_max_tokens
        self._default_temperature = default_temperature
        
        logger.info(f"Claude adapter initialized: model={model}")
    
    async def generate(
        self,
        prompt: str,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> LLMResponse:
        """
        Generate text using Claude Messages API.
        
        Args:
            prompt: User message/prompt
            max_tokens: Override default max tokens
            temperature: Override default temperature
            system_prompt: Optional system message for context
            **kwargs: Additional Claude API parameters
        
        Returns:
            LLMResponse with generated content
        """
        try:
            message_kwargs = {
                "model": self._model,
                "max_tokens": max_tokens or self._default_max_tokens,
                "temperature": temperature or self._default_temperature,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            }
            
            if system_prompt:
                message_kwargs["system"] = system_prompt
            
            # Merge additional kwargs
            message_kwargs.update(kwargs)
            
            response = await self.client.messages.create(**message_kwargs)
            
            content = response.content[0].text
            
            return LLMResponse(
                content=content,
                model=response.model,
                tokens_used=response.usage.input_tokens + response.usage.output_tokens,
                finish_reason=response.stop_reason,
                metadata={
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens
                }
            )
            
        except anthropic.APIError as e:
            logger.error(f"Claude API error: {e}")
            raise LLMAPIError(f"Claude API request failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error in Claude generate: {e}")
            raise LLMAPIError(f"Unexpected error: {str(e)}")
    
    async def analyze_sentiment(
        self,
        text: str,
        context: Optional[str] = None
    ) -> SentimentAnalysisResult:
        """
        Analyze financial text sentiment using Claude.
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
                temperature=0.3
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
        Summarize financial text using Claude.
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
        Extract named entities from financial text using Claude.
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
        return "claude"
