"""
Email / SMTP Configuration
"""
from typing import Optional

from pydantic import Field, field_validator


class EmailConfigMixin:
    """SMTP server and sender configuration fields."""

    email_enabled: bool = Field(default=False, alias="EMAIL_ENABLED")
    smtp_host: str = Field(default="smtp.gmail.com", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_username: Optional[str] = Field(default=None, alias="SMTP_USERNAME")
    smtp_password: Optional[str] = Field(default=None, alias="SMTP_PASSWORD")
    smtp_use_tls: bool = Field(default=True, alias="SMTP_USE_TLS")
    email_from_address: str = Field(
        default="noreply@trading-platform.com",
        alias="EMAIL_FROM_ADDRESS",
    )
    email_from_name: str = Field(
        default="KIS Trading Platform",
        alias="EMAIL_FROM_NAME",
    )
    email_max_retries: int = Field(default=3, alias="EMAIL_MAX_RETRIES")
    email_timeout_seconds: int = Field(default=30, alias="EMAIL_TIMEOUT_SECONDS")

    @field_validator("smtp_port")
    @classmethod
    def validate_smtp_port(cls, v: int) -> int:
        """Validate SMTP port range."""
        if v < 1 or v > 65535:
            raise ValueError(f"SMTP port must be between 1 and 65535 (got: {v})")
        return v
