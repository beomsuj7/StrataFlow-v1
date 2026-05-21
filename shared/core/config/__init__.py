"""
Core Configuration Management -- Package Entry Point
=====================================================

Composes all configuration sections into a single ``Settings`` class.
Backward-compatible: ``from shared.core.config import settings`` still works.

All secrets and environment configuration use the root ``.env`` / ``.env.example``
files as SINGLE SOURCE OF TRUTH.

환경별 동작:
    - **Production**: ``.env`` 파일 사용
    - **Development**: ``.env`` 없으면 ``.env.example`` 자동 fallback
"""
from __future__ import annotations

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# -- Sub-module mixins --------------------------------------------------------
from shared.core.config.database import DatabaseConfigMixin, ElasticsearchConfigMixin
from shared.core.config.redis import RedisConfigMixin
from shared.core.config.kis import KisConfigMixin
from shared.core.config.ls import LsConfigMixin
from shared.core.config.security import ApiConfigMixin, SecurityConfigMixin
from shared.core.config.trading import TradingConfigMixin
from shared.core.config.crawler import CrawlerConfigMixin
from shared.core.config.llm import LlmConfigMixin
from shared.core.config.email import EmailConfigMixin
from shared.core.config.notification import NotificationConfigMixin
from shared.core.config.secrets import _load_secret  # backward compat (deprecated, always returns None)
from shared.core.config.load_test import LoadTestConfig

# -- Re-exports from constants (backward compatibility) -----------------------
from shared.core.constants import (
    OrderSide, OrderType, OrderStatus, PositionSide,
    AssetClass, MarketCode, TimeInForce,
    MARKET_HOURS, COMMISSION_RATES, TAX_RATES,
    SLIPPAGE_ESTIMATES, API_RATE_LIMITS,
)


# =============================================================================
# Composed Settings Class
# =============================================================================

class Settings(
    DatabaseConfigMixin,
    ElasticsearchConfigMixin,
    RedisConfigMixin,
    KisConfigMixin,
    LsConfigMixin,
    ApiConfigMixin,
    SecurityConfigMixin,
    TradingConfigMixin,
    CrawlerConfigMixin,
    LlmConfigMixin,
    EmailConfigMixin,
    NotificationConfigMixin,
    BaseSettings,
):
    """Main application settings -- composed from domain-specific mixins."""

    model_config = SettingsConfigDict(
        env_file=[".env.example", ".env"],
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # -- Application ------------------------------------------------------
    app_name: str = "KIS Trading Platform"
    app_version: str = "3.1.0"
    environment: str = Field(default="development", alias="ENV")
    debug: bool = Field(default=False, alias="DEBUG")

    # -- Logging ----------------------------------------------------------
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_format: str = Field(default="json", alias="LOG_FORMAT")
    log_file: Optional[str] = Field(default=None, alias="LOG_FILE")

    # -- Circuit Breaker --------------------------------------------------
    circuit_breaker_failure_threshold: int = Field(default=5, alias="CB_FAILURE_THRESHOLD")
    circuit_breaker_recovery_timeout: int = Field(default=60, alias="CB_RECOVERY_TIMEOUT")
    circuit_breaker_expected_exception: str = Field(default="Exception", alias="CB_EXPECTED_EXCEPTION")

    # -- Field Validators -------------------------------------------------

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        allowed = ["development", "staging", "production", "test"]
        if v.lower() not in allowed:
            raise ValueError(f"Environment must be one of {allowed}")
        return v.lower()

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in allowed:
            raise ValueError(f"Log level must be one of {allowed}")
        return v.upper()

    # -- Model Validators (cross-section) ---------------------------------

    @model_validator(mode="after")
    def validate_critical_env_vars(self):
        """Validate critical environment variables at startup."""
        errors: list[str] = []

        # Database
        if not self.database_url or self.database_url == "":
            errors.append("DATABASE_URL is required")
        if self.environment == "production":
            if not self.database_password or self.database_password in ("changeme", "trading_password"):
                errors.append("DATABASE_PASSWORD must be set in production")

        # KIS API (skip validation in local mode — no API calls)
        if self.kis_mode != "local":
            if not self.kis_app_key:
                errors.append("KIS_APP_KEY is required")
            if not self.kis_app_secret:
                errors.append("KIS_APP_SECRET is required")
            if not self.kis_account_no:
                errors.append("KIS_ACCOUNT_NO is required")
            if not self.kis_base_url.startswith("http"):
                errors.append(f"KIS_BASE_URL must be a valid HTTP URL (got: {self.kis_base_url})")

        # JWT
        if not self.jwt_secret_key or len(self.jwt_secret_key) < 32:
            errors.append("JWT_SECRET_KEY must be at least 32 characters")
        if self.environment == "production" and "changeme" in self.jwt_secret_key.lower():
            errors.append("JWT_SECRET_KEY must be changed from default in production")

        # Redis
        if self.redis_enabled and (not self.redis_url or self.redis_url == ""):
            errors.append("REDIS_URL is required when Redis is enabled")

        # CORS
        if self.environment == "production" and "*" in self.cors_origins:
            errors.append("CORS_ORIGINS must not include '*' in production")

        # LLM
        if self.llm_enabled:
            if self.llm_provider == "openai" and not self.openai_api_key:
                errors.append("OPENAI_API_KEY is required when llm_provider=openai")
            if self.llm_provider == "anthropic" and not self.claude_api_key:
                errors.append("CLAUDE_API_KEY is required when llm_provider=anthropic")
            if self.llm_provider == "gemini" and not self.gemini_api_key:
                errors.append("GEMINI_API_KEY is required when llm_provider=gemini")
            if self.llm_provider == "openrouter" and not self.openrouter_api_key:
                errors.append("OPENROUTER_API_KEY is required when llm_provider=openrouter")

        if errors:
            msg = "\n\n" + "=" * 80 + "\n"
            msg += "[ERROR] CONFIGURATION VALIDATION FAILED\n"
            msg += "=" * 80 + "\n\n"
            for i, err in enumerate(errors, 1):
                msg += f"  {i}. {err}\n"
            msg += "\n" + "-" * 80 + "\n"
            msg += "[TIP] Copy .env.example -> .env and fill in required values.\n"
            msg += "=" * 80 + "\n"
            raise ValueError(msg)

        return self


# -- Singleton instances ------------------------------------------------------
settings = Settings()
load_test_config = LoadTestConfig()


# -- Public API ---------------------------------------------------------------
__all__ = [
    "Settings",
    "settings",
    # Re-exported from constants
    "OrderSide",
    "OrderType",
    "OrderStatus",
    "PositionSide",
    "AssetClass",
    "MarketCode",
    "TimeInForce",
    "MARKET_HOURS",
    "COMMISSION_RATES",
    "TAX_RATES",
    "SLIPPAGE_ESTIMATES",
    "API_RATE_LIMITS",
    # Load testing
    "LoadTestConfig",
    "load_test_config",
]
