"""
KIS (Korea Investment & Securities) API Configuration

KIS_MODE controls three operating modes:
  - ``local``  – No KIS API calls; pure local simulation.
  - ``paper``  – KIS 모의투자 (virtual trading server).
  - ``real``   – KIS 실전투자 (production trading server).
"""
from typing import Literal

from pydantic import Field, field_validator


_KIS_MODES = ("local", "paper", "real")


class KisConfigMixin:
    """KIS Open-API connection fields."""

    kis_app_key: str = Field(default="your_app_key_here", min_length=1, alias="KIS_APP_KEY")
    kis_app_secret: str = Field(default="your_app_secret_here", min_length=1, alias="KIS_APP_SECRET")
    kis_paper_app_key: str = Field(default="", alias="KIS_PAPER_APP_KEY")
    kis_paper_app_secret: str = Field(default="", alias="KIS_PAPER_APP_SECRET")
    kis_account_no: str = Field(default="your_account_number_here", min_length=1, alias="KIS_ACCOUNT_NO")
    kis_account_product_code: str = Field(default="01", alias="KIS_ACCOUNT_PRODUCT_CODE")
    kis_mode: str = Field(default="local", alias="KIS_MODE")

    # ------------------------------------------------------------------
    # Backward-compat: accept legacy KIS_IS_REAL and convert to kis_mode
    # ------------------------------------------------------------------
    kis_is_real_legacy: str = Field(default="", alias="KIS_IS_REAL")

    @field_validator("kis_mode", mode="before")
    @classmethod
    def _validate_kis_mode(cls, v: str) -> str:
        val = str(v).strip().lower()
        if val in _KIS_MODES:
            return val
        # Accept legacy bool-like values for backward compatibility
        if val in ("true", "1", "yes"):
            return "real"
        if val in ("false", "0", "no"):
            return "paper"
        raise ValueError(f"KIS_MODE must be one of {_KIS_MODES}, got '{v}'")

    def model_post_init(self, __context) -> None:  # type: ignore[override]
        """Migrate legacy KIS_IS_REAL to kis_mode if KIS_MODE was not explicitly set."""
        import os
        super().model_post_init(__context)  # type: ignore[misc]
        # Only apply the legacy override when KIS_MODE env var is absent.
        # If KIS_MODE is explicitly set (even to "local"), it takes precedence.
        if not os.environ.get("KIS_MODE", "").strip():
            legacy = getattr(self, "kis_is_real_legacy", "")
            if legacy and legacy not in ("",):
                val = str(legacy).strip().lower()
                if val in ("true", "1", "yes"):
                    object.__setattr__(self, "kis_mode", "real")
                elif val in ("false", "0", "no"):
                    object.__setattr__(self, "kis_mode", "paper")

    # ------------------------------------------------------------------
    # Convenience boolean helpers
    # ------------------------------------------------------------------
    @property
    def kis_is_real(self) -> bool:
        """Backward-compatible: True only when kis_mode == 'real'."""
        return self.kis_mode == "real"

    @property
    def kis_is_paper(self) -> bool:
        return self.kis_mode == "paper"

    @property
    def kis_is_local(self) -> bool:
        return self.kis_mode == "local"

    # ------------------------------------------------------------------
    # Derived server / env values used by the KIS API layer
    # ------------------------------------------------------------------
    @property
    def kis_svr(self) -> str:
        """Return 'prod' | 'vps' | '' based on kis_mode."""
        if self.kis_mode == "real":
            return "prod"
        if self.kis_mode == "paper":
            return "vps"
        return ""

    @property
    def kis_env_dv(self) -> str:
        """Return 'real' | 'demo' | '' based on kis_mode."""
        if self.kis_mode == "real":
            return "real"
        if self.kis_mode == "paper":
            return "demo"
        return ""

    @property
    def kis_cano(self) -> str:
        """Return the 8-digit CANO (account number without product-code suffix).

        KIS API expects CANO as 8 digits.  Users commonly store the full
        ``12345678-01`` format in KIS_ACCOUNT_NO.  This property strips the
        ``-XX`` suffix so callers always get the correct 8-digit value.
        """
        raw = self.kis_account_no
        if "-" in raw:
            return raw.split("-")[0]
        return raw

    @property
    def kis_base_url(self) -> str:
        """KIS API base URL based on kis_mode."""
        if self.kis_mode == "real":
            return "https://openapi.koreainvestment.com:9443"
        if self.kis_mode == "paper":
            return "https://openapivts.koreainvestment.com:29443"
        return ""  # local mode — no API

    @property
    def kis_ws_url(self) -> str:
        """KIS WebSocket URL based on kis_mode."""
        if self.kis_mode == "real":
            return "ws://ops.koreainvestment.com:21000"
        if self.kis_mode == "paper":
            return "ws://ops.koreainvestment.com:31000"
        return ""  # local mode — no WS

    @property
    def kis_active_app_key(self) -> str:
        """Return the correct app key based on trading mode."""
        if self.kis_mode == "real":
            return self.kis_app_key
        if self.kis_mode == "paper":
            return self.kis_paper_app_key or self.kis_app_key
        return ""  # local mode

    @property
    def kis_active_app_secret(self) -> str:
        """Return the correct app secret based on trading mode."""
        if self.kis_mode == "real":
            return self.kis_app_secret
        if self.kis_mode == "paper":
            return self.kis_paper_app_secret or self.kis_app_secret
        return ""  # local mode
