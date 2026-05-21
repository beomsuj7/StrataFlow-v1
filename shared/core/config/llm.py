"""
LLM / AI Configuration
"""
from typing import Optional

from pydantic import Field, field_validator


class LlmConfigMixin:
    """LLM provider, model, and API-key fields."""

    llm_enabled: bool = Field(default=True, alias="LLM_ENABLED")
    llm_provider: str = Field(default="openrouter", alias="LLM_PROVIDER")
    llm_model: str = Field(default="", alias="LLM_MODEL")
    llm_max_tokens: int = Field(default=2000, alias="LLM_MAX_TOKENS")
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0, alias="LLM_TEMPERATURE")

    # OpenAI
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_organization: Optional[str] = Field(default=None, alias="OPENAI_ORGANIZATION")

    # Anthropic Claude
    claude_api_key: Optional[str] = Field(default=None, alias="CLAUDE_API_KEY")

    # Google Gemini
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")

    # OpenRouter (free models: Ring-2.6-1T, gpt-oss-120b, Nemotron 3 Super, Gemma 4 31B)
    openrouter_api_key: Optional[str] = Field(default=None, alias="OPENROUTER_AI_KEY")
    openrouter_models: str = Field(
        default="inclusionai/ring-2.6-1t:free,openai/gpt-oss-120b:free,nvidia/nemotron-3-super-120b-a12b:free,google/gemma-4-31b-it:free",
        alias="OPENROUTER_MODELS",
    )

    # News Collection
    news_collection_interval_minutes: int = Field(default=15, alias="NEWS_COLLECTION_INTERVAL")
    news_retention_days: int = Field(default=90, alias="NEWS_RETENTION_DAYS")

    @field_validator("llm_provider")
    @classmethod
    def validate_llm_provider(cls, v: str) -> str:
        """Validate LLM provider."""
        allowed = ["openai", "claude", "gemini", "openrouter", "mock"]
        if v.lower() not in allowed:
            raise ValueError(f"LLM provider must be one of {allowed}")
        return v.lower()
