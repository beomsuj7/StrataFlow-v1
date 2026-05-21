"""
Price Alert Application Service

유스케이스 오케스트레이션 -- 가격 알림의 CRUD와 비즈니스 워크플로우를 담당한다.
Router(Presentation)와 Repository(Infrastructure) 사이를 중재한다.
"""
from decimal import Decimal
from typing import List, Optional

from shared.core.exceptions import RecordNotFoundError, ValidationError
from shared.core.logger import get_logger
from app.domain.entities.price_alert import AlertCondition, PriceAlert
from app.domain.repositories.price_alert_repository import IPriceAlertRepository

logger = get_logger(__name__)

# 사용자당 최대 활성 알림 수
MAX_ACTIVE_ALERTS_PER_USER = 50


class PriceAlertService:
    """가격 알림 Application Service.

    모든 비즈니스 워크플로우를 오케스트레이션하며,
    도메인 엔티티의 비즈니스 규칙을 활용하고
    리포지토리를 통해 영속성을 처리한다.

    Args:
        repository: IPriceAlertRepository 구현체 (DI로 주입).
    """

    def __init__(self, repository: IPriceAlertRepository) -> None:
        self._repository = repository

    async def create_alert(
        self,
        user_id: int,
        symbol: str,
        condition: str,
        target_price: Decimal,
        note: Optional[str] = None,
        reference_price: Optional[Decimal] = None,
    ) -> PriceAlert:
        """새 가격 알림을 생성한다.

        Args:
            user_id: 사용자 ID.
            symbol: 종목 코드.
            condition: 알림 조건 (ABOVE, BELOW, PERCENT_UP, PERCENT_DOWN).
            target_price: 목표 가격 (ABOVE/BELOW) 또는 목표 백분율 (PERCENT_UP/DOWN).
            note: 사용자 메모 (선택).
            reference_price: PERCENT_UP/DOWN 기준가 (생성 시점 시장가).

        Returns:
            생성된 PriceAlert 엔티티.

        Raises:
            ValidationError: 활성 알림 한도 초과 또는 유효하지 않은 입력.
        """
        # 활성 알림 한도 검증
        active_count = await self._repository.count_active_by_user(user_id)
        if active_count >= MAX_ACTIVE_ALERTS_PER_USER:
            raise ValidationError(
                f"사용자당 최대 {MAX_ACTIVE_ALERTS_PER_USER}개의 활성 알림만 허용됩니다"
            )

        # 조건 enum 변환 및 검증
        try:
            alert_condition = AlertCondition(condition)
        except ValueError:
            raise ValidationError(f"유효하지 않은 알림 조건: {condition}")

        # 도메인 엔티티 생성 (비즈니스 규칙 검증은 __post_init__에서)
        try:
            alert = PriceAlert(
                user_id=user_id,
                symbol=symbol.upper().strip(),
                condition=alert_condition,
                target_price=target_price,
                note=note,
                reference_price=reference_price,
            )
        except ValueError as e:
            raise ValidationError(str(e))

        # 영속화
        created = await self._repository.create(alert)
        logger.info(
            "가격 알림 생성",
            user_id=user_id,
            alert_id=created.id,
            symbol=created.symbol,
            condition=created.condition.value,
        )
        return created

    async def get_alert(self, alert_id: int, user_id: int) -> PriceAlert:
        """특정 가격 알림을 조회한다.

        Args:
            alert_id: 알림 ID.
            user_id: 소유자 사용자 ID.

        Returns:
            PriceAlert 엔티티.

        Raises:
            NotFoundError: 알림이 존재하지 않을 때.
        """
        alert = await self._repository.get_by_id(alert_id, user_id)
        if not alert:
            raise RecordNotFoundError("PriceAlert", str(alert_id))
        return alert

    async def list_alerts(
        self,
        user_id: int,
        filter_status: Optional[str] = None,
        symbol: Optional[str] = None,
    ) -> List[PriceAlert]:
        """사용자의 가격 알림 목록을 조회한다.

        Args:
            user_id: 사용자 ID.
            filter_status: 상태 필터 (active, triggered, inactive, all).
            symbol: 종목 코드 필터.

        Returns:
            PriceAlert 엔티티 목록.
        """
        return await self._repository.list_by_user(
            user_id,
            filter_status=filter_status,
            symbol=symbol,
        )

    async def get_summary(self, user_id: int) -> dict:
        """사용자의 알림 상태별 카운트 요약을 반환한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            total, active, triggered, inactive 키를 가진 딕셔너리.
        """
        return await self._repository.get_summary(user_id)

    async def update_alert(
        self,
        alert_id: int,
        user_id: int,
        target_price: Optional[Decimal] = None,
        note: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> PriceAlert:
        """기존 가격 알림을 갱신한다.

        Args:
            alert_id: 알림 ID.
            user_id: 소유자 사용자 ID.
            target_price: 새 목표 가격 (선택).
            note: 새 메모 (선택).
            is_active: 활성 상태 변경 (선택).

        Returns:
            갱신된 PriceAlert 엔티티.

        Raises:
            NotFoundError: 알림이 존재하지 않을 때.
            ValidationError: 입력이 유효하지 않을 때.
        """
        alert = await self._repository.get_by_id(alert_id, user_id)
        if not alert:
            raise RecordNotFoundError("PriceAlert", str(alert_id))

        # 도메인 엔티티의 비즈니스 메서드 사용
        try:
            if target_price is not None:
                alert.update_target(target_price)
            if note is not None:
                alert.update_note(note)
            if is_active is not None:
                if is_active:
                    alert.activate()
                else:
                    alert.deactivate()
        except ValueError as e:
            raise ValidationError(str(e))

        updated = await self._repository.update(alert)
        return updated

    async def delete_alert(self, alert_id: int, user_id: int) -> None:
        """가격 알림을 영구 삭제한다.

        Args:
            alert_id: 알림 ID.
            user_id: 소유자 사용자 ID.

        Raises:
            NotFoundError: 알림이 존재하지 않을 때.
        """
        deleted = await self._repository.delete(alert_id, user_id)
        if not deleted:
            raise RecordNotFoundError("PriceAlert", str(alert_id))

        logger.info("가격 알림 삭제", alert_id=alert_id, user_id=user_id)

    async def deactivate_alert(self, alert_id: int, user_id: int) -> PriceAlert:
        """가격 알림을 비활성화한다 (삭제하지 않고).

        Args:
            alert_id: 알림 ID.
            user_id: 소유자 사용자 ID.

        Returns:
            비활성화된 PriceAlert 엔티티.

        Raises:
            NotFoundError: 알림이 존재하지 않을 때.
        """
        alert = await self._repository.get_by_id(alert_id, user_id)
        if not alert:
            raise RecordNotFoundError("PriceAlert", str(alert_id))

        alert.deactivate()
        updated = await self._repository.update(alert)
        return updated

    async def evaluate_price(self, symbol: str, current_price: Decimal) -> List[PriceAlert]:
        """특정 종목의 현재 가격을 모든 활성 알림과 대조하여 조건 충족 시 트리거한다.

        이 메서드는 실시간 시세가 도착할 때마다 호출되어야 한다.

        Args:
            symbol: 종목 코드.
            current_price: 현재 시장 가격.

        Returns:
            이번 평가에서 트리거된 PriceAlert 목록 (없으면 빈 리스트).
        """
        triggered: List[PriceAlert] = []

        active_alerts = await self._repository.list_active_for_symbol(symbol)
        if not active_alerts:
            return triggered

        # Check conditions without DB writes
        alerts_to_update: List[PriceAlert] = []
        for alert in active_alerts:
            try:
                if alert.check_condition(current_price):
                    alert.trigger(current_price)
                    alerts_to_update.append(alert)
            except Exception as e:
                logger.error(
                    "알림 평가 중 오류",
                    alert_id=alert.id,
                    symbol=symbol,
                    error=str(e),
                )

        # Batch update all triggered alerts
        for alert in alerts_to_update:
            try:
                updated = await self._repository.update(alert)
                triggered.append(updated)
                logger.info(
                    "가격 알림 트리거",
                    alert_id=alert.id,
                    user_id=alert.user_id,
                    symbol=symbol,
                    condition=alert.condition.value,
                    target_price=str(alert.target_price),
                    current_price=str(current_price),
                )
            except Exception as e:
                logger.error("알림 업데이트 실패", alert_id=alert.id, error=str(e))

        return triggered

    # ------------------------------------------------------------------
    # KIS Price Fetch for Polling-mode Alert Evaluation
    # ------------------------------------------------------------------

    async def evaluate_price_via_kis(self, symbol: str) -> List[PriceAlert]:
        """Fetch current price from KIS API and evaluate alerts.

        Useful when WebSocket real-time data is not available.
        Uses ``inquire_price`` (tr_id: FHKST01010100).
        """
        try:
            import asyncio
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.inquire_price, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                price_col = next(
                    (c for c in df.columns if "stck_prpr" in c.lower()),
                    None,
                )
                if price_col is not None:
                    current_price = Decimal(str(df.iloc[0][price_col]).replace(",", ""))
                    return await self.evaluate_price(symbol, current_price)
        except Exception as exc:
            logger.warning("KIS price fetch for alert evaluation failed for %s: %s", symbol, exc)
        return []
