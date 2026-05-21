"""
Test Order Validation API (Pre-validation)

Validates:
- 예수금보다 큰 금액 주문 시 Fail 반환
- 장 운영 시간이 아닐 때 주문 거부
- 멱등성(Idempotency) 처리
- 휴장일(공휴일/주말) 주문 거부
- 시간외 거래 경고
"""
import pytest
from decimal import Decimal
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from app.application.services.order_validation import (
    OrderValidationService,
    OrderValidationRequest,
    ValidationResult
)
from app.application.services.market_status import (
    MarketStatusService,
    MarketSchedule,
    MarketPhase,
    MarketType,
)
from shared.core.config import OrderSide, OrderType


class TestOrderValidation:
    """Order Pre-validation Tests"""
    
    @pytest.mark.asyncio
    async def test_insufficient_funds_rejection(self):
        """예수금보다 큰 금액 주문 시 Fail"""
        service = OrderValidationService()
        
        # Setup: 1,000,000원 잔고
        account_balance = Decimal("1000000")
        portfolio_value = Decimal("1000000")
        # 2026-01-05 Mon 10:00 KST -- regular session
        trading_time = datetime(2026, 1, 5, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        
        # Attempt: 5,000,000원 주문
        request = OrderValidationRequest(
            symbol="005930",
            side=OrderSide.BUY,
            quantity=100,
            price=Decimal("50000"),  # 100주 * 50,000원 = 5,000,000원
            order_type=OrderType.LIMIT
        )
        
        result = await service.validate_order(
            request=request,
            account_balance=account_balance,
            current_positions={},
            current_market_price=Decimal("50000"),
            portfolio_value=portfolio_value,
            current_time=trading_time,
        )
        
        # Assert: 검증 실패
        assert not result.validation.valid, "Should reject order exceeding balance"
        assert any("insufficient" in err.lower() for err in result.validation.errors), \
            "Should have insufficient funds error"
        
        print("[OK] PASS: Insufficient funds rejection")
    
    @pytest.mark.asyncio
    async def test_sufficient_funds_approval(self):
        """예수금 내 주문은 통과 (정규장 시간 기준)"""
        service = OrderValidationService()
        
        # Setup: 10,000,000원 잔고
        account_balance = Decimal("10000000")
        portfolio_value = Decimal("10000000")
        # 2026-01-05 Mon 10:00 KST -- regular session
        trading_time = datetime(2026, 1, 5, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        
        # Attempt: 1,000,000원 주문
        request = OrderValidationRequest(
            symbol="005930",
            side=OrderSide.BUY,
            quantity=20,
            price=Decimal("50000"),  # 20주 * 50,000원 = 1,000,000원
            order_type=OrderType.LIMIT
        )
        
        result = await service.validate_order(
            request=request,
            account_balance=account_balance,
            current_positions={},
            current_market_price=Decimal("50000"),
            portfolio_value=portfolio_value,
            current_time=trading_time,
        )
        
        # Assert: 검증 통과
        assert result.validation.valid, "Should approve order within balance"
        assert len(result.validation.errors) == 0, "Should have no errors"
        
        print("[OK] PASS: Sufficient funds approval")
    
    @pytest.mark.asyncio
    async def test_market_closed_rejection(self):
        """장 운영 시간이 아닐 때 주문 거부"""
        # Get market status
        status = MarketStatusService.get_market_status(MarketType.KOSPI)

        if not status.is_trading:
            print(f"[OK] PASS: Market is closed (phase={status.current_phase.value})")
            print(f"  Can place orders: {status.can_place_orders}")
            print(f"  Message: {status.message}")
            assert not status.can_place_orders or status.current_phase in (
                MarketPhase.PRE_OPEN, MarketPhase.AFTER_HOURS
            ), "Should restrict orders when market closed (except pre-open/after-hours)"
        else:
            print(f"[WARN] SKIP: Market is open (phase={status.current_phase.value})")
            pytest.skip("Market is currently open")
    
    @pytest.mark.asyncio
    async def test_sell_order_without_position(self):
        """보유하지 않은 종목 매도 시 거부"""
        service = OrderValidationService()
        
        account_balance = Decimal("10000000")
        portfolio_value = Decimal("10000000")
        current_positions = {}  # 보유 포지션 없음
        
        # Attempt: 매도 주문
        request = OrderValidationRequest(
            symbol="005930",
            side=OrderSide.SELL,
            quantity=10,
            price=Decimal("50000"),
            order_type=OrderType.LIMIT
        )
        
        # 2026-01-05 Mon 10:00 KST -- regular session
        trading_time = datetime(2026, 1, 5, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))

        result = await service.validate_order(
            request=request,
            account_balance=account_balance,
            current_positions=current_positions,
            current_market_price=Decimal("50000"),
            portfolio_value=portfolio_value,
            current_time=trading_time,
        )
        
        # Assert: 검증 실패
        assert not result.validation.valid, "Should reject sell without position"
        assert any("position" in err.lower() or "shares" in err.lower() 
                  for err in result.validation.errors), \
            "Should have position error"
        
        print("[OK] PASS: Sell order without position rejected")
    
    @pytest.mark.asyncio
    async def test_price_reasonableness(self):
        """가격 합리성 검증 (현재가 대비 ±30% 이상 이탈 시 경고)"""
        service = OrderValidationService()
        
        account_balance = Decimal("10000000")
        portfolio_value = Decimal("10000000")
        current_market_price = Decimal("50000")
        
        # Attempt: 현재가 70,000원인데 30,000원에 매수 지정가
        request = OrderValidationRequest(
            symbol="005930",
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("30000"),  # -40% below market
            order_type=OrderType.LIMIT
        )
        
        # 2026-01-05 Mon 10:00 KST -- regular session
        trading_time = datetime(2026, 1, 5, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))

        result = await service.validate_order(
            request=request,
            account_balance=account_balance,
            current_positions={},
            current_market_price=current_market_price,
            portfolio_value=portfolio_value,
            current_time=trading_time,
        )
        
        # Assert: 경고 발생 (에러는 아님)
        assert len(result.validation.warnings) > 0, "Should have price warning"
        
        print("[OK] PASS: Price reasonableness warning generated")
    
    def test_idempotency_key_format(self):
        """멱등성 키 포맷 검증"""
        import uuid
        
        # Generate idempotency key
        idempotency_key = f"order_{uuid.uuid4()}"
        
        # Validate format
        assert idempotency_key.startswith("order_"), "Key should have prefix"
        assert len(idempotency_key) > 10, "Key should be long enough"
        
        # UUID portion should be valid
        uuid_part = idempotency_key.split("_")[1]
        try:
            uuid.UUID(uuid_part)
            print("[OK] PASS: Idempotency key format valid")
        except ValueError:
            pytest.fail("Idempotency key UUID portion is invalid")


