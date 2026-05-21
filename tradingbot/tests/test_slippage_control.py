"""
Slippage Control Tests

슬리피지 제어 기능 검증 테스트 스위트
"""

import pytest
from datetime import datetime
from tradingbot.app.services.slippage_control import (
    OrderType,
    SlippageAction,
    OrderSide,
    OrderRequest,
    OrderExecution,
    SlippageEvent,
    SlippageCalculator,
    SlippageController,
    AdaptiveSlippageController,
    create_slippage_controller,
)


# ============================================
# Test Suite: SlippageCalculator
# ============================================

class TestSlippageCalculator:
    """SlippageCalculator 테스트"""
    
    def test_buy_order_positive_slippage(self):
        """BUY 주문 - 불리한 슬리피지 (높게 샀음)"""
        expected = 100.0
        executed = 101.0  # 1원 높게 샀음
        
        slippage_amount, slippage_pct = SlippageCalculator.calculate_slippage(
            expected_price=expected,
            executed_price=executed,
            side=OrderSide.BUY,
        )
        
        assert slippage_amount == 1.0
        assert abs(slippage_pct - 1.0) < 0.01  # 1%
        assert not SlippageCalculator.is_favorable_slippage(slippage_amount)
    
    def test_buy_order_negative_slippage(self):
        """BUY 주문 - 유리한 슬리피지 (낮게 샀음)"""
        expected = 100.0
        executed = 99.0  # 1원 낮게 샀음
        
        slippage_amount, slippage_pct = SlippageCalculator.calculate_slippage(
            expected_price=expected,
            executed_price=executed,
            side=OrderSide.BUY,
        )
        
        assert slippage_amount == -1.0
        assert abs(slippage_pct - (-1.0)) < 0.01  # -1%
        assert SlippageCalculator.is_favorable_slippage(slippage_amount)
    
    def test_sell_order_positive_slippage(self):
        """SELL 주문 - 불리한 슬리피지 (낮게 팔았음)"""
        expected = 100.0
        executed = 99.0  # 1원 낮게 팔았음
        
        slippage_amount, slippage_pct = SlippageCalculator.calculate_slippage(
            expected_price=expected,
            executed_price=executed,
            side=OrderSide.SELL,
        )
        
        assert slippage_amount == 1.0
        assert abs(slippage_pct - 1.0) < 0.01  # 1%
        assert not SlippageCalculator.is_favorable_slippage(slippage_amount)
    
    def test_sell_order_negative_slippage(self):
        """SELL 주문 - 유리한 슬리피지 (높게 팔았음)"""
        expected = 100.0
        executed = 101.0  # 1원 높게 팔았음
        
        slippage_amount, slippage_pct = SlippageCalculator.calculate_slippage(
            expected_price=expected,
            executed_price=executed,
            side=OrderSide.SELL,
        )
        
        assert slippage_amount == -1.0
        assert abs(slippage_pct - (-1.0)) < 0.01  # -1%
        assert SlippageCalculator.is_favorable_slippage(slippage_amount)
    
    def test_zero_slippage(self):
        """슬리피지 없음"""
        expected = 100.0
        executed = 100.0
        
        slippage_amount, slippage_pct = SlippageCalculator.calculate_slippage(
            expected_price=expected,
            executed_price=executed,
            side=OrderSide.BUY,
        )
        
        assert slippage_amount == 0.0
        assert slippage_pct == 0.0


# ============================================
# Test Suite: SlippageController - Basic
# ============================================

