"""
LS Securities (LS증권) API Configuration
"""
from pydantic import Field


class LsConfigMixin:
    """LS Securities Open-API connection fields."""

    ls_app_key: str = Field(default="", alias="LS_APP_KEY")
    ls_app_secret: str = Field(default="", alias="LS_APP_SECRET")
    ls_base_url: str = Field(
        default="https://openapi.ls-sec.co.kr:8080",
        alias="LS_BASE_URL",
    )
    ls_ws_url: str = Field(
        default="wss://openapi.ls-sec.co.kr:9443/websocket",
        alias="LS_WS_URL",
    )

    @property
    def ls_configured(self) -> bool:
        """Return True if LS API credentials are fully configured."""
        return bool(self.ls_app_key) and bool(self.ls_app_secret)