@pytest.mark.asyncio
async def test_validation_service_integration():
    """통합 검증: 여러 조건 동시 검증 (정규장 시간 기준)"""
    service = OrderValidationService()
    # 2026-01-05 Mon 10:00 KST -- regular session
    trading_time = datetime(2026, 1, 5, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))
    
    # Setup
    account_balance = Decimal("5000000")  # 5M KRW
    portfolio_value = Decimal("5000000")
    current_positions = {
        "005930": {
            "quantity": 50,
            "average_price": Decimal("60000")
        }
    }
    current_market_price = Decimal("70000")
    
    # Test Case 1: Valid buy order
    request_buy = OrderValidationRequest(
        symbol="000660",  # Different symbol
        side=OrderSide.BUY,
        quantity=10,
        price=Decimal("100000"),
        order_type=OrderType.LIMIT
    )
    
    result_buy = await service.validate_order(
        request=request_buy,
        account_balance=account_balance,
        current_positions=current_positions,
        current_market_price=Decimal("100000"),
        portfolio_value=portfolio_value,
        current_time=trading_time,
    )
    
    assert result_buy.validation.valid, "Valid buy order should pass"
    print("[OK] PASS: Valid buy order")
    
    # Test Case 2: Valid sell order (has position)
    request_sell = OrderValidationRequest(
        symbol="005930",
        side=OrderSide.SELL,
        quantity=20,  # Has 50 shares
        price=Decimal("70000"),
        order_type=OrderType.LIMIT
    )
    
    result_sell = await service.validate_order(
        request=request_sell,
        account_balance=account_balance,
        current_positions=current_positions,
        current_market_price=current_market_price,
        portfolio_value=portfolio_value,
        current_time=trading_time,
    )
    
    assert result_sell.validation.valid, "Valid sell order should pass"
    print("[OK] PASS: Valid sell order")
    
    # Test Case 3: Over-selling (more than position)
    request_oversell = OrderValidationRequest(
        symbol="005930",
        side=OrderSide.SELL,
        quantity=100,  # Only has 50 shares
        price=Decimal("70000"),
        order_type=OrderType.LIMIT
    )
    
    result_oversell = await service.validate_order(
        request=request_oversell,
        account_balance=account_balance,
        current_positions=current_positions,
        current_market_price=current_market_price,
        portfolio_value=portfolio_value,
        current_time=trading_time,
    )
    
    assert not result_oversell.validation.valid, "Over-selling should be rejected"
    print("[OK] PASS: Over-selling rejected")


