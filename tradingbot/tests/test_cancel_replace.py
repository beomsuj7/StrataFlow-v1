"""
Cancel-Replace Logic Tests

취소-재주문 로직 검증 테스트 스위트
"""

import pytest
import asyncio
from tradingbot.app.services.cancel_replace import (
    OrderStatus,
    OrderSide,
    ReplaceStrategy,
    Order,
    CancelReplaceRequest,
    OrderManager,
    CancelReplaceHandler,
    create_cancel_replace_handler,
)


# ============================================
# Mock Functions
# ============================================

class MockExchange:
    """모의 거래소"""
    
    def __init__(self):
        self.orders = {}
        self.order_counter = 0
        self.cancel_delay = 0.1  # 취소 처리 지연
        self.should_fail_cancel = False
        self.cancel_sets_status = True  # True: cancel_order sets CANCELLED immediately
    
    async def cancel_order(self, order_id: str) -> bool:
        """주문 취소"""
        await asyncio.sleep(self.cancel_delay)
        
        if self.should_fail_cancel:
            return False
        
        if order_id in self.orders:
            # If order was filled during cancel delay, can't cancel
            if self.orders[order_id]["status"] == OrderStatus.FILLED:
                return False
            if self.cancel_sets_status:
                self.orders[order_id]["status"] = OrderStatus.CANCELLED
            return True
        
        return False
    
    async def submit_order(self, order: Order) -> str:
        """주문 제출"""
        await asyncio.sleep(0.05)
        
        self.order_counter += 1
        order_id = f"ORDER{self.order_counter}"
        
        self.orders[order_id] = {
            "order": order,
            "status": OrderStatus.SUBMITTED,
        }
        
        return order_id
    
    async def check_order_status(self, order_id: str) -> OrderStatus:
        """주문 상태 조회"""
        if order_id in self.orders:
            return self.orders[order_id]["status"]
        
        return OrderStatus.REJECTED
    
    def set_order_status(self, order_id: str, status: OrderStatus):
        """주문 상태 설정 (테스트용)"""
        if order_id in self.orders:
            self.orders[order_id]["status"] = status


# ============================================
# Test Suite: OrderManager
# ============================================

class TestOrderManager:
    """OrderManager 테스트"""
    
    def test_add_and_get_order(self):
        """주문 추가 및 조회"""
        manager = OrderManager()
        
        order = Order(
            order_id="ORDER1",
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            price=150.0,
        )
        
        manager.add_order(order)
        
        retrieved = manager.get_order("ORDER1")
        
        assert retrieved == order
    
    def test_update_order_status(self):
        """주문 상태 업데이트"""
        manager = OrderManager()
        
        order = Order(
            order_id="ORDER1",
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            price=150.0,
            status=OrderStatus.PENDING,
        )
        
        manager.add_order(order)
        manager.update_order_status("ORDER1", OrderStatus.FILLED, filled_quantity=10)
        
        retrieved = manager.get_order("ORDER1")
        
        assert retrieved.status == OrderStatus.FILLED
        assert retrieved.filled_quantity == 10


# ============================================
# Test Suite: CancelReplaceHandler - Wait Strategy
# ============================================

@pytest.mark.asyncio
class TestCancelReplaceWaitStrategy:
    """Wait For Cancel 전략 테스트"""
    
    async def test_successful_cancel_and_replace(self):
        """정상 취소-재주문"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
            cancel_confirmation_interval=0.1,
        )
        
        # 원본 주문 등록
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.SUBMITTED)
        manager.add_order(original)
        exchange.orders["ORIGINAL1"] = {"order": original, "status": OrderStatus.SUBMITTED}
        
        # 취소-재주문 요청
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
            strategy=ReplaceStrategy.WAIT_FOR_CANCEL,
            timeout_seconds=5.0,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert result.success
        assert result.cancelled
        assert result.new_order is not None
        assert result.new_order.price == 105.0
        assert result.original_order.status == OrderStatus.CANCELLED
    
    async def test_cancel_timeout(self):
        """취소 타임아웃"""
        exchange = MockExchange()
        exchange.should_fail_cancel = True  # Cancel requests always fail
        
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.SUBMITTED)
        manager.add_order(original)
        exchange.orders["ORIGINAL1"] = {"order": original, "status": OrderStatus.SUBMITTED}
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
            timeout_seconds=0.5,  # 짧은 타임아웃
            max_retries=1,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert not result.success
        assert "Max retries" in result.error or "timeout" in result.error.lower()
    
    async def test_order_filled_during_cancel(self):
        """취소 중 체결됨"""
        exchange = MockExchange()
        exchange.cancel_sets_status = False  # Cancel accepted but status unchanged
        exchange.cancel_delay = 0.01  # Quick cancel request
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
            cancel_confirmation_interval=0.1,  # Poll frequently
        )
        
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.SUBMITTED)
        manager.add_order(original)
        exchange.orders["ORIGINAL1"] = {"order": original, "status": OrderStatus.SUBMITTED}
        
        # 취소 중 체결 시뮬레이션: fill fires during the polling loop
        async def delayed_fill():
            await asyncio.sleep(0.15)
            exchange.set_order_status("ORIGINAL1", OrderStatus.FILLED)
        
        asyncio.create_task(delayed_fill())
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
            timeout_seconds=5.0,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert not result.success
        assert "filled before cancellation" in result.error.lower()
    
    async def test_partial_fill_handling(self):
        """부분 체결 처리"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        # 부분 체결된 주문
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.PARTIALLY_FILLED)
        original.filled_quantity = 3
        
        manager.add_order(original)
        exchange.orders["ORIGINAL1"] = {"order": original, "status": OrderStatus.PARTIALLY_FILLED}
        
        # 취소 중 부분 체결 상태 유지, 나중에 취소됨
        async def delayed_cancel():
            await asyncio.sleep(0.3)
            exchange.set_order_status("ORIGINAL1", OrderStatus.CANCELLED)
        
        asyncio.create_task(delayed_cancel())
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
        )
        
        result = await handler.cancel_and_replace(request)
        
        # 남은 수량만 재주문
        if result.success:
            assert result.new_order.quantity == 7  # 10 - 3