class TestSlippageController:
    """SlippageController 기본 테스트"""
    
    def test_limit_order_always_approved(self):
        """지정가 주문은 항상 승인"""
        controller = SlippageController(max_slippage_pct=0.5)
        
        order = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.LIMIT,
            expected_price=100.0,
            limit_price=100.0,
        )
        
        approved, modified_order, reason = controller.check_order(
            order=order,
            current_market_price=110.0,  # 시장가는 높음
        )
        
        assert approved
        assert modified_order == order
        assert reason is None
    
    def test_favorable_slippage_approved(self):
        """유리한 슬리피지는 승인"""
        controller = SlippageController(max_slippage_pct=0.5)
        
        order = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
            expected_price=100.0,
        )
        
        # 예상보다 낮은 가격 (유리함)
        approved, modified_order, reason = controller.check_order(
            order=order,
            current_market_price=99.0,
        )
        
        assert approved
        assert modified_order == order
        assert reason is None
    
    def test_within_threshold_approved(self):
        """임계값 이내면 승인"""
        controller = SlippageController(max_slippage_pct=1.0)
        
        order = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
            expected_price=100.0,
        )
        
        # 0.5% 슬리피지 (임계값 1.0% 이내)
        approved, modified_order, reason = controller.check_order(
            order=order,
            current_market_price=100.5,
        )
        
        assert approved
        assert modified_order == order
        assert reason is None
    
    def test_exceed_threshold_cancel(self):
        """임계값 초과 - 취소"""
        controller = SlippageController(
            max_slippage_pct=0.5,
            action=SlippageAction.CANCEL,
        )
        
        order = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
            expected_price=100.0,
        )
        
        # 2% 슬리피지 (임계값 0.5% 초과)
        approved, modified_order, reason = controller.check_order(
            order=order,
            current_market_price=102.0,
        )
        
        assert not approved
        assert modified_order is None
        assert "exceeds threshold" in reason
    
    def test_exceed_threshold_convert_to_limit(self):
        """임계값 초과 - 지정가로 전환"""
        controller = SlippageController(
            max_slippage_pct=0.5,
            action=SlippageAction.CONVERT_TO_LIMIT,
        )
        
        order = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
            expected_price=100.0,
        )
        
        # 2% 슬리피지 (임계값 0.5% 초과)
        approved, modified_order, reason = controller.check_order(
            order=order,
            current_market_price=102.0,
        )
        
        assert approved
        assert modified_order is not None
        assert modified_order.order_type == OrderType.LIMIT
        assert modified_order.limit_price == 100.0  # 예상 가격으로 지정가 설정
        assert reason is None
    
    def test_exceed_threshold_allow_with_warning(self):
        """임계값 초과 - 경고와 함께 진행"""
        controller = SlippageController(
            max_slippage_pct=0.5,
            action=SlippageAction.ALLOW,
        )
        
        order = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
            expected_price=100.0,
        )
        
        # 2% 슬리피지 (임계값 0.5% 초과)
        approved, modified_order, reason = controller.check_order(
            order=order,
            current_market_price=102.0,
        )
        
        assert approved
        assert modified_order == order
        assert reason is not None
        assert "Warning" in reason


# ============================================
# Test Suite: SlippageController - Callback
# ============================================

class TestSlippageCallback:
    """슬리피지 콜백 테스트"""
    
    def test_callback_on_slippage_event(self):
        """슬리피지 이벤트 시 콜백 호출"""
        events = []
        
        def callback(event: SlippageEvent):
            events.append(event)
        
        controller = SlippageController(
            max_slippage_pct=0.5,
            action=SlippageAction.CANCEL,
            callback=callback,
        )
        
        order = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
            expected_price=100.0,
        )
        
        # 슬리피지 발생
        controller.check_order(order, current_market_price=102.0)
        
        assert len(events) == 1
        assert events[0].slippage_pct > 0
        assert events[0].action_taken == SlippageAction.CANCEL


# ============================================
# Test Suite: SlippageController - Statistics
# ============================================

