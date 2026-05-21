"""
Locust configuration for load testing

This module re-exports load test configuration from shared.core.config
for backward compatibility.

All load test settings are now centralized in shared/core/config.py
"""

# Import from centralized config
from shared.core.config import load_test_config

# Re-export for backward compatibility
LOCUST_WEB_HOST = load_test_config.LOCUST_WEB_HOST
LOCUST_WEB_PORT = load_test_config.LOCUST_WEB_PORT
TARGET_HOST = load_test_config.TARGET_HOST
DEFAULT_USERS = load_test_config.DEFAULT_USERS
DEFAULT_SPAWN_RATE = load_test_config.DEFAULT_SPAWN_RATE
DEFAULT_RUN_TIME = load_test_config.DEFAULT_RUN_TIME
PERFORMANCE_THRESHOLDS = load_test_config.PERFORMANCE_THRESHOLDS
