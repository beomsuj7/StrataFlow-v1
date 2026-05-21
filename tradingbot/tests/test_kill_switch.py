"""
Daily Loss Limit (Kill Switch) Tests

Kill Switch 로직 검증 테스트 스위트
"""

import pytest
from datetime import datetime, date, timedelta
from tradingbot.app.services.kill_switch import (
    KillSwitchStatus,
    DailyPnL,
    KillSwitchConfig,
    KillSwitchEvent,
    KillSwitchManager,
    AsyncKillSwitchManager,
    create_kill_switch_manager,
)


# ============================================
# Mock Functions
# ============================================

class MockBotController:
    """모의 봇 컨트롤러"""
    
    def __init__(self):
        self.positions_closed = 0
        self.orders_cancelled = 0
        self.shutdown_called = False
        self.alert_sent = False
        self.alert_message = ""
    
    def close_all_positions(self) -> int:
        """모든 포지션 청산"""
        self.positions_closed = 3
        return self.positions_closed
    
    def cancel_all_orders(self) -> int:
        """모든 주문 취소"""
        self.orders_cancelled = 5
        return self.orders_cancelled
    
    def shutdown_bot(self):
        """봇 종료"""
        self.shutdown_called = True
    
    def send_alert(self, title: str, message: str):
        """알림 발송"""
        self.alert_sent = True
        self.alert_message = message


# ============================================
# Test Suite: DailyPnL
# ============================================

class TestDailyPnL:
    """DailyPnL 테스트"""
    
    def test_update_total(self):
        """총 손익 계산"""
        pnl = DailyPnL(
            date=date.today(),
            realized_pnl=100.0,
            unrealized_pnl=50.0,
        )
        
        pnl.update_total()
        
        assert pnl.total_pnl == 150.0


# ============================================
# Test Suite: KillSwitchManager - Basic Operations
# ============================================

class TestBasicOperations:
    """기본 동작 테스트"""
    
    def test_initialization(self):
        """초기화"""
        config = KillSwitchConfig(
            daily_loss_limit=500.0,
        )
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
        )
        
        assert manager.status == KillSwitchStatus.ACTIVE
        assert manager.is_trading_allowed()
    
    def test_loss_limit_absolute(self):
        """절대값 손실 한도"""
        config = KillSwitchConfig(
            daily_loss_limit=500.0,
        )
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
        )
        
        assert manager.get_loss_limit() == 500.0
    
    def test_loss_limit_percentage(self):
        """비율 손실 한도"""
        config = KillSwitchConfig(
            daily_loss_limit=0.0,
            daily_loss_limit_percentage=5.0,  # 5%
        )
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
        )
        
        assert manager.get_loss_limit() == 500.0  # 10000 * 5%


# ============================================
# Test Suite: KillSwitchManager - PnL Tracking
# ============================================

class TestPnLTracking:
    """손익 추적 테스트"""
    
    def test_update_realized_pnl(self):
        """실현 손익 업데이트"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        manager.update_realized_pnl(100.0)
        manager.update_realized_pnl(-50.0)
        
        today_pnl = manager.get_daily_pnl()
        
        assert today_pnl.realized_pnl == 50.0
        assert today_pnl.total_pnl == 50.0
    
    def test_update_unrealized_pnl(self):
        """미실현 손익 업데이트"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        manager.update_unrealized_pnl(-100.0)
        
        today_pnl = manager.get_daily_pnl()
        
        assert today_pnl.unrealized_pnl == -100.0
        assert today_pnl.total_pnl == -100.0
    
    def test_combined_pnl(self):
        """실현 + 미실현 손익"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        manager.update_realized_pnl(50.0)
        manager.update_unrealized_pnl(-30.0)
        
        today_pnl = manager.get_daily_pnl()
        
        assert today_pnl.total_pnl == 20.0


# ============================================
# Test Suite: KillSwitchManager - Kill Switch Trigger
# ============================================

class TestKillSwitchTrigger:
    """Kill Switch 발동 테스트"""
    
    def test_trigger_on_loss_limit(self):
        """손실 한도 도달 시 발동"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        controller = MockBotController()
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
            close_all_positions_func=controller.close_all_positions,
            cancel_all_orders_func=controller.cancel_all_orders,
            shutdown_bot_func=controller.shutdown_bot,
            alert_func=controller.send_alert,
        )
        
        # 손실 한도 초과
        manager.update_realized_pnl(-600.0)
        
        # Kill Switch 발동 후 냉각 기간 상태로 전환
        assert manager.status == KillSwitchStatus.COOLDOWN
        assert not manager.is_trading_allowed()
        assert controller.positions_closed == 3
        assert controller.orders_cancelled == 5
        assert controller.shutdown_called
        assert controller.alert_sent
    
    def test_no_trigger_below_limit(self):
        """손실 한도 미만 시 정상 동작"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        manager.update_realized_pnl(-400.0)
        
        assert manager.status == KillSwitchStatus.ACTIVE
        assert manager.is_trading_allowed()
    
    def test_profit_does_not_trigger(self):
        """수익 시 발동 안 함"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        manager.update_realized_pnl(1000.0)
        
        assert manager.status == KillSwitchStatus.ACTIVE
        assert manager.is_trading_allowed()
    
    def test_disabled_kill_switch(self):
        """Kill Switch 비활성화"""
        config = KillSwitchConfig(
            daily_loss_limit=500.0,
            enable_kill_switch=False,
        )
        
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        # 손실 한도 초과해도 발동 안 함
        manager.update_realized_pnl(-1000.0)
        
        assert manager.status == KillSwitchStatus.ACTIVE
        assert manager.is_trading_allowed()