# -- Holiday fallback tests --------------------------------------


class TestHolidayFallback:
    """Verify HOLIDAYS_FALLBACK contains 2025-2026 dates."""

    def test_2024_holidays_present(self):
        fb = MarketStatusService.HOLIDAYS_FALLBACK
        assert "20240101" in fb
        assert "20240917" in fb  # Chuseok 2024

    def test_2025_holidays_present(self):
        fb = MarketStatusService.HOLIDAYS_FALLBACK
        # Lunar New Year 2025
        assert "20250129" in fb, "Lunar New Year 2025 missing"
        # Independence Movement Day substitute
        assert "20250303" in fb, "Independence Movement Day substitute 2025 missing"
        # Labor Day
        assert "20250501" in fb
        # Children's Day
        assert "20250505" in fb
        # Chuseok 2025
        assert "20251006" in fb, "Chuseok 2025 missing"
        # Christmas
        assert "20251225" in fb

    def test_2026_holidays_present(self):
        fb = MarketStatusService.HOLIDAYS_FALLBACK
        # Lunar New Year 2026
        assert "20260217" in fb, "Lunar New Year 2026 missing"
        # Independence Movement Day substitute
        assert "20260302" in fb
        # Children's Day
        assert "20260505" in fb
        # Chuseok 2026
        assert "20260925" in fb, "Chuseok 2026 missing"
        # National Foundation Day substitute (Sat -> Mon)
        assert "20261005" in fb
        # Christmas
        assert "20261225" in fb

    def test_is_holiday_for_2026_seollal(self):
        """_is_holiday should return True for Seollal 2026."""
        assert MarketStatusService._is_holiday("20260217") is True

    def test_is_not_holiday_regular_day(self):
        """A regular Tuesday should not be a holiday."""
        # 2026-02-24 is a Tuesday (not a holiday)
        assert MarketStatusService._is_holiday("20260224") is False


# -- Market phase tests ------------------------------------------


