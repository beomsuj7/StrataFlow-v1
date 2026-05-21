"""
Price Alert Application Service -- 단위 테스트

Repository를 Mock하여 서비스 계층의 오케스트레이션 로직을 검증한다.
"""
import pytest
from decimal import Decimal
from typing import List, Optional
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime, timezone

from app.domain.entities.price_alert import AlertCondition, PriceAlert
from app.domain.repositories.price_alert_repository import IPriceAlertRepository
from app.application.services.price_alert_service import PriceAlertService, MAX_ACTIVE_ALERTS_PER_USER
from shared.core.exceptions import RecordNotFoundError, ValidationError


# ============================================================================
# Fixtures
# ============================================================================

def _make_alert(
    *,
    alert_id: int = 1,
    user_id: int = 1,
    symbol: str = "005930",
    condition: AlertCondition = AlertCondition.ABOVE,
    target_price: Decimal = Decimal("80000"),
    note: Optional[str] = None,
    is_active: bool = True,
    is_triggered: bool = False,
) -> PriceAlert:
    """테스트용 PriceAlert 엔티티 생성 헬퍼."""
    return PriceAlert(
        id=alert_id,
        user_id=user_id,
        symbol=symbol,
        condition=condition,
        target_price=target_price,
        note=note,
        is_active=is_active,
        is_triggered=is_triggered,
    )


class MockPriceAlertRepository:
    """테스트용 IPriceAlertRepository Mock 구현체.

    ABC를 직접 상속하지 않고 AsyncMock으로 모든 메서드를 정의한다.
    """

    def __init__(self) -> None:
        self.create = AsyncMock()
        self.get_by_id = AsyncMock()
        self.list_by_user = AsyncMock()
        self.count_active_by_user = AsyncMock()
        self.get_summary = AsyncMock()
        self.update = AsyncMock()
        self.delete = AsyncMock()


@pytest.fixture
def mock_repo() -> MockPriceAlertRepository:
    """Mock 리포지토리를 반환한다."""
    return MockPriceAlertRepository()


@pytest.fixture
def service(mock_repo: MockPriceAlertRepository) -> PriceAlertService:
    """PriceAlertService 인스턴스를 Mock 리포지토리로 생성한다."""
    return PriceAlertService(mock_repo)


# ============================================================================
# create_alert 테스트
# ============================================================================