# ============================================
# Test Suite: KillSwitchManager - Date Rollover
# ============================================

class TestDateRollover:
    """날짜 변경 테스트"""
    
    def test_daily_pnl_reset(self):
        """날짜 변경 시 손익 리셋"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        # 날짜를 어제로 설정
        yesterday = date.today() - timedelta(days=1)
        manager.current_date = yesterday
        manager._initialize_daily_pnl()
        
        # 어제 PnL을 직접 설정 (update_realized_pnl은 _check_date_rollover를 호출하므로)
        yesterday_pnl_obj = manager.daily_pnl[yesterday]
        yesterday_pnl_obj.realized_pnl = -300.0
        yesterday_pnl_obj.update_total()
        
        # 어제의 PnL 확인
        assert yesterday_pnl_obj.total_pnl == -300.0
        
        # 날짜 체크 (오늘로 변경)
        manager._check_date_rollover()
        
        # 오늘의 PnL (새로 초기화됨)
        today_pnl = manager.get_daily_pnl()
        
        # 새로운 날의 손익은 0
        assert today_pnl.total_pnl == 0.0
        
        # current_date가 오늘로 업데이트됨
        assert manager.current_date == date.today()
        
        # 어제 PnL은 여전히 보존됨
        assert manager.get_daily_pnl(yesterday).total_pnl == -300.0
    
    def test_cooldown_reset_on_next_day(self):
        """냉각 기간 종료"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        controller = MockBotController()
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
            close_all_positions_func=controller.close_all_positions,
        )
        
        # Kill Switch 발동
        manager.update_realized_pnl(-600.0)
        
        assert manager.status == KillSwitchStatus.COOLDOWN
        
        # 날짜 강제 변경
        manager.current_date = date.today() - timedelta(days=1)
        
        # 날짜 체크
        manager._check_date_rollover()
        
        assert manager.status == KillSwitchStatus.ACTIVE


# ============================================
# Test Suite: KillSwitchManager - Statistics
# ============================================

class TestStatistics:
    """통계 테스트"""
    
    def test_remaining_loss_budget(self):
        """남은 손실 허용 금액"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        # 300 손실
        manager.update_realized_pnl(-300.0)
        
        remaining = manager.get_remaining_loss_budget()
        
        assert remaining == 200.0  # 500 - 300
    
    def test_statistics(self):
        """통계 정보"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        manager.update_realized_pnl(100.0)
        manager.update_unrealized_pnl(-50.0)
        
        stats = manager.get_statistics()
        
        assert stats["status"] == KillSwitchStatus.ACTIVE.value
        assert stats["trading_allowed"]
        assert stats["daily_realized_pnl"] == 100.0
        assert stats["daily_unrealized_pnl"] == -50.0
        assert stats["daily_total_pnl"] == 50.0
        assert stats["loss_limit"] == 500.0
        assert stats["remaining_loss_budget"] == 550.0


# ============================================
# Test Suite: KillSwitchEvent
# ============================================