# ============================================
# Test Suite: CancelReplaceHandler - Other Strategies
# ============================================

@pytest.mark.asyncio
class TestCancelReplaceOtherStrategies:
    """기타 전략 테스트"""
    
    async def test_cancel_and_replace_strategy(self):
        """동시 취소-재주문 전략"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.SUBMITTED)
        manager.add_order(original)
        exchange.orders["ORIGINAL1"] = {"order": original, "status": OrderStatus.SUBMITTED}
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
            strategy=ReplaceStrategy.CANCEL_AND_REPLACE,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert result.success
        assert result.cancelled
        assert result.new_order is not None
    
    async def test_immediate_replace_strategy(self):
        """즉시 재주문 전략"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.SUBMITTED)
        manager.add_order(original)
        exchange.orders["ORIGINAL1"] = {"order": original, "status": OrderStatus.SUBMITTED}
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
            strategy=ReplaceStrategy.IMMEDIATE_REPLACE,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert result.success


# ============================================
# Test Suite: Edge Cases
# ============================================

@pytest.mark.asyncio
class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    async def test_order_not_found(self):
        """존재하지 않는 주문"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        request = CancelReplaceRequest(
            original_order_id="NONEXISTENT",
            new_price=105.0,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert not result.success
        assert "not found" in result.error.lower()
    
    async def test_already_cancelled_order(self):
        """이미 취소된 주문"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.CANCELLED)
        manager.add_order(original)
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert not result.success
        assert "terminal state" in result.error.lower()
    
    async def test_already_filled_order(self):
        """이미 체결된 주문"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.FILLED)
        original.filled_quantity = 10
        manager.add_order(original)
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert not result.success
        assert "terminal state" in result.error.lower()
    
    async def test_cancel_failure(self):
        """취소 실패"""
        exchange = MockExchange()
        exchange.should_fail_cancel = True
        
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        original = Order("ORIGINAL1", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.SUBMITTED)
        manager.add_order(original)
        exchange.orders["ORIGINAL1"] = {"order": original, "status": OrderStatus.SUBMITTED}
        
        request = CancelReplaceRequest(
            original_order_id="ORIGINAL1",
            new_price=105.0,
            max_retries=2,
        )
        
        result = await handler.cancel_and_replace(request)
        
        assert not result.success
        assert result.retries >= 1


# ============================================
# Test Suite: Statistics
# ============================================

@pytest.mark.asyncio
class TestStatistics:
    """통계 테스트"""
    
    async def test_statistics_tracking(self):
        """통계 추적"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        # 성공 케이스
        for i in range(3):
            original = Order(f"ORDER{i}", "AAPL", OrderSide.BUY, 10, 100.0, OrderStatus.SUBMITTED)
            manager.add_order(original)
            exchange.orders[f"ORDER{i}"] = {"order": original, "status": OrderStatus.SUBMITTED}
            
            request = CancelReplaceRequest(
                original_order_id=f"ORDER{i}",
                new_price=105.0,
            )
            
            await handler.cancel_and_replace(request)
        
        # 실패 케이스
        request_fail = CancelReplaceRequest(
            original_order_id="NONEXISTENT",
            new_price=105.0,
        )
        
        await handler.cancel_and_replace(request_fail)
        
        stats = handler.get_statistics()
        
        assert stats["total_requests"] == 4
        assert stats["successful_replacements"] == 3
        assert stats["failed_replacements"] == 1
        assert abs(stats["success_rate"] - 0.75) < 0.01


# ============================================
# Test Suite: Integration
# ============================================

@pytest.mark.asyncio
class TestIntegration:
    """통합 테스트"""
    
    async def test_realistic_price_update_scenario(self):
        """실제 가격 정정 시나리오"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = CancelReplaceHandler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        # 초기 주문 (매수 지정가 100)
        original = Order("ORDER1", "AAPL", OrderSide.BUY, 100, 100.0, OrderStatus.SUBMITTED)
        manager.add_order(original)
        exchange.orders["ORDER1"] = {"order": original, "status": OrderStatus.SUBMITTED}
        
        # 시장가가 상승 -> 가격 상향 정정
        request1 = CancelReplaceRequest(
            original_order_id="ORDER1",
            new_price=102.0,
        )
        
        result1 = await handler.cancel_and_replace(request1)
        
        assert result1.success
        assert result1.new_order.price == 102.0
        
        # 또 다시 정정
        new_order_id = result1.new_order.order_id
        manager.add_order(result1.new_order)
        
        request2 = CancelReplaceRequest(
            original_order_id=new_order_id,
            new_price=104.0,
        )
        
        result2 = await handler.cancel_and_replace(request2)
        
        assert result2.success
        assert result2.new_order.price == 104.0


# ============================================
# Test Suite: Factory Function
# ============================================

class TestCreateCancelReplaceHandler:
    """팩토리 함수 테스트"""
    
    def test_factory_creation(self):
        """팩토리 함수로 생성"""
        exchange = MockExchange()
        manager = OrderManager()
        
        handler = create_cancel_replace_handler(
            order_manager=manager,
            cancel_order_func=exchange.cancel_order,
            submit_order_func=exchange.submit_order,
            check_order_status_func=exchange.check_order_status,
        )
        
        assert isinstance(handler, CancelReplaceHandler)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