class TestCreateAlert:
    """PriceAlertService.create_alert 테스트."""

    @pytest.mark.asyncio
    async def test_create_alert_success(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """정상적으로 알림을 생성한다."""
        expected = _make_alert()
        mock_repo.count_active_by_user.return_value = 0
        mock_repo.create.return_value = expected

        result = await service.create_alert(
            user_id=1,
            symbol="005930",
            condition="ABOVE",
            target_price=Decimal("80000"),
            note=None,
        )

        assert result.symbol == "005930"
        assert result.condition == AlertCondition.ABOVE
        mock_repo.count_active_by_user.assert_awaited_once_with(1)
        mock_repo.create.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_alert_with_note(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """메모가 포함된 알림을 생성한다."""
        expected = _make_alert(note="테스트 메모")
        mock_repo.count_active_by_user.return_value = 0
        mock_repo.create.return_value = expected

        result = await service.create_alert(
            user_id=1,
            symbol="005930",
            condition="ABOVE",
            target_price=Decimal("80000"),
            note="테스트 메모",
        )

        assert result.note == "테스트 메모"

    @pytest.mark.asyncio
    async def test_create_alert_exceeds_limit_raises(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """활성 알림 한도 초과 시 ValidationError가 발생한다."""
        mock_repo.count_active_by_user.return_value = MAX_ACTIVE_ALERTS_PER_USER

        with pytest.raises(ValidationError, match="최대"):
            await service.create_alert(
                user_id=1,
                symbol="005930",
                condition="ABOVE",
                target_price=Decimal("80000"),
            )

        mock_repo.create.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_create_alert_invalid_condition_raises(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """유효하지 않은 조건 유형이면 ValidationError가 발생한다."""
        mock_repo.count_active_by_user.return_value = 0

        with pytest.raises(ValidationError, match="유효하지 않은 알림 조건"):
            await service.create_alert(
                user_id=1,
                symbol="005930",
                condition="INVALID",
                target_price=Decimal("80000"),
            )

    @pytest.mark.asyncio
    async def test_create_alert_uppercase_symbol(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """종목 코드가 대문자로 정규화된다."""
        expected = _make_alert(symbol="AAPL")
        mock_repo.count_active_by_user.return_value = 0
        mock_repo.create.return_value = expected

        await service.create_alert(
            user_id=1,
            symbol="aapl",
            condition="ABOVE",
            target_price=Decimal("200"),
        )

        # create에 전달된 엔티티의 symbol이 대문자인지 확인
        call_args = mock_repo.create.call_args
        created_entity: PriceAlert = call_args[0][0]
        assert created_entity.symbol == "AAPL"


# ============================================================================
# get_alert 테스트
# ============================================================================

class TestGetAlert:
    """PriceAlertService.get_alert 테스트."""

    @pytest.mark.asyncio
    async def test_get_alert_success(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """존재하는 알림을 조회한다."""
        expected = _make_alert()
        mock_repo.get_by_id.return_value = expected

        result = await service.get_alert(1, 1)

        assert result.id == 1
        mock_repo.get_by_id.assert_awaited_once_with(1, 1)

    @pytest.mark.asyncio
    async def test_get_alert_not_found_raises(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """존재하지 않는 알림이면 NotFoundError가 발생한다."""
        mock_repo.get_by_id.return_value = None

        with pytest.raises(RecordNotFoundError):
            await service.get_alert(999, 1)


# ============================================================================
# list_alerts 테스트
# ============================================================================

class TestListAlerts:
    """PriceAlertService.list_alerts 테스트."""

    @pytest.mark.asyncio
    async def test_list_all_alerts(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """사용자의 전체 알림 목록을 조회한다."""
        alerts = [_make_alert(alert_id=i) for i in range(3)]
        mock_repo.list_by_user.return_value = alerts

        result = await service.list_alerts(user_id=1)

        assert len(result) == 3
        mock_repo.list_by_user.assert_awaited_once_with(
            1, filter_status=None, symbol=None
        )

    @pytest.mark.asyncio
    async def test_list_filtered_alerts(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """상태 필터를 전달하여 알림을 조회한다."""
        mock_repo.list_by_user.return_value = []

        await service.list_alerts(user_id=1, filter_status="active", symbol="005930")

        mock_repo.list_by_user.assert_awaited_once_with(
            1, filter_status="active", symbol="005930"
        )


# ============================================================================
# get_summary 테스트
# ============================================================================

class TestGetSummary:
    """PriceAlertService.get_summary 테스트."""

    @pytest.mark.asyncio
    async def test_get_summary(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """알림 상태 요약을 반환한다."""
        mock_repo.get_summary.return_value = {
            "total": 10, "active": 5, "triggered": 3, "inactive": 2,
        }

        result = await service.get_summary(1)

        assert result["total"] == 10
        assert result["active"] == 5
        assert result["triggered"] == 3
        assert result["inactive"] == 2


# ============================================================================
# update_alert 테스트
# ============================================================================

class TestUpdateAlert:
    """PriceAlertService.update_alert 테스트."""

    @pytest.mark.asyncio
    async def test_update_target_price(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """목표 가격을 변경한다."""
        existing = _make_alert()
        updated = _make_alert(target_price=Decimal("90000"))
        mock_repo.get_by_id.return_value = existing
        mock_repo.update.return_value = updated

        result = await service.update_alert(
            alert_id=1, user_id=1, target_price=Decimal("90000")
        )

        assert result.target_price == Decimal("90000")

    @pytest.mark.asyncio
    async def test_update_not_found_raises(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """존재하지 않는 알림을 수정하면 NotFoundError가 발생한다."""
        mock_repo.get_by_id.return_value = None

        with pytest.raises(RecordNotFoundError):
            await service.update_alert(
                alert_id=999, user_id=1, target_price=Decimal("90000")
            )

    @pytest.mark.asyncio
    async def test_update_deactivate(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """알림을 비활성화한다."""
        existing = _make_alert()
        deactivated = _make_alert(is_active=False)
        mock_repo.get_by_id.return_value = existing
        mock_repo.update.return_value = deactivated

        result = await service.update_alert(
            alert_id=1, user_id=1, is_active=False
        )

        assert result.is_active is False

    @pytest.mark.asyncio
    async def test_update_invalid_price_raises(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """유효하지 않은 가격으로 수정하면 ValidationError가 발생한다."""
        existing = _make_alert()
        mock_repo.get_by_id.return_value = existing

        with pytest.raises(ValidationError, match="목표 가격은 0보다 커야 합니다"):
            await service.update_alert(
                alert_id=1, user_id=1, target_price=Decimal("0")
            )


# ============================================================================
# delete_alert 테스트
# ============================================================================

class TestDeleteAlert:
    """PriceAlertService.delete_alert 테스트."""

    @pytest.mark.asyncio
    async def test_delete_success(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """알림을 성공적으로 삭제한다."""
        mock_repo.delete.return_value = True

        await service.delete_alert(1, 1)

        mock_repo.delete.assert_awaited_once_with(1, 1)

    @pytest.mark.asyncio
    async def test_delete_not_found_raises(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """존재하지 않는 알림을 삭제하면 NotFoundError가 발생한다."""
        mock_repo.delete.return_value = False

        with pytest.raises(RecordNotFoundError):
            await service.delete_alert(999, 1)


# ============================================================================
# deactivate_alert 테스트
# ============================================================================

class TestDeactivateAlert:
    """PriceAlertService.deactivate_alert 테스트."""

    @pytest.mark.asyncio
    async def test_deactivate_success(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """알림을 비활성화한다."""
        existing = _make_alert()
        deactivated = _make_alert(is_active=False)
        mock_repo.get_by_id.return_value = existing
        mock_repo.update.return_value = deactivated

        result = await service.deactivate_alert(1, 1)

        assert result.is_active is False

    @pytest.mark.asyncio
    async def test_deactivate_not_found_raises(
        self, service: PriceAlertService, mock_repo: MockPriceAlertRepository
    ) -> None:
        """존재하지 않는 알림을 비활성화하면 NotFoundError가 발생한다."""
        mock_repo.get_by_id.return_value = None

        with pytest.raises(RecordNotFoundError):
            await service.deactivate_alert(999, 1)
