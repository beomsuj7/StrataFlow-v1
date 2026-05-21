"""
Price Alert Domain Entity -- 단위 테스트

도메인 엔티티의 비즈니스 규칙을 검증한다.
인프라 의존성 없이 순수 로직만 테스트한다.
"""
import pytest
from decimal import Decimal
from datetime import datetime, timezone

from app.domain.entities.price_alert import AlertCondition, PriceAlert


# ============================================================================
# 생성 검증
# ============================================================================

class TestPriceAlertCreation:
    """PriceAlert 엔티티 생성 테스트."""

    def test_create_valid_alert(self) -> None:
        """유효한 데이터로 알림을 생성할 수 있다."""
        alert = PriceAlert(
            user_id=1,
            symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"),
        )
        assert alert.user_id == 1
        assert alert.symbol == "005930"
        assert alert.condition == AlertCondition.ABOVE
        assert alert.target_price == Decimal("80000")
        assert alert.is_active is True
        assert alert.is_triggered is False
        assert alert.note is None
        assert alert.triggered_at is None
        assert alert.triggered_price is None

    def test_create_alert_with_note(self) -> None:
        """메모가 포함된 알림을 생성할 수 있다."""
        alert = PriceAlert(
            user_id=1,
            symbol="005930",
            condition=AlertCondition.BELOW,
            target_price=Decimal("70000"),
            note="지지선 이탈 감시",
        )
        assert alert.note == "지지선 이탈 감시"

    def test_create_alert_with_all_conditions(self) -> None:
        """모든 조건 유형으로 알림을 생성할 수 있다."""
        for condition in AlertCondition:
            kwargs = dict(
                user_id=1,
                symbol="005930",
                condition=condition,
                target_price=Decimal("1000"),
            )
            # PERCENT 조건은 reference_price 필수
            if condition in (AlertCondition.PERCENT_UP, AlertCondition.PERCENT_DOWN):
                kwargs["reference_price"] = Decimal("50000")
            alert = PriceAlert(**kwargs)
            assert alert.condition == condition


# ============================================================================
# 검증 실패 테스트
# ============================================================================

class TestPriceAlertValidation:
    """PriceAlert 비즈니스 규칙 검증 테스트."""

    def test_zero_target_price_raises(self) -> None:
        """목표 가격이 0이면 ValueError가 발생한다."""
        with pytest.raises(ValueError, match="목표 가격은 0보다 커야 합니다"):
            PriceAlert(
                user_id=1,
                symbol="005930",
                condition=AlertCondition.ABOVE,
                target_price=Decimal("0"),
            )

    def test_negative_target_price_raises(self) -> None:
        """목표 가격이 음수이면 ValueError가 발생한다."""
        with pytest.raises(ValueError, match="목표 가격은 0보다 커야 합니다"):
            PriceAlert(
                user_id=1,
                symbol="005930",
                condition=AlertCondition.ABOVE,
                target_price=Decimal("-100"),
            )

    def test_empty_symbol_raises(self) -> None:
        """종목 코드가 빈 문자열이면 ValueError가 발생한다."""
        with pytest.raises(ValueError, match="종목 코드는 비어 있을 수 없습니다"):
            PriceAlert(
                user_id=1,
                symbol="",
                condition=AlertCondition.ABOVE,
                target_price=Decimal("80000"),
            )

    def test_whitespace_symbol_raises(self) -> None:
        """종목 코드가 공백만이면 ValueError가 발생한다."""
        with pytest.raises(ValueError, match="종목 코드는 비어 있을 수 없습니다"):
            PriceAlert(
                user_id=1,
                symbol="   ",
                condition=AlertCondition.ABOVE,
                target_price=Decimal("80000"),
            )

    def test_long_symbol_raises(self) -> None:
        """종목 코드가 20자를 초과하면 ValueError가 발생한다."""
        with pytest.raises(ValueError, match="종목 코드는 20자를 초과할 수 없습니다"):
            PriceAlert(
                user_id=1,
                symbol="A" * 21,
                condition=AlertCondition.ABOVE,
                target_price=Decimal("80000"),
            )

    def test_long_note_raises(self) -> None:
        """메모가 200자를 초과하면 ValueError가 발생한다."""
        with pytest.raises(ValueError, match="메모는 200자를 초과할 수 없습니다"):
            PriceAlert(
                user_id=1,
                symbol="005930",
                condition=AlertCondition.ABOVE,
                target_price=Decimal("80000"),
                note="X" * 201,
            )


# ============================================================================
# 비즈니스 메서드 테스트
# ============================================================================

