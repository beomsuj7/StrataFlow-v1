"""
Unit Tests for Core Configuration
==================================

Tests for shared/core/config.py

Test Coverage:
- Settings validation
- Secret loading
- Enums
- Property methods
- Field validators
"""
import pytest
import os
from pathlib import Path
from decimal import Decimal

from shared.core.config import (
    Settings,
    settings,
    OrderSide,
    OrderType,
    OrderStatus,
    MarketCode,
    TimeInForce,
    COMMISSION_RATES,
    TAX_RATES,
    API_RATE_LIMITS,
)


class TestEnums:
    """Unit tests for configuration enums"""
    
    def test_order_side_values(self):
        """Test: OrderSide enum has BUY and SELL"""
        assert OrderSide.BUY.value == "BUY"
        assert OrderSide.SELL.value == "SELL"
        assert len(OrderSide) == 2
    
    def test_order_type_values(self):
        """Test: OrderType enum has all order types"""
        assert OrderType.MARKET.value == "MARKET"
        assert OrderType.LIMIT.value == "LIMIT"
        assert OrderType.STOP.value == "STOP"
        assert OrderType.STOP_LIMIT.value == "STOP_LIMIT"
    
    def test_order_status_values(self):
        """Test: OrderStatus enum covers all states"""
        statuses = [e.value for e in OrderStatus]
        
        required_statuses = [
            "PENDING", "SUBMITTED", "PARTIALLY_FILLED",
            "FILLED", "CANCELLED", "REJECTED", "EXPIRED"
        ]
        
        for status in required_statuses:
            assert status in statuses, f"Missing status: {status}"
    
    def test_market_code_values(self):
        """Test: MarketCode enum has major markets"""
        assert MarketCode.KRX.value == "KRX"
        assert MarketCode.KOSPI.value == "KOSPI"
        assert MarketCode.KOSDAQ.value == "KOSDAQ"
        assert MarketCode.NYSE.value == "NYSE"
        assert MarketCode.NASDAQ.value == "NASDAQ"
    
    def test_time_in_force_values(self):
        """Test: TimeInForce enum has standard TIF types"""
        assert TimeInForce.DAY.value == "DAY"
        assert TimeInForce.GTC.value == "GTC"
        assert TimeInForce.IOC.value == "IOC"
        assert TimeInForce.FOK.value == "FOK"


class TestConstants:
    """Unit tests for configuration constants"""
    
    def test_commission_rates_valid(self):
        """Test: Commission rates are valid percentages"""
        for market, rate in COMMISSION_RATES.items():
            assert 0 <= rate < 0.01, \
                f"Commission rate {rate} for {market} should be 0-1% (as fraction)"
    
    def test_tax_rates_valid(self):
        """Test: Tax rates are valid percentages"""
        for market, rate in TAX_RATES.items():
            assert 0 <= rate < 0.01, \
                f"Tax rate {rate} for {market} should be 0-1% (as fraction)"
    
    def test_api_rate_limits_valid(self):
        """Test: API rate limits are positive integers"""
        for api, limit in API_RATE_LIMITS.items():
            assert isinstance(limit, int), f"Rate limit for {api} should be int"
            assert limit > 0, f"Rate limit for {api} should be positive"
            assert limit < 10000, f"Rate limit for {api} suspiciously high: {limit}"


