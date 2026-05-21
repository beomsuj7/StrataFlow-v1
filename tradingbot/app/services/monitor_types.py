"""모니터링 타입 정의 -- 알림, 종목감시, 모니터 설정.

WatchlistMonitor에서 사용하는 모든 데이터 클래스와 Enum을 정의합니다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from decimal import Decimal
from enum import Enum
from typing import Any


class AlertType(str, Enum):
    """알림 유형."""

    BREAKOUT = "돌파"
    SUPPORT_TOUCH = "지지선터치"
    VOLUME_SURGE = "거래량급증"
    PRICE_CHANGE = "가격변동"
    VI_TRIGGERED = "VI발동"
    GOLDEN_CROSS = "골든크로스"
    NEW_HIGH = "신고가"
    TARGET_REACHED = "목표가도달"


@dataclass
class Alert:
    """알림 데이터."""

    alert_type: AlertType
    symbol: str
    name: str = ""
    message: str = ""
    price: Decimal = Decimal("0")
    change_pct: float = 0.0
    volume: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    priority: str = "medium"  # high / medium / low
    data: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return (
            f"[{self.alert_type.value}] [{self.symbol}] {self.name} "
            f"-- {self.message} (가격:{self.price:,.0f} {self.change_pct:+.2f}%)"
        )


@dataclass
class SymbolMonitorConfig:
    """종목별 감시 설정."""

    symbol: str
    name: str = ""

    # 가격 알림 기준
    resistance_price: Decimal = Decimal("0")
    support_price: Decimal = Decimal("0")
    target_price: Decimal = Decimal("0")
    stop_loss_price: Decimal = Decimal("0")

    # 이동평균선 (사전 계산)
    ma5: Decimal = Decimal("0")
    ma20: Decimal = Decimal("0")
    ma60: Decimal = Decimal("0")
    ma120: Decimal = Decimal("0")
    high_52w: Decimal = Decimal("0")

    # 전일 데이터
    prev_close: Decimal = Decimal("0")
    prev_volume: int = 0
    prev_high: Decimal = Decimal("0")

    # 당일 누적
    today_volume: int = 0
    today_high: Decimal = Decimal("0")
    today_low: Decimal = Decimal("Infinity")
    today_open: Decimal = Decimal("0")
    last_price: Decimal = Decimal("0")

    # 알림 상태 (중복 방지)
    breakout_alerted: bool = False
    support_alerted: bool = False
    volume_surge_alerted: bool = False
    new_high_alerted: bool = False


@dataclass
class MonitorConfig:
    """전체 모니터링 설정."""

    # 거래량 알림
    volume_surge_ratio: float = 0.5
    volume_check_before: time = field(default_factory=lambda: time(10, 0))

    # 가격 변동 알림
    price_change_threshold_pct: float = 3.0

    # 지지선 근접
    support_touch_range_pct: float = 0.5

    # 돌파 알림
    breakout_confirm_ticks: int = 3

    # 알림 쿨다운 (같은 종목 같은 알림 반복 방지)
    alert_cooldown_seconds: int = 300