class TestSlippageStatistics:
    """슬리피지 통계 테스트"""
    
    def test_record_execution(self):
        """체결 기록"""
        controller = SlippageController(max_slippage_pct=1.0)
        
        execution = OrderExecution(
            order_id="ORDER123",
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            filled_quantity=10,
            expected_price=100.0,
            executed_price=100.5,
            slippage_amount=0.5,
            slippage_pct=0.5,
        )
        
        controller.record_execution(execution)
        
        assert len(controller.recent_slippages) == 1
        assert controller.total_slippage_amount == 0.5
    
    def test_average_slippage(self):
        """평균 슬리피지 계산"""
        controller = SlippageController(max_slippage_pct=1.0)
        
        executions = [
            OrderExecution("1", "AAPL", OrderSide.BUY, 10, 10, 100.0, 100.5, 0.5, 0.5),
            OrderExecution("2", "AAPL", OrderSide.BUY, 10, 10, 100.0, 101.0, 1.0, 1.0),
            OrderExecution("3", "AAPL", OrderSide.BUY, 10, 10, 100.0, 100.2, 0.2, 0.2),
        ]
        
        for ex in executions:
            controller.record_execution(ex)
        
        avg = controller.get_average_slippage()
        
        assert avg is not None
        assert abs(avg - ((0.5 + 1.0 + 0.2) / 3)) < 0.01
    
    def test_get_statistics(self):
        """통계 조회"""
        controller = SlippageController(max_slippage_pct=0.5)
        
        # 여러 주문 체크
        orders = [
            OrderRequest("AAPL", OrderSide.BUY, 10, OrderType.MARKET, 100.0),
            OrderRequest("GOOGL", OrderSide.BUY, 10, OrderType.MARKET, 200.0),
            OrderRequest("MSFT", OrderSide.SELL, 10, OrderType.MARKET, 150.0),
        ]
        
        market_prices = [100.3, 202.0, 148.0]
        
        for order, price in zip(orders, market_prices):
            controller.check_order(order, price)
        
        stats = controller.get_statistics()
        
        assert stats["total_orders"] == 3
        assert stats["max_slippage_threshold"] == 0.5
        assert stats["action"] == SlippageAction.CONVERT_TO_LIMIT.value


# ============================================
# Test Suite: AdaptiveSlippageController
# ============================================