class TestPriceAlertBusinessLogic:
    """PriceAlert 도메인 비즈니스 메서드 테스트."""

    def _make_alert(self, **kwargs) -> PriceAlert:
        """테스트용 알림 생성 헬퍼."""
        defaults = {
            "user_id": 1,
            "symbol": "005930",
            "condition": AlertCondition.ABOVE,
            "target_price": Decimal("80000"),
            "id": 42,
        }
        defaults.update(kwargs)
        return PriceAlert(**defaults)

    def test_deactivate(self) -> None:
        """알림을 비활성화할 수 있다."""
        alert = self._make_alert()
        assert alert.is_active is True

        alert.deactivate()

        assert alert.is_active is False
        assert alert.updated_at is not None

    def test_activate_resets_trigger(self) -> None:
        """비활성 알림을 다시 활성화하면 트리거 상태가 초기화된다."""
        alert = self._make_alert(is_active=False, is_triggered=True)

        alert.activate()

        assert alert.is_active is True
        assert alert.is_triggered is False
        assert alert.triggered_at is None
        assert alert.triggered_price is None

    def test_trigger(self) -> None:
        """가격 조건 충족 시 트리거된다."""
        alert = self._make_alert()

        alert.trigger(Decimal("81000"))

        assert alert.is_triggered is True
        assert alert.triggered_price == Decimal("81000")
        assert alert.triggered_at is not None
        assert alert.is_active is False

    def test_trigger_already_triggered_raises(self) -> None:
        """이미 트리거된 알림을 다시 트리거하면 에러가 발생한다."""
        alert = self._make_alert()
        alert.trigger(Decimal("81000"))

        with pytest.raises(ValueError, match="이미 트리거된 알림"):
            alert.trigger(Decimal("82000"))

    def test_trigger_inactive_raises(self) -> None:
        """비활성 알림을 트리거하면 에러가 발생한다."""
        alert = self._make_alert(is_active=False)

        with pytest.raises(ValueError, match="비활성 알림은 트리거할 수 없습니다"):
            alert.trigger(Decimal("81000"))

    def test_update_target(self) -> None:
        """목표 가격을 변경할 수 있다."""
        alert = self._make_alert()

        alert.update_target(Decimal("90000"))

        assert alert.target_price == Decimal("90000")
        assert alert.updated_at is not None

    def test_update_target_invalid_raises(self) -> None:
        """유효하지 않은 가격으로 변경하면 에러가 발생한다."""
        alert = self._make_alert()

        with pytest.raises(ValueError, match="목표 가격은 0보다 커야 합니다"):
            alert.update_target(Decimal("0"))

    def test_update_note(self) -> None:
        """메모를 갱신할 수 있다."""
        alert = self._make_alert()

        alert.update_note("저항선 돌파 감시")
        assert alert.note == "저항선 돌파 감시"

        alert.update_note(None)
        assert alert.note is None

    def test_update_note_too_long_raises(self) -> None:
        """200자 초과 메모로 갱신하면 에러가 발생한다."""
        alert = self._make_alert()

        with pytest.raises(ValueError, match="메모는 200자를 초과할 수 없습니다"):
            alert.update_note("X" * 201)


# ============================================================================
# 조건 체크 테스트
# ============================================================================

class TestCheckCondition:
    """check_condition 메서드 테스트."""

    def test_above_condition_met(self) -> None:
        """ABOVE: 현재 가격이 목표 이상이면 True."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"), id=1,
        )
        assert alert.check_condition(Decimal("80000")) is True
        assert alert.check_condition(Decimal("85000")) is True
        assert alert.check_condition(Decimal("79999")) is False

    def test_below_condition_met(self) -> None:
        """BELOW: 현재 가격이 목표 이하이면 True."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.BELOW,
            target_price=Decimal("70000"), id=1,
        )
        assert alert.check_condition(Decimal("70000")) is True
        assert alert.check_condition(Decimal("65000")) is True
        assert alert.check_condition(Decimal("70001")) is False

    def test_inactive_always_false(self) -> None:
        """비활성 알림은 조건을 체크하지 않는다."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"), id=1,
            is_active=False,
        )
        assert alert.check_condition(Decimal("100000")) is False

    def test_triggered_always_false(self) -> None:
        """이미 트리거된 알림은 조건을 체크하지 않는다."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"), id=1,
        )
        alert.trigger(Decimal("81000"))
        assert alert.check_condition(Decimal("100000")) is False


# ============================================================================
# 프로퍼티 테스트
# ============================================================================

