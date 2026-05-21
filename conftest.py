"""
Root Pytest Configuration

Shared environment setup for all test directories (backend, shared, tradingbot).
This conftest is loaded before any test module collection.
"""
import os

# =====================================
# Early Environment Setup
# Must run before any module triggers Settings() instantiation
# =====================================
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("KIS_APP_KEY", "test_app_key")
os.environ.setdefault("KIS_APP_SECRET", "test_app_secret")
os.environ.setdefault("KIS_ACCOUNT_NO", "00000000-00")
os.environ.setdefault("DATABASE_PASSWORD", "test_password")
os.environ.setdefault("REDIS_PASSWORD", "test_redis_password")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-at-least-32-chars-long!!")
os.environ.setdefault("INTERNAL_SERVICE_TOKEN", "test-internal-service-token-value")
os.environ.setdefault("ADMIN_API_KEYS", "admin_secret_key_change_in_production,test_admin_key")
os.environ.setdefault("LLM_ENABLED", "false")
os.environ.setdefault("REDIS_ENABLED", "false")
