"""
Price Alert Domain Entity

Pure business logic entity representing a user-defined price condition notification.
No external dependencies (database, API, etc.)
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class AlertCondition(str, Enum):
    """가격 알림 조건 유형."""

    ABOVE = "ABOVE"
    BELOW = "BELOW"
    PERCENT_UP = "PERCENT_UP"
    PERCENT_DOWN = "PERCENT_DOWN"


@dataclass
class PriceAlert:
    """사용자 정의 가격 알림 도메인 엔티티.

    특정 종목의 가격이 조건을 충족하면 트리거되는 알림을 나타낸다.
    인프라 의존성이 없는 순수 비즈니스 객체이다.

    Args:
        user_id: 알림 소유 사용자 ID.
        symbol: 종목 코드 (예: 005930).
        condition: 알림 조건 유형.
        target_price: 목표 가격 임계값.
        note: 사용자 메모 (선택).
        id: 알림 고유 ID (DB auto-increment).
        is_active: 활성 상태.
        is_triggered: 트리거 여부.
        triggered_at: 트리거된 시각.
        triggered_price: 트리거 시점의 실제 가격.
        created_at: 생성 시각.
        updated_at: 수정 시각.
    """

    # 핵심 속성 (필수)
    user_id: int
    symbol: str
    condition: AlertCondition
    target_price: Decimal

    # 선택 속성
    note: Optional[str] = None
    id: Optional[int] = None
    reference_price: Optional[Decimal] = None  # PERCENT_UP/DOWN 기준가 (생성 시점 시장가)

    # 상태
    is_active: bool = True
    is_triggered: bool = False
    triggered_at: Optional[datetime] = None
    triggered_price: Optional[Decimal] = None

    # 타임스탬프
    created_at: datetime = field(default_factory=_now_kst)
    updated_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        """초기화 후 비즈니스 규칙 검증."""
        self.validate()

    def validate(self) -> None:
        """비즈니스 규칙 검증.

        Raises:
            ValueError: 검증 실패 시.
        """
        if self.target_price <= Decimal("0"):
            raise ValueError("목표 가격은 0보다 커야 합니다")

        if not self.symbol or not self.symbol.strip():
            raise ValueError("종목 코드는 비어 있을 수 없습니다")

        if len(self.symbol) > 20:
            raise ValueError("종목 코드는 20자를 초과할 수 없습니다")

        if self.note is not None and len(self.note) > 200:
            raise ValueError("메모는 200자를 초과할 수 없습니다")

        if not isinstance(self.condition, AlertCondition):
            raise ValueError(f"유효하지 않은 알림 조건: {self.condition}")

        # PERCENT 조건은 reference_price 필수
        if self.condition in (AlertCondition.PERCENT_UP, AlertCondition.PERCENT_DOWN):
            if self.reference_price is None or self.reference_price <= Decimal("0"):
                raise ValueError(
                    "PERCENT_UP/PERCENT_DOWN 조건은 기준가(reference_price)가 0보다 커야 합니다"
                )

    def deactivate(self) -> None:
        """알림을 비활성화한다 (삭제하지 않고)."""
        self.is_active = False
        self.updated_at = _now_kst()

    def activate(self) -> None:
        """비활성화된 알림을 다시 활성화한다."""
        self.is_active = True
        self.is_triggered = False
        self.triggered_at = None
        self.triggered_price = None
        self.updated_at = _now_kst()

    def trigger(self, current_price: Decimal) -> None:
        """가격 조건 충족 시 알림을 트리거한다.

        Args:
            current_price: 조건 충족 시점의 현재 가격.

        Raises:
            ValueError: 이미 트리거되었거나 비활성 상태인 경우.
        """
        if self.is_triggered:
            raise ValueError("이미 트리거된 알림입니다")
        if not self.is_active:
            raise ValueError("비활성 알림은 트리거할 수 없습니다")

        self.is_triggered = True
        self.triggered_at = _now_kst()
        self.triggered_price = current_price
        self.is_active = False
        self.updated_at = _now_kst()

    def update_target(self, new_price: Decimal) -> None:
        """목표 가격을 변경한다.

        Args:
            new_price: 새로운 목표 가격.

        Raises:
            ValueError: 가격이 0 이하인 경우.
        """
        if new_price <= Decimal("0"):
            raise ValueError("목표 가격은 0보다 커야 합니다")
        self.target_price = new_price
        self.updated_at = _now_kst()

    def update_note(self, note: Optional[str]) -> None:
        """메모를 갱신한다.

        Args:
            note: 새로운 메모 (None이면 삭제).

        Raises:
            ValueError: 메모가 200자를 초과하는 경우.
        """
        if note is not None and len(note) > 200:
            raise ValueError("메모는 200자를 초과할 수 없습니다")
        self.note = note
        self.updated_at = _now_kst()

    def check_condition(self, current_price: Decimal) -> bool:
        """현재 가격이 알림 조건을 충족하는지 확인한다.

        Args:
            current_price: 현재 시장 가격.

        Returns:
            조건 충족 여부.
        """
        if not self.is_active or self.is_triggered:
            return False

        if self.condition == AlertCondition.ABOVE:
            return current_price >= self.target_price
        elif self.condition == AlertCondition.BELOW:
            return current_price <= self.target_price
        elif self.condition == AlertCondition.PERCENT_UP:
            # reference_price 대비 상승률이 target_price(%) 이상이면 트리거
            if self.reference_price is None or self.reference_price <= Decimal("0"):
                return False
            pct_change = (current_price - self.reference_price) / self.reference_price * Decimal("100")
            return pct_change >= self.target_price
        elif self.condition == AlertCondition.PERCENT_DOWN:
            # reference_price 대비 하락률이 target_price(%) 이상이면 트리거
            if self.reference_price is None or self.reference_price <= Decimal("0"):
                return False
            pct_change = (self.reference_price - current_price) / self.reference_price * Decimal("100")
            return pct_change >= self.target_price

        return False

    @property
    def is_pending(self) -> bool:
        """아직 트리거되지 않은 활성 알림인지 확인."""
        return self.is_active and not self.is_triggered

    def __repr__(self) -> str:
        return (
            f"PriceAlert(id={self.id}, symbol={self.symbol}, "
            f"condition={self.condition.value}, target={self.target_price}, "
            f"active={self.is_active}, triggered={self.is_triggered})"
        )