class TestKillSwitchEvent:
    """Kill Switch 이벤트 테스트"""
    
    def test_event_recording(self):
        """이벤트 기록"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        controller = MockBotController()
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
            close_all_positions_func=controller.close_all_positions,
        )
        
        # Kill Switch 발동
        manager.update_realized_pnl(-600.0)
        
        assert len(manager.kill_switch_events) == 1
        
        event = manager.kill_switch_events[0]
        
        assert event.daily_loss == 600.0
        assert event.loss_limit == 500.0
        assert event.positions_closed == 3


# ============================================
# Test Suite: AsyncKillSwitchManager
# ============================================

@pytest.mark.asyncio
class TestAsyncKillSwitchManager:
    """비동기 Kill Switch 관리자 테스트"""
    
    async def test_async_trigger(self):
        """비동기 Kill Switch 발동"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        
        async def async_close_positions():
            return 2
        
        async def async_cancel_orders():
            return 4
        
        manager = AsyncKillSwitchManager(
            config=config,
            account_balance=10000.0,
            close_all_positions_func=async_close_positions,
            cancel_all_orders_func=async_cancel_orders,
        )
        
        # 손실 한도 초과
        manager.update_realized_pnl(-600.0)
        
        # 비동기 작업 완료 대기
        import asyncio
        await asyncio.sleep(0.1)
        
        # Kill Switch 발동 후 냉각 기간 상태로 전환
        assert manager.status == KillSwitchStatus.COOLDOWN


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_trading_day_scenario(self):
        """실제 거래일 시나리오"""
        config = KillSwitchConfig(
            daily_loss_limit=0.0,  # 비율 기반 사용
            daily_loss_limit_percentage=5.0,  # 5% 손실 한도
        )
        
        controller = MockBotController()
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,  # 계좌 $10,000
            close_all_positions_func=controller.close_all_positions,
            cancel_all_orders_func=controller.cancel_all_orders,
            shutdown_bot_func=controller.shutdown_bot,
            alert_func=controller.send_alert,
        )
        
        # 손실 한도: $10,000 * 5% = $500
        
        # 첫 거래: -$100 손실
        manager.update_realized_pnl(-100.0)
        assert manager.is_trading_allowed()
        
        # 두 번째 거래: -$150 손실
        manager.update_realized_pnl(-150.0)
        assert manager.is_trading_allowed()
        
        # 세 번째 거래: -$200 손실
        manager.update_realized_pnl(-200.0)
        assert manager.is_trading_allowed()
        
        # 누적 손실: -$450 (한도 미만)
        
        # 네 번째 거래: -$100 손실
        manager.update_realized_pnl(-100.0)
        
        # 누적 손실: -$550 (한도 초과!)
        assert not manager.is_trading_allowed()
        # Kill Switch 발동 후 냉각 기간 상태로 전환
        assert manager.status == KillSwitchStatus.COOLDOWN
        assert controller.shutdown_called
    
    def test_profit_recovery_scenario(self):
        """수익 회복 시나리오"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        # 초기 손실
        manager.update_realized_pnl(-400.0)
        
        # 미실현 손실 추가 (포지션 평가)
        manager.update_unrealized_pnl(-150.0)
        
        # 총 손실: -$550 -> Kill Switch 발동
        assert manager.status == KillSwitchStatus.COOLDOWN
        
        # 미실현 손익이 개선되어도 이미 발동된 상태는 유지
        manager.update_unrealized_pnl(50.0)
        
        assert manager.status == KillSwitchStatus.COOLDOWN


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_zero_loss_limit(self):
        """손실 한도 0"""
        config = KillSwitchConfig(daily_loss_limit=0.0)
        controller = MockBotController()
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
            close_all_positions_func=controller.close_all_positions,
        )
        
        # 약간의 손실도 즉시 발동
        manager.update_realized_pnl(-1.0)
        
        # Kill Switch 발동 후 냉각 기간 상태로 전환
        assert manager.status == KillSwitchStatus.COOLDOWN
    
    def test_no_callbacks(self):
        """콜백 함수 없음"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        
        manager = KillSwitchManager(
            config=config,
            account_balance=10000.0,
            # 콜백 함수 없음
        )
        
        # Kill Switch 발동해도 에러 없음
        manager.update_realized_pnl(-600.0)
        
        # Kill Switch 발동 후 냉각 기간 상태로 전환
        assert manager.status == KillSwitchStatus.COOLDOWN
    
    def test_exact_loss_limit(self):
        """정확히 손실 한도"""
        config = KillSwitchConfig(daily_loss_limit=500.0)
        manager = KillSwitchManager(config=config, account_balance=10000.0)
        
        # 정확히 -$500
        manager.update_realized_pnl(-500.0)
        
        # 한도와 같으면 발동 안 함
        assert manager.status == KillSwitchStatus.ACTIVE


# ============================================
# Test Suite: Factory Function
# ============================================

class TestFactoryFunction:
    """팩토리 함수 테스트"""
    
    def test_create_standard_manager(self):
        """표준 관리자 생성"""
        manager = create_kill_switch_manager(
            daily_loss_limit_percentage=5.0,
            account_balance=10000.0,
        )
        
        assert isinstance(manager, KillSwitchManager)
        assert not isinstance(manager, AsyncKillSwitchManager)
    
    def test_create_async_manager(self):
        """비동기 관리자 생성"""
        manager = create_kill_switch_manager(
            daily_loss_limit_percentage=5.0,
            account_balance=10000.0,
            async_mode=True,
        )
        
        assert isinstance(manager, AsyncKillSwitchManager)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