class TestSettings:
    """Unit tests for Settings class"""
    
    def test_settings_singleton_exists(self):
        """Test: Settings singleton instance exists"""
        assert settings is not None
        assert isinstance(settings, Settings)
    
    def test_required_fields_not_empty(self):
        """Test: Required configuration fields are not empty"""
        required_fields = [
            'app_name',
            'app_version',
            'environment',
            'kis_app_key',
            'kis_app_secret',
            'kis_account_no',
            'database_host',
            'database_name',
            'database_user',
            'database_password',
        ]
        
        for field in required_fields:
            value = getattr(settings, field)
            assert value is not None, f"Required field {field} is None"
            assert len(str(value)) > 0, f"Required field {field} is empty"
    
    def test_database_url_property(self):
        """Test: database_url property generated correctly"""
        url = settings.database_url
        
        assert url.startswith("postgresql://"), \
            "Database URL should start with postgresql://"
        assert settings.database_user in url, "Database user missing in URL"
        assert settings.database_host in url, "Database host missing in URL"
        assert settings.database_name in url, "Database name missing in URL"
    
    def test_database_async_url_property(self):
        """Test: database_async_url property uses asyncpg"""
        url = settings.database_async_url
        
        assert url.startswith("postgresql+asyncpg://"), \
            "Async URL should start with postgresql+asyncpg://"
    
    def test_redis_url_property(self):
        """Test: redis_url property generated correctly"""
        url = settings.redis_url
        
        assert url.startswith("redis://"), "Redis URL should start with redis://"
        assert str(settings.redis_port) in url, "Redis port missing in URL"
        assert str(settings.redis_db) in url, "Redis DB missing in URL"
    
    def test_elasticsearch_url_property(self):
        """Test: elasticsearch_url property generated correctly"""
        url = settings.elasticsearch_url
        
        assert "://" in url, "Elasticsearch URL should have scheme"
        assert settings.elasticsearch_host in url, \
            "Elasticsearch host missing in URL"
        assert str(settings.elasticsearch_port) in url, \
            "Elasticsearch port missing in URL"
    
    def test_kis_base_url_property(self):
        """Test: kis_base_url switches based on kis_mode"""
        if settings.kis_mode == "local":
            assert settings.kis_base_url == "", \
                   "Local mode should have empty base URL"
        elif settings.kis_mode == "paper":
            assert "vts" in settings.kis_base_url.lower() or \
                   "29443" in settings.kis_base_url, \
                   "Paper trading URL should contain vts or port 29443"
        elif settings.kis_mode == "real":
            assert "openapi.koreainvestment.com:9443" in settings.kis_base_url, \
                   "Real trading URL should use port 9443"
    
    def test_cors_origins_property(self):
        """Test: cors_origins includes localhost for development"""
        origins = settings.cors_origins
        
        assert isinstance(origins, list), "CORS origins should be a list"
        assert len(origins) > 0, "CORS origins should not be empty"
        
        # Development should include localhost
        if settings.environment == "development":
            localhost_found = any("localhost" in origin for origin in origins)
            assert localhost_found, "Development CORS should include localhost"
    
    def test_strategy_config_valid(self):
        """Test: Strategy configuration values are valid"""
        assert settings.strategy_initial_capital > 0, \
            "Initial capital should be positive"
        assert settings.strategy_max_positions > 0, \
            "Max positions should be positive"
        assert 0 < settings.strategy_commission_rate < 0.1, \
            "Commission rate should be 0-10%"
        assert 0 < settings.strategy_risk_pct < 0.5, \
            "Risk per trade should be 0-50%"
        assert 0 < settings.strategy_max_allocation < 1.0, \
            "Max allocation should be 0-100%"
    
    def test_environment_validator(self):
        """Test: Environment validator accepts valid values"""
        valid_environments = ['development', 'staging', 'production', 'test']
        
        assert settings.environment in valid_environments, \
            f"Environment {settings.environment} not in {valid_environments}"
    
    def test_log_level_validator(self):
        """Test: Log level validator accepts valid values"""
        valid_log_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        
        assert settings.log_level.upper() in valid_log_levels, \
            f"Log level {settings.log_level} not in {valid_log_levels}"
    
    def test_llm_temperature_range(self):
        """Test: LLM temperature is within valid range"""
        assert 0.0 <= settings.llm_temperature <= 2.0, \
            f"LLM temperature {settings.llm_temperature} should be 0.0-2.0"
    
    def test_crawler_schedule_list_property(self):
        """Test: crawler_schedule_list splits correctly"""
        schedule_list = settings.crawler_schedule_list
        
        assert isinstance(schedule_list, list), "Schedule list should be a list"
        assert len(schedule_list) > 0, "Schedule list should not be empty"
        
        # Each item should be a time string
        for time_str in schedule_list:
            assert ":" in time_str, f"Invalid time format: {time_str}"
    
    def test_database_pool_config_valid(self):
        """Test: Database pool configuration is valid"""
        assert settings.database_pool_size > 0, "Pool size should be positive"
        assert settings.database_max_overflow >= 0, \
            "Max overflow should be non-negative"
        assert settings.database_pool_timeout > 0, \
            "Pool timeout should be positive"
    
    def test_redis_connection_config_valid(self):
        """Test: Redis connection configuration is valid"""
        assert settings.redis_max_connections > 0, \
            "Max connections should be positive"
        assert settings.redis_socket_timeout > 0, \
            "Socket timeout should be positive"
    
    def test_circuit_breaker_config_valid(self):
        """Test: Circuit breaker configuration is valid"""
        assert settings.circuit_breaker_failure_threshold > 0, \
            "Failure threshold should be positive"
        assert settings.circuit_breaker_recovery_timeout > 0, \
            "Recovery timeout should be positive"
    
    def test_rate_limit_config_valid(self):
        """Test: Rate limiting configuration is valid"""
        assert settings.rate_limit_requests_per_minute > 0, \
            "RPM should be positive"
        assert settings.rate_limit_burst > 0, "Burst should be positive"


class TestSecretLoading:
    """Unit tests for secret loading functionality"""
    
    def test_env_file_fallback_config(self):
        """Test: Settings uses .env with .env.example fallback"""
        env_file = Settings.model_config.get("env_file")
        assert env_file is not None, "env_file not configured"
        if isinstance(env_file, (list, tuple)):
            assert ".env" in env_file
            assert ".env.example" in env_file
    
    def test_secret_priority_order(self):
        """Test: Secrets loaded from .env / .env.example only (no Docker Secrets)"""
        # load_secrets_from_files model_validator should NOT exist
        assert not hasattr(Settings, 'load_secrets_from_files'), \
            "Settings should not have load_secrets_from_files validator"


class TestEmailConfigMixin:
    """Unit tests for EmailConfigMixin fields."""

    def test_email_settings_exist_on_singleton(self):
        """Test: settings 싱글턴에 email_enabled 등 이메일 필드가 존재한다."""
        assert hasattr(settings, "email_enabled")
        assert hasattr(settings, "smtp_host")
        assert hasattr(settings, "smtp_port")
        assert hasattr(settings, "email_from_address")
        assert hasattr(settings, "email_from_name")

    def test_email_disabled_by_default(self):
        """Test: email_enabled 기본값은 False."""
        assert settings.email_enabled is False

    def test_smtp_port_default(self):
        """Test: smtp_port 기본값은 587 (STARTTLS)."""
        assert settings.smtp_port == 587

    def test_email_from_defaults(self):
        """Test: from_address/from_name 기본값이 올바르다."""
        assert "noreply" in settings.email_from_address
        assert "KIS" in settings.email_from_name


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