class TestPriceAlertProperties:
    """PriceAlert 프로퍼티 테스트."""

    def test_is_pending(self) -> None:
        """활성이고 트리거되지 않은 알림은 pending이다."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"), id=1,
        )
        assert alert.is_pending is True

    def test_not_pending_when_inactive(self) -> None:
        """비활성 알림은 pending이 아니다."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"), id=1,
            is_active=False,
        )
        assert alert.is_pending is False

    def test_not_pending_when_triggered(self) -> None:
        """트리거된 알림은 pending이 아니다."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"), id=1,
        )
        alert.trigger(Decimal("81000"))
        assert alert.is_pending is False

    def test_repr(self) -> None:
        """repr 문자열이 올바르다."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"), id=42,
        )
        r = repr(alert)
        assert "PriceAlert" in r
        assert "005930" in r
        assert "ABOVE" in r


# ============================================================================
# PERCENT_UP / PERCENT_DOWN 퍼센트 조건 테스트
# ============================================================================


class TestPercentUpCondition:
    """PERCENT_UP 조건 check_condition 퍼센트 수학 검증."""

    def _make(self, target_pct: str, ref: str = "10000") -> PriceAlert:
        return PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.PERCENT_UP,
            target_price=Decimal(target_pct),
            reference_price=Decimal(ref), id=1,
        )

    def test_exact_boundary_triggers(self) -> None:
        """기준가 대비 정확히 target% 상승하면 True."""
        alert = self._make("5")  # ref=10000, 5% up = 10500
        assert alert.check_condition(Decimal("10500")) is True

    def test_above_boundary_triggers(self) -> None:
        """기준가 대비 target% 이상 상승하면 True."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("11000")) is True

    def test_below_boundary_does_not_trigger(self) -> None:
        """기준가 대비 target% 미만 상승이면 False."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("10499")) is False

    def test_no_change_does_not_trigger(self) -> None:
        """가격 변동 없으면 False."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("10000")) is False

    def test_price_drop_does_not_trigger(self) -> None:
        """가격 하락이면 False."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("9000")) is False


class TestPercentDownCondition:
    """PERCENT_DOWN 조건 check_condition 퍼센트 수학 검증."""

    def _make(self, target_pct: str, ref: str = "10000") -> PriceAlert:
        return PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.PERCENT_DOWN,
            target_price=Decimal(target_pct),
            reference_price=Decimal(ref), id=1,
        )

    def test_exact_boundary_triggers(self) -> None:
        """기준가 대비 정확히 target% 하락하면 True."""
        alert = self._make("5")  # ref=10000, 5% down = 9500
        assert alert.check_condition(Decimal("9500")) is True

    def test_below_boundary_triggers(self) -> None:
        """기준가 대비 target% 이상 하락하면 True."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("9000")) is True

    def test_above_boundary_does_not_trigger(self) -> None:
        """기준가 대비 target% 미만 하락이면 False."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("9501")) is False

    def test_no_change_does_not_trigger(self) -> None:
        """가격 변동 없으면 False."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("10000")) is False

    def test_price_rise_does_not_trigger(self) -> None:
        """가격 상승이면 False."""
        alert = self._make("5")
        assert alert.check_condition(Decimal("11000")) is False


class TestPercentConditionValidation:
    """PERCENT_UP/DOWN 생성 시 reference_price 검증 테스트."""

    def test_percent_up_without_reference_raises(self) -> None:
        """PERCENT_UP에 reference_price 없으면 ValueError."""
        with pytest.raises(ValueError, match="기준가"):
            PriceAlert(
                user_id=1, symbol="005930",
                condition=AlertCondition.PERCENT_UP,
                target_price=Decimal("5"),
            )

    def test_percent_down_without_reference_raises(self) -> None:
        """PERCENT_DOWN에 reference_price 없으면 ValueError."""
        with pytest.raises(ValueError, match="기준가"):
            PriceAlert(
                user_id=1, symbol="005930",
                condition=AlertCondition.PERCENT_DOWN,
                target_price=Decimal("5"),
            )

    def test_percent_up_zero_reference_raises(self) -> None:
        """PERCENT_UP에 reference_price=0이면 ValueError."""
        with pytest.raises(ValueError, match="기준가"):
            PriceAlert(
                user_id=1, symbol="005930",
                condition=AlertCondition.PERCENT_UP,
                target_price=Decimal("5"),
                reference_price=Decimal("0"),
            )

    def test_percent_down_negative_reference_raises(self) -> None:
        """PERCENT_DOWN에 reference_price 음수이면 ValueError."""
        with pytest.raises(ValueError, match="기준가"):
            PriceAlert(
                user_id=1, symbol="005930",
                condition=AlertCondition.PERCENT_DOWN,
                target_price=Decimal("5"),
                reference_price=Decimal("-100"),
            )

    def test_above_does_not_require_reference(self) -> None:
        """ABOVE 조건은 reference_price 없어도 생성 가능."""
        alert = PriceAlert(
            user_id=1, symbol="005930",
            condition=AlertCondition.ABOVE,
            target_price=Decimal("80000"),
        )
        assert alert.reference_price is None
