"""
Abstract Base Classes for LLM Provider Integration

Defines the interface contract that all LLM adapters must implement,
ensuring consistency across different providers (OpenAI, Claude, etc.).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional, Any
from enum import Enum


class SentimentType(str, Enum):
    """Market sentiment classification"""
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


@dataclass
class LLMResponse:
    """Standardized LLM response container"""
    content: str
    model: str
    tokens_used: int
    finish_reason: str
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class SentimentAnalysisResult:
    """Sentiment analysis output"""
    sentiment: SentimentType
    confidence: float  # 0.0 to 1.0
    positive_score: float
    negative_score: float
    neutral_score: float
    key_phrases: List[str]


class LLMProvider(ABC):
    """
    Abstract base class for LLM providers.
    
    All concrete LLM adapters (OpenAI, Claude) must implement these methods
    to ensure interoperability within the trading platform.
    """
    
    @abstractmethod
    async def generate(
        self, 
        prompt: str, 
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        **kwargs
    ) -> LLMResponse:
        """
        Generate text completion from the LLM.
        
        Args:
            prompt: Input text prompt for the model
            max_tokens: Maximum tokens to generate (provider-specific default if None)
            temperature: Sampling temperature 0.0-2.0 (higher = more creative)
            **kwargs: Provider-specific additional parameters
            
        Returns:
            LLMResponse containing generated text and metadata
            
        Raises:
            LLMError: If the API call fails or returns invalid response
        """
        pass
    
    @abstractmethod
    async def analyze_sentiment(
        self, 
        text: str, 
        context: Optional[str] = None
    ) -> SentimentAnalysisResult:
        """
        Analyze sentiment of financial text (news, reports, social media).
        
        Args:
            text: Text content to analyze
            context: Optional additional context (e.g., stock symbol, sector)
            
        Returns:
            SentimentAnalysisResult with sentiment classification and scores
            
        Raises:
            LLMError: If sentiment analysis fails
        """
        pass
    
    @abstractmethod
    async def summarize(
        self, 
        text: str, 
        max_length: Optional[int] = None,
        style: str = "concise"
    ) -> str:
        """
        Summarize long-form text (articles, reports, earnings calls).
        
        Args:
            text: Long-form text to summarize
            max_length: Maximum length of summary (in words or tokens)
            style: Summary style - "concise", "detailed", "bullet_points"
            
        Returns:
            Summarized text
            
        Raises:
            LLMError: If summarization fails
        """
        pass
    
    @abstractmethod
    async def extract_entities(
        self, 
        text: str, 
        entity_types: Optional[List[str]] = None
    ) -> Dict[str, List[str]]:
        """
        Extract named entities from text (companies, people, dates, financial metrics).
        
        Args:
            text: Text to extract entities from
            entity_types: Specific entity types to extract (None = all types)
                         Examples: ["COMPANY", "PERSON", "DATE", "MONEY", "TICKER"]
            
        Returns:
            Dictionary mapping entity types to lists of extracted entities
            Example: {"COMPANY": ["Apple", "Microsoft"], "MONEY": ["$100M", "$2.5B"]}
            
        Raises:
            LLMError: If entity extraction fails
        """
        pass
    
    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the name/identifier of the current model"""
        pass
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider name (e.g., 'openai', 'claude')"""
        pass


class LLMError(Exception):
    """Base exception for LLM-related errors"""
    pass


class LLMAPIError(LLMError):
    """API communication errors (network, auth, rate limits)"""
    pass


class LLMValidationError(LLMError):
    """Input validation or output parsing errors"""
    pass