class TestAdaptiveSlippageController:
    """적응형 슬리피지 제어기 테스트"""
    
    def test_threshold_adjustment_high_volatility(self):
        """높은 변동성 - 임계값 상향"""
        controller = AdaptiveSlippageController(
            base_max_slippage_pct=0.5,
            adaptation_period=10,
        )
        
        # 변동성 높은 슬리피지 기록
        for i in range(20):
            slippage = 1.0 if i % 2 == 0 else -0.5
            controller.recent_slippages.append(slippage)
        
        # 임계값 조정
        controller._adjust_threshold()
        
        # 기본값보다 높아야 함
        assert controller.max_slippage_pct > controller.base_max_slippage_pct
    
    def test_threshold_adjustment_low_volatility(self):
        """낮은 변동성 - 임계값 하향"""
        controller = AdaptiveSlippageController(
            base_max_slippage_pct=0.5,
            adaptation_period=10,
        )
        
        # 변동성 낮은 슬리피지 기록 (거의 일정)
        for i in range(20):
            controller.recent_slippages.append(0.1)
        
        # 임계값 조정
        controller._adjust_threshold()
        
        # 기본값보다 낮아야 함
        assert controller.max_slippage_pct < controller.base_max_slippage_pct


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_trading_scenario(self):
        """실제 거래 시나리오"""
        events = []
        
        def callback(event: SlippageEvent):
            events.append(event)
        
        controller = SlippageController(
            max_slippage_pct=0.3,
            action=SlippageAction.CONVERT_TO_LIMIT,
            callback=callback,
        )
        
        # 시나리오: 10개 주문 중 일부는 슬리피지 초과
        orders_and_prices = [
            (OrderRequest("AAPL", OrderSide.BUY, 10, OrderType.MARKET, 100.0), 100.1),  # OK
            (OrderRequest("AAPL", OrderSide.BUY, 10, OrderType.MARKET, 100.0), 100.5),  # 슬리피지 초과
            (OrderRequest("GOOGL", OrderSide.SELL, 5, OrderType.MARKET, 200.0), 199.5),  # OK
            (OrderRequest("GOOGL", OrderSide.SELL, 5, OrderType.MARKET, 200.0), 198.0),  # 슬리피지 초과
            (OrderRequest("MSFT", OrderSide.BUY, 20, OrderType.LIMIT, 150.0), 160.0),   # 지정가 (항상 OK)
        ]
        
        approved_count = 0
        cancelled_count = 0
        converted_count = 0
        
        for order, market_price in orders_and_prices:
            approved, modified_order, reason = controller.check_order(order, market_price)
            
            if approved:
                approved_count += 1
                if modified_order and modified_order.order_type == OrderType.LIMIT and order.order_type == OrderType.MARKET:
                    converted_count += 1
            else:
                cancelled_count += 1
        
        assert approved_count == 5  # 모두 승인 (일부는 지정가로 전환)
        assert converted_count == 2  # 2개가 지정가로 전환
        assert len(events) == 2  # 2개의 슬리피지 이벤트
    
    def test_adaptive_behavior_over_time(self):
        """시간에 따른 적응형 동작"""
        controller = AdaptiveSlippageController(
            base_max_slippage_pct=0.5,
            adaptation_period=20,
        )
        
        # 초기에는 기본 임계값
        initial_threshold = controller.max_slippage_pct
        
        # 높은 슬리피지 환경 시뮬레이션
        for i in range(30):
            order = OrderRequest("AAPL", OrderSide.BUY, 10, OrderType.MARKET, 100.0)
            
            # 점점 높아지는 슬리피지
            market_price = 100.0 + (i * 0.1)
            
            controller.check_order(order, market_price)
            
            # 실제 체결 기록
            execution = OrderExecution(
                order_id=f"ORDER{i}",
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=10,
                filled_quantity=10,
                expected_price=100.0,
                executed_price=market_price,
                slippage_amount=market_price - 100.0,
                slippage_pct=((market_price - 100.0) / 100.0) * 100,
            )
            controller.record_execution(execution)
        
        # 임계값이 조정되었는지 확인
        # (높은 슬리피지 환경이므로 임계값이 상향되어야 함)
        final_threshold = controller.max_slippage_pct
        
        assert final_threshold >= initial_threshold


# ============================================
# Test Suite: Factory Function
# ============================================

class TestCreateSlippageController:
    """팩토리 함수 테스트"""
    
    def test_create_standard_controller(self):
        """표준 제어기 생성"""
        controller = create_slippage_controller(
            max_slippage_pct=0.5,
            action=SlippageAction.CANCEL,
            adaptive=False,
        )
        
        assert isinstance(controller, SlippageController)
        assert not isinstance(controller, AdaptiveSlippageController)
    
    def test_create_adaptive_controller(self):
        """적응형 제어기 생성"""
        controller = create_slippage_controller(
            max_slippage_pct=0.5,
            action=SlippageAction.CONVERT_TO_LIMIT,
            adaptive=True,
        )
        
        assert isinstance(controller, AdaptiveSlippageController)


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_zero_expected_price(self):
        """예상 가격이 0인 경우"""
        slippage_amount, slippage_pct = SlippageCalculator.calculate_slippage(
            expected_price=0.0,
            executed_price=100.0,
            side=OrderSide.BUY,
        )
        
        assert slippage_amount == 0.0
        assert slippage_pct == 0.0
    
    def test_very_large_slippage(self):
        """매우 큰 슬리피지"""
        controller = SlippageController(
            max_slippage_pct=0.5,
            action=SlippageAction.CANCEL,
        )
        
        order = OrderRequest("AAPL", OrderSide.BUY, 10, OrderType.MARKET, 100.0)
        
        # 50% 슬리피지
        approved, modified_order, reason = controller.check_order(order, 150.0)
        
        assert not approved
        assert "exceeds threshold" in reason


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
