"""
Load Testing Configuration (Locust)
"""
from typing import Dict


class LoadTestConfig:
    """Load testing configuration for Locust."""

    LOCUST_WEB_HOST: str = "0.0.0.0"
    LOCUST_WEB_PORT: int = 8089

    TARGET_HOST: str = "http://localhost:28001"

    DEFAULT_USERS: int = 100
    DEFAULT_SPAWN_RATE: int = 10
    DEFAULT_RUN_TIME: str = "5m"

    PERFORMANCE_THRESHOLDS: Dict[str, float] = {
        "market_data_p95_ms": 100,
        "trading_api_p95_ms": 200,
        "max_error_rate": 0.001,
        "min_rps": 800,
    }
