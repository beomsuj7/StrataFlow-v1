"""
LLM (Large Language Model) Integration Adapters

This module provides abstract interfaces and concrete implementations
for integrating various LLM providers into the trading platform.

Supported Providers:
- OpenAI (GPT-4, GPT-3.5-turbo)
- Anthropic Claude
- Google Gemini (2.0 Flash, 1.5 Pro)
- OpenRouter (free models: Ring-2.6-1T, gpt-oss-120b, Nemotron 3 Super, Gemma 4 31B)
"""

from .base import LLMProvider, LLMResponse
from .openai_adapter import OpenAIAdapter
from .claude_adapter import ClaudeAdapter
from .gemini_adapter import GeminiAdapter
from .openrouter_adapter import OpenRouterAdapter
from .prompt_manager import PromptManager, get_prompt_manager
from .validator import HallucinationValidator

__all__ = [
    "LLMProvider",
    "LLMResponse",
    "OpenAIAdapter",
    "ClaudeAdapter",
    "GeminiAdapter",
    "OpenRouterAdapter",
    "PromptManager",
    "get_prompt_manager",
    "HallucinationValidator",
]