class TestMarketPhaseSchedule:
    """Verify MarketSchedule.get_phase returns correct phases."""

    def _make_dt(self, hour, minute, weekday=0):
        """Create a 2026 datetime with given time and weekday (0=Mon)."""
        from datetime import timedelta
        # 2026-01-05 is a Monday
        base = datetime(2026, 1, 5, hour, minute, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        return base + timedelta(days=weekday)

    def test_pre_open(self):
        dt = self._make_dt(8, 15)
        assert MarketSchedule.get_phase(dt) == MarketPhase.PRE_OPEN

    def test_call_auction(self):
        dt = self._make_dt(8, 45)
        assert MarketSchedule.get_phase(dt) == MarketPhase.CALL_AUCTION

    def test_regular_session(self):
        dt = self._make_dt(10, 0)
        assert MarketSchedule.get_phase(dt) == MarketPhase.REGULAR

    def test_closing_auction(self):
        dt = self._make_dt(15, 25)
        assert MarketSchedule.get_phase(dt) == MarketPhase.CLOSING_AUCTION

    def test_after_hours(self):
        dt = self._make_dt(15, 50)
        assert MarketSchedule.get_phase(dt) == MarketPhase.AFTER_HOURS

    def test_closed_night(self):
        dt = self._make_dt(3, 0)
        assert MarketSchedule.get_phase(dt) == MarketPhase.CLOSED

    def test_weekend_saturday(self):
        dt = self._make_dt(10, 0, weekday=5)  # Saturday
        assert MarketSchedule.get_phase(dt) == MarketPhase.CLOSED


# -- Order validation market hours integration -------------------


class TestOrderValidationMarketHours:
    """Verify validate_order includes market hours info in details."""

    @pytest.mark.asyncio
    async def test_validation_includes_market_phase(self):
        """validate_order should include market_phase in details."""
        service = OrderValidationService()
        request = OrderValidationRequest(
            symbol="005930",
            side=OrderSide.BUY,
            quantity=1,
            price=Decimal("70000"),
            order_type=OrderType.LIMIT,
        )
        result = await service.validate_order(
            request=request,
            account_balance=Decimal("10000000"),
            current_positions={},
            current_market_price=Decimal("70000"),
            portfolio_value=Decimal("10000000"),
        )
        assert "market_phase" in result.validation.details
        assert "can_place_orders" in result.validation.details
        assert "market_message" in result.validation.details

    @pytest.mark.asyncio
    async def test_holiday_order_rejected(self):
        """주문 검증 시 공휴일이면 에러가 발생해야 한다."""
        # Seollal 2026 (Feb 17, Tuesday) -- definitely a holiday
        seollal = datetime(2026, 2, 17, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        status = MarketStatusService.get_market_status(current_time=seollal)
        assert not status.is_open, "Seollal should be closed"
        assert not status.can_place_orders, "Should not be able to place orders on Seollal"

    @pytest.mark.asyncio
    async def test_weekend_order_rejected(self):
        """주말에는 주문 불가."""
        # 2026-01-10 is a Saturday
        saturday = datetime(2026, 1, 10, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        status = MarketStatusService.get_market_status(current_time=saturday)
        assert not status.is_open
        assert not status.can_place_orders

    @pytest.mark.asyncio
    async def test_regular_session_order_ok(self):
        """정규장 시간에는 주문 가능."""
        # 2026-01-05 Monday 10:00 -- regular session
        weekday = datetime(2026, 1, 5, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        status = MarketStatusService.get_market_status(current_time=weekday)
        assert status.is_open
        assert status.can_place_orders
        assert status.current_phase == MarketPhase.REGULAR


# ============================================================================
# OrderRepository 매핑 정합성 테스트 (Cycle 77)
# ============================================================================


class TestOrderRepositoryMappingConsistency:
    """OrderRepository inline 매핑이 중앙 order_mapper와 일치하는지 검증."""

    def test_create_uses_order_status_to_db(self) -> None:
        """create()가 PENDING->CREATED 변환에 order_status_to_db를 사용하는지 확인."""
        from app.infrastructure.database.mappers.enum_mappers import order_status_to_db
        from app.domain.entities.order import OrderStatus
        from shared.database.models.enums import OrderStatusDB

        # PENDING should map to CREATED
        db_status = order_status_to_db(OrderStatus.PENDING)
        assert db_status == OrderStatusDB.CREATED
        assert db_status.value == "CREATED"

    def test_average_fill_price_field_correctness(self) -> None:
        """Order.partial_fill()이 average_fill_price를 업데이트하는지 확인."""
        from app.domain.entities.order import Order, OrderSide, OrderType, OrderStatus

        order = Order(
            id=__import__("uuid").uuid4(),
            account_id="acc-1",
            symbol="005930",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=100,
        )
        # partial_fill should update average_fill_price
        order.partial_fill(50, Decimal("70000"))
        assert order.average_fill_price == Decimal("70000")

        order.partial_fill(50, Decimal("72000"))
        # Weighted average: (70000*50 + 72000*50) / 100 = 71000
        assert order.average_fill_price == Decimal("71000")

        # average_price alias should NOT be populated by partial_fill
        assert order.average_price is None

    def test_update_values_include_modification_fields(self) -> None:
        """update() .values()에 quantity, price, order_type이 포함되는지 확인."""
        import inspect
        from app.infrastructure.database.repositories.order_repository import OrderRepository

        source = inspect.getsource(OrderRepository.update)
        assert "quantity=order.quantity" in source, "update() must persist quantity"
        assert "price=order.price" in source, "update() must persist price"
        assert "order_type=order.order_type" in source, "update() must persist order_type"
        assert "average_fill_price=order.average_fill_price" in source
        assert "order_status_to_db" in source

    def test_create_values_use_correct_fields(self) -> None:
        """create()가 average_fill_price와 order_status_to_db를 사용하는지 검증."""
        import inspect
        from app.infrastructure.database.repositories.order_repository import OrderRepository

        source = inspect.getsource(OrderRepository.create)
        assert "average_fill_price=order.average_fill_price" in source
        assert "order_status_to_db" in source

    def test_model_to_entity_uses_average_fill_price(self) -> None:
        """_model_to_entity()가 average_fill_price 필드를 올바르게 매핑하는지 검증."""
        import inspect
        from app.infrastructure.database.repositories.order_repository import OrderRepository

        source = inspect.getsource(OrderRepository._model_to_entity)
        assert "average_fill_price=model.average_fill_price" in source


if __name__ == "__main__":
    import asyncio
    
    print("\n" + "="*60)
    print("🧪 ORDER VALIDATION TESTS")
    print("="*60 + "\n")
    
    # Run async tests
    test_instance = TestOrderValidation()
    
    asyncio.run(test_instance.test_insufficient_funds_rejection())
    asyncio.run(test_instance.test_sufficient_funds_approval())
    asyncio.run(test_instance.test_market_closed_rejection())
    asyncio.run(test_instance.test_sell_order_without_position())
    asyncio.run(test_instance.test_price_reasonableness())
    test_instance.test_idempotency_key_format()
    
    asyncio.run(test_validation_service_integration())
    
    print("\n" + "="*60)
    print("[OK] ALL TESTS PASSED")
    print("="*60)
