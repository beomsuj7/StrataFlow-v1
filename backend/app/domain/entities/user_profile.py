"""
User Profile & Preferences Domain Entities

사용자 프로필 및 환경설정을 표현하는 순수 도메인 객체.
인증(Authentication) 관련 엔티티(User/UserRepository)와는 분리된다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from shared.core.exceptions import ValidationError


# ============================================================================
# CONSTANTS
# ============================================================================

MAX_EMAIL_LENGTH = 255
MAX_FULL_NAME_LENGTH = 200
MAX_PHONE_LENGTH = 20

# Preferences defaults
DEFAULT_ORDER_QUANTITY = 100
DEFAULT_ORDER_TYPE = "LIMIT"
DEFAULT_SLIPPAGE_TOLERANCE = 0.5
DEFAULT_STOP_LOSS_PERCENT = 2.0
DEFAULT_TAKE_PROFIT_PERCENT = 5.0
DEFAULT_MAX_POSITION_SIZE = 10.0
DEFAULT_CHART_INTERVAL = "1D"
DEFAULT_SESSION_TIMEOUT = 30

VALID_ORDER_TYPES = frozenset({"LIMIT", "MARKET", "STOP", "STOP_LIMIT"})
VALID_CHART_INTERVALS = frozenset({"1m", "5m", "15m", "30m", "1H", "4H", "1D", "1W", "1M"})


# ============================================================================
# USER PROFILE
# ============================================================================

@dataclass
class UserProfile:
    """사용자 프로필 도메인 엔티티.

    인증 정보(password)를 제외한 프로필 필드만 관리한다.

    Attributes:
        user_id: 사용자 PK (int).
        username: 로그인 ID (읽기 전용).
        email: 이메일 주소.
        full_name: 표시 이름.
        phone: 전화번호.
        is_active: 활성 상태.
        is_verified: 인증 여부.
        created_at: 가입일 (ISO 문자열).
    """

    user_id: int
    username: str
    email: str = ""
    full_name: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool = True
    is_verified: bool = False
    created_at: Optional[str] = None

    def validate(self) -> None:
        """프로필 불변식을 검증한다.

        Raises:
            ValidationError: 검증 실패 시.
        """
        if not self.username or not self.username.strip():
            raise ValidationError("username은 비어 있을 수 없습니다.")
        if self.email and len(self.email) > MAX_EMAIL_LENGTH:
            raise ValidationError(
                f"email은 최대 {MAX_EMAIL_LENGTH}자입니다."
            )
        if self.full_name and len(self.full_name) > MAX_FULL_NAME_LENGTH:
            raise ValidationError(
                f"full_name은 최대 {MAX_FULL_NAME_LENGTH}자입니다."
            )
        if self.phone and len(self.phone) > MAX_PHONE_LENGTH:
            raise ValidationError(
                f"phone은 최대 {MAX_PHONE_LENGTH}자입니다."
            )

    def update_email(self, email: str) -> None:
        """이메일을 변경한다.

        Args:
            email: 새 이메일 주소.

        Raises:
            ValidationError: 길이 초과 시.
        """
        if len(email) > MAX_EMAIL_LENGTH:
            raise ValidationError(
                f"email은 최대 {MAX_EMAIL_LENGTH}자입니다."
            )
        self.email = email

    def update_full_name(self, full_name: str) -> None:
        """표시 이름을 변경한다."""
        if len(full_name) > MAX_FULL_NAME_LENGTH:
            raise ValidationError(
                f"full_name은 최대 {MAX_FULL_NAME_LENGTH}자입니다."
            )
        self.full_name = full_name

    def update_phone(self, phone: str) -> None:
        """전화번호를 변경한다."""
        if len(phone) > MAX_PHONE_LENGTH:
            raise ValidationError(
                f"phone은 최대 {MAX_PHONE_LENGTH}자입니다."
            )
        self.phone = phone


# ============================================================================
# USER PREFERENCES (Value Object)
# ============================================================================

@dataclass
class UserPreferences:
    """사용자 환경설정 값 객체.

    DB의 settings JSON 컬럼에 직렬화된다.
    기본값이 있어 부분 업데이트(merge)를 지원한다.
    """

    # Trading
    one_click_trading: bool = False
    one_click_trading_confirmation: bool = True
    default_order_quantity: int = DEFAULT_ORDER_QUANTITY
    default_order_type: str = DEFAULT_ORDER_TYPE
    slippage_tolerance: float = DEFAULT_SLIPPAGE_TOLERANCE

    # Account
    kis_account_number: str = ""

    # Notifications
    enable_notifications: bool = True
    notify_on_order_fill: bool = True
    notify_on_price_alert: bool = True
    notify_on_news: bool = False
    sound_enabled: bool = True

    # Risk Management
    enable_stop_loss: bool = False
    default_stop_loss_percent: float = DEFAULT_STOP_LOSS_PERCENT
    enable_take_profit: bool = False
    default_take_profit_percent: float = DEFAULT_TAKE_PROFIT_PERCENT
    max_position_size: float = DEFAULT_MAX_POSITION_SIZE

    # UI
    compact_mode: bool = False
    show_advanced_metrics: bool = False
    chart_default_interval: str = DEFAULT_CHART_INTERVAL

    # Reports
    subscribe_monthly_report: bool = False

    # Security
    session_timeout: int = DEFAULT_SESSION_TIMEOUT
    two_factor_auth: bool = False

    def validate(self) -> None:
        """환경설정 불변식을 검증한다.

        Raises:
            ValidationError: 검증 실패 시.
        """
        if self.default_order_quantity < 1:
            raise ValidationError("default_order_quantity는 1 이상이어야 합니다.")
        if self.default_order_type not in VALID_ORDER_TYPES:
            raise ValidationError(
                f"default_order_type은 {VALID_ORDER_TYPES} 중 하나여야 합니다."
            )
        if self.slippage_tolerance < 0:
            raise ValidationError("slippage_tolerance는 0 이상이어야 합니다.")
        if self.default_stop_loss_percent < 0 or self.default_stop_loss_percent > 100:
            raise ValidationError("default_stop_loss_percent는 0~100 범위여야 합니다.")
        if self.default_take_profit_percent < 0 or self.default_take_profit_percent > 1000:
            raise ValidationError("default_take_profit_percent는 0~1000 범위여야 합니다.")
        if self.max_position_size < 0:
            raise ValidationError("max_position_size는 0 이상이어야 합니다.")
        if self.session_timeout < 1 or self.session_timeout > 1440:
            raise ValidationError("session_timeout은 1~1440분 범위여야 합니다.")

    def merge(self, updates: dict) -> None:
        """부분 업데이트를 적용한다.

        Args:
            updates: 업데이트할 필드 딕셔너리 (camelCase 키).

        Raises:
            ValidationError: 업데이트 후 검증 실패 시.
        """
        if not updates:
            raise ValidationError("업데이트할 환경설정이 없습니다.")

        camel_to_snake = {
            "kisAccountNumber": "kis_account_number",
            "oneClickTrading": "one_click_trading",
            "oneClickTradingConfirmation": "one_click_trading_confirmation",
            "defaultOrderQuantity": "default_order_quantity",
            "defaultOrderType": "default_order_type",
            "slippageTolerance": "slippage_tolerance",
            "enableNotifications": "enable_notifications",
            "notifyOnOrderFill": "notify_on_order_fill",
            "notifyOnPriceAlert": "notify_on_price_alert",
            "notifyOnNews": "notify_on_news",
            "soundEnabled": "sound_enabled",
            "enableStopLoss": "enable_stop_loss",
            "defaultStopLossPercent": "default_stop_loss_percent",
            "enableTakeProfit": "enable_take_profit",
            "defaultTakeProfitPercent": "default_take_profit_percent",
            "maxPositionSize": "max_position_size",
            "compactMode": "compact_mode",
            "showAdvancedMetrics": "show_advanced_metrics",
            "chartDefaultInterval": "chart_default_interval",
            "subscribeMonthlyReport": "subscribe_monthly_report",
            "sessionTimeout": "session_timeout",
            "twoFactorAuth": "two_factor_auth",
        }

        for camel_key, value in updates.items():
            snake_key = camel_to_snake.get(camel_key, camel_key)
            if hasattr(self, snake_key):
                setattr(self, snake_key, value)

        self.validate()

    def to_dict(self) -> dict:
        """camelCase 딕셔너리로 직렬화한다 (DB 저장용).

        Returns:
            camelCase 키의 딕셔너리.
        """
        return {
            "kisAccountNumber": self.kis_account_number,
            "oneClickTrading": self.one_click_trading,
            "oneClickTradingConfirmation": self.one_click_trading_confirmation,
            "defaultOrderQuantity": self.default_order_quantity,
            "defaultOrderType": self.default_order_type,
            "slippageTolerance": self.slippage_tolerance,
            "enableNotifications": self.enable_notifications,
            "notifyOnOrderFill": self.notify_on_order_fill,
            "notifyOnPriceAlert": self.notify_on_price_alert,
            "notifyOnNews": self.notify_on_news,
            "soundEnabled": self.sound_enabled,
            "enableStopLoss": self.enable_stop_loss,
            "defaultStopLossPercent": self.default_stop_loss_percent,
            "enableTakeProfit": self.enable_take_profit,
            "defaultTakeProfitPercent": self.default_take_profit_percent,
            "maxPositionSize": self.max_position_size,
            "compactMode": self.compact_mode,
            "showAdvancedMetrics": self.show_advanced_metrics,
            "chartDefaultInterval": self.chart_default_interval,
            "subscribeMonthlyReport": self.subscribe_monthly_report,
            "sessionTimeout": self.session_timeout,
            "twoFactorAuth": self.two_factor_auth,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "UserPreferences":
        """camelCase 딕셔너리에서 생성한다.

        Args:
            data: camelCase 키의 딕셔너리 (DB에서 읽은 JSON).

        Returns:
            UserPreferences 인스턴스.
        """
        camel_to_snake = {
            "kisAccountNumber": "kis_account_number",
            "oneClickTrading": "one_click_trading",
            "oneClickTradingConfirmation": "one_click_trading_confirmation",
            "defaultOrderQuantity": "default_order_quantity",
            "defaultOrderType": "default_order_type",
            "slippageTolerance": "slippage_tolerance",
            "enableNotifications": "enable_notifications",
            "notifyOnOrderFill": "notify_on_order_fill",
            "notifyOnPriceAlert": "notify_on_price_alert",
            "notifyOnNews": "notify_on_news",
            "soundEnabled": "sound_enabled",
            "enableStopLoss": "enable_stop_loss",
            "defaultStopLossPercent": "default_stop_loss_percent",
            "enableTakeProfit": "enable_take_profit",
            "defaultTakeProfitPercent": "default_take_profit_percent",
            "maxPositionSize": "max_position_size",
            "compactMode": "compact_mode",
            "showAdvancedMetrics": "show_advanced_metrics",
            "chartDefaultInterval": "chart_default_interval",
            "subscribeMonthlyReport": "subscribe_monthly_report",
            "sessionTimeout": "session_timeout",
            "twoFactorAuth": "two_factor_auth",
        }
        kwargs = {}
        for camel_key, snake_key in camel_to_snake.items():
            if camel_key in data:
                kwargs[snake_key] = data[camel_key]
        return cls(**kwargs)
