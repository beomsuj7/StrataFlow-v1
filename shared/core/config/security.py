"""
API / FastAPI & Security Configuration
"""
from typing import List

from pydantic import Field


class ApiConfigMixin:
    """FastAPI server, CORS, JWT and rate-limiting fields."""

    # FastAPI server
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=28001, alias="API_PORT")
    api_workers: int = Field(default=4, alias="API_WORKERS")
    api_reload: bool = Field(default=False, alias="API_RELOAD")
    api_cors_origins: List[str] = Field(
        default=[
            "http://localhost:3000",
            "http://localhost:30001",
            "http://localhost:28001",
            "http://localhost:8000",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:30001",
            "http://127.0.0.1:28001",
            "http://127.0.0.1:8000",
        ],
        alias="API_CORS_ORIGINS",
    )

    @property
    def cors_origins(self) -> List[str]:
        """CORS origins with environment-based defaults."""
        if self.environment == "production":  # type: ignore[attr-defined]
            return self.api_cors_origins
        return list(set(self.api_cors_origins + [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]))


class SecurityConfigMixin:
    """JWT & internal-service authentication fields."""

    jwt_secret_key: str = Field(
        default="your_jwt_secret_key_here_change_in_production",
        alias="JWT_SECRET_KEY",
        description="JWT signing secret (min 32 chars). MUST be set via environment variable.",
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(default=60, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")

    internal_service_token: str = Field(
        default="",
        alias="INTERNAL_SERVICE_TOKEN",
        description="Internal service-to-service auth token. MUST be set via environment variable.",
    )

    # Rate Limiting
    rate_limit_requests_per_minute: int = Field(default=60, alias="RATE_LIMIT_RPM")
    rate_limit_burst: int = Field(default=10, alias="RATE_LIMIT_BURST")

    # Frontend URL (for password-reset emails etc.)
    frontend_url: str = Field(
        default="http://localhost:30001",
        alias="FRONTEND_URL",
        description="Public frontend URL used in email links.",
    )
