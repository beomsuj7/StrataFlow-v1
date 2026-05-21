"""
Max Drawdown Protection Tests

최대 낙폭 보호 로직 검증 테스트 스위트
"""

import pytest
from datetime import datetime, timedelta
from tradingbot.app.services.mdd_protection import (
    ProtectionStatus,
    DrawdownConfig,
    DrawdownSnapshot,
    ProtectionEvent,
    DrawdownTracker,
    MaxDrawdownProtection,
    create_mdd_protection,
)


# ============================================
# Mock Functions
# ============================================

class MockPortfolioManager:
    """모의 포트폴리오 관리자"""
    
    def __init__(self):
        self.positions_closed = 0
        self.alert_sent = False
        self.alert_message = ""
    
    def close_all_positions(self) -> int:
        """모든 포지션 청산"""
        self.positions_closed = 3
        return self.positions_closed
    
    def send_alert(self, title: str, message: str):
        """알림 발송"""
        self.alert_sent = True
        self.alert_message = message


# ============================================
# Test Suite: DrawdownTracker
# ============================================

class TestDrawdownTracker:
    """DrawdownTracker 테스트"""
    
    def test_initialization(self):
        """초기화"""
        tracker = DrawdownTracker(initial_balance=10000.0)
        
        assert tracker.peak_balance == 10000.0
        assert tracker.current_balance == 10000.0
    
    def test_update_balance_profit(self):
        """잔고 업데이트 (수익)"""
        tracker = DrawdownTracker(initial_balance=10000.0)
        
        tracker.update_balance(11000.0, datetime.now())
        
        assert tracker.peak_balance == 11000.0
        assert tracker.current_balance == 11000.0
    
    def test_update_balance_loss(self):
        """잔고 업데이트 (손실)"""
        tracker = DrawdownTracker(initial_balance=10000.0)
        
        tracker.update_balance(9000.0, datetime.now())
        
        assert tracker.peak_balance == 10000.0  # 고점 유지
        assert tracker.trough_balance == 9000.0
        assert tracker.current_balance == 9000.0
    
    def test_calculate_current_drawdown(self):
        """현재 낙폭 계산"""
        tracker = DrawdownTracker(initial_balance=10000.0)
        
        tracker.update_balance(8000.0, datetime.now())
        
        dd = tracker.calculate_current_drawdown()
        
        # (10000 - 8000) / 10000 * 100 = 20%
        assert abs(dd - 20.0) < 0.01
    
    def test_calculate_max_drawdown(self):
        """최대 낙폭 계산"""
        tracker = DrawdownTracker(initial_balance=10000.0)
        
        # 하락
        tracker.update_balance(7000.0, datetime.now())
        
        # 약간 회복
        tracker.update_balance(8000.0, datetime.now())
        
        mdd = tracker.calculate_max_drawdown()
        
        # 고점 10000 -> 저점 7000 = 30%
        assert abs(mdd - 30.0) < 0.01
    
    def test_peak_reset_on_new_high(self):
        """고점 갱신 시 저점 리셋"""
        tracker = DrawdownTracker(initial_balance=10000.0)
        
        # 하락
        tracker.update_balance(8000.0, datetime.now())
        
        # 신고점
        tracker.update_balance(12000.0, datetime.now())
        
        assert tracker.peak_balance == 12000.0
        assert tracker.trough_balance == 12000.0  # 저점도 리셋


# ============================================
# Test Suite: MaxDrawdownProtection - Basic
# ============================================

class TestMaxDrawdownProtectionBasic:
    """MaxDrawdownProtection 기본 테스트"""
    
    def test_initialization(self):
        """초기화"""
        config = DrawdownConfig(mdd_threshold_percentage=20.0)
        protection = MaxDrawdownProtection(
            config=config,
            initial_balance=10000.0,
        )
        
        assert protection.status == ProtectionStatus.NORMAL
        assert protection.is_trading_allowed()
    
    def test_normal_operation(self):
        """정상 동작"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(mdd_threshold_percentage=20.0),
            initial_balance=10000.0,
        )
        
        # 10% 하락 (임계값 미만)
        protection.update(9000.0)
        
        assert protection.status == ProtectionStatus.NORMAL
        assert protection.is_trading_allowed()


# ============================================
# Test Suite: MaxDrawdownProtection - Warning
# ============================================

class TestWarningState:
    """경고 상태 테스트"""
    
    def test_warning_trigger(self):
        """경고 발동"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                mdd_threshold_percentage=20.0,
                warning_threshold_percentage=15.0,
            ),
            initial_balance=10000.0,
        )
        
        # 16% 하락 (경고 수준)
        protection.update(8400.0)
        
        assert protection.status == ProtectionStatus.WARNING
        assert protection.is_trading_allowed()  # 여전히 거래 가능
    
    def test_warning_recovery(self):
        """경고에서 회복"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                warning_threshold_percentage=15.0,
            ),
            initial_balance=10000.0,
        )
        
        # 경고 수준
        protection.update(8400.0)
        assert protection.status == ProtectionStatus.WARNING
        
        # 회복
        protection.update(8600.0)  # 14% 하락
        assert protection.status == ProtectionStatus.NORMAL


# ============================================
# Test Suite: MaxDrawdownProtection - Protection Activation
# ============================================

class TestProtectionActivation:
    """보호 모드 활성화 테스트"""
    
    def test_protection_activation(self):
        """보호 모드 활성화"""
        manager = MockPortfolioManager()
        
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(mdd_threshold_percentage=20.0),
            initial_balance=10000.0,
            close_all_positions_func=manager.close_all_positions,
            alert_func=manager.send_alert,
        )
        
        # 25% 하락 (임계값 초과)
        protection.update(7500.0)
        
        assert protection.status == ProtectionStatus.PROTECTED
        assert not protection.is_trading_allowed()
        assert manager.positions_closed == 3
        assert manager.alert_sent
    
    def test_protection_event_recording(self):
        """보호 이벤트 기록"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(mdd_threshold_percentage=20.0),
            initial_balance=10000.0,
        )
        
        # 보호 발동
        protection.update(7500.0)
        
        assert len(protection.events) == 1
        
        event = protection.events[0]
        
        assert event.event_type == "protection_activated"
        assert event.peak_balance == 10000.0
        assert event.current_balance == 7500.0


# ============================================
# Test Suite: MaxDrawdownProtection - Recovery
# ============================================

class TestRecovery:
    """회복 테스트"""
    
    def test_cooldown_period(self):
        """냉각 기간"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                mdd_threshold_percentage=20.0,
                cooldown_days=7,
            ),
            initial_balance=10000.0,
        )
        
        # 보호 발동
        start_time = datetime.now()
        protection.update(7500.0, start_time)
        
        # 즉시 회복 시도 (냉각 기간 중)
        protection.update(9500.0, start_time + timedelta(days=3))
        
        # 여전히 보호 모드
        assert protection.status == ProtectionStatus.PROTECTED
    
    def test_recovery_after_cooldown(self):
        """냉각 기간 후 회복"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                mdd_threshold_percentage=20.0,
                recovery_percentage=10.0,
                cooldown_days=7,
            ),
            initial_balance=10000.0,
        )
        
        # 보호 발동
        start_time = datetime.now()
        protection.update(7500.0, start_time)
        
        assert protection.status == ProtectionStatus.PROTECTED
        
        # 냉각 기간 후 + 회복 (90% 이상)
        protection.update(9500.0, start_time + timedelta(days=8))
        
        # 정상 복귀
        assert protection.status == ProtectionStatus.NORMAL
        assert protection.is_trading_allowed()
    
    def test_insufficient_recovery(self):
        """불충분한 회복"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                mdd_threshold_percentage=20.0,
                recovery_percentage=10.0,
                cooldown_days=7,
            ),
            initial_balance=10000.0,
        )
        
        # 보호 발동
        start_time = datetime.now()
        protection.update(7500.0, start_time)
        
        # 냉각 기간 후 + 불충분한 회복 (85%)
        protection.update(8500.0, start_time + timedelta(days=8))
        
        # 여전히 보호 모드
        assert protection.status == ProtectionStatus.PROTECTED


# ============================================
# Test Suite: Statistics
# ============================================

class TestStatistics:
    """통계 테스트"""
    
    def test_get_snapshot(self):
        """스냅샷 조회"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(),
            initial_balance=10000.0,
        )
        
        protection.update(8000.0)
        
        snapshot = protection.get_snapshot()
        
        assert snapshot.peak_balance == 10000.0
        assert snapshot.current_balance == 8000.0
        assert abs(snapshot.current_drawdown - 20.0) < 0.01
    
    def test_get_statistics(self):
        """통계 조회"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(),
            initial_balance=10000.0,
        )
        
        # 14% drawdown: below both warning (15%) and mdd (20%) thresholds -> NORMAL
        protection.update(8600.0)
        
        stats = protection.get_statistics()
        
        assert stats["status"] == ProtectionStatus.NORMAL.value
        assert stats["trading_allowed"]
        assert abs(stats["current_drawdown"] - 14.0) < 0.01


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_drawdown_scenario(self):
        """실제 낙폭 시나리오"""
        manager = MockPortfolioManager()
        
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                mdd_threshold_percentage=20.0,
                warning_threshold_percentage=15.0,
                recovery_percentage=10.0,
                cooldown_days=7,
            ),
            initial_balance=100000.0,
            close_all_positions_func=manager.close_all_positions,
            alert_func=manager.send_alert,
        )
        
        base_time = datetime.now()
        
        # Day 1: 정상
        protection.update(100000.0, base_time)
        assert protection.status == ProtectionStatus.NORMAL
        
        # Day 5: 10% 하락 (정상)
        protection.update(90000.0, base_time + timedelta(days=5))
        assert protection.status == ProtectionStatus.NORMAL
        
        # Day 10: 16% 하락 (경고)
        protection.update(84000.0, base_time + timedelta(days=10))
        assert protection.status == ProtectionStatus.WARNING
        
        # Day 15: 25% 하락 (보호 발동)
        protection.update(75000.0, base_time + timedelta(days=15))
        assert protection.status == ProtectionStatus.PROTECTED
        assert manager.positions_closed == 3
        
        # Day 20: 회복 시도 (냉각 기간 중)
        protection.update(92000.0, base_time + timedelta(days=20))
        assert protection.status == ProtectionStatus.PROTECTED
        
        # Day 25: 회복 완료 (냉각 기간 후 + 92% 회복)
        protection.update(92000.0, base_time + timedelta(days=25))
        assert protection.status == ProtectionStatus.NORMAL
    
    def test_multiple_drawdown_cycles(self):
        """여러 낙폭 사이클"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                mdd_threshold_percentage=20.0,
                cooldown_days=1,
            ),
            initial_balance=10000.0,
        )
        
        base_time = datetime.now()
        
        # 첫 번째 사이클
        protection.update(7500.0, base_time)
        assert protection.status == ProtectionStatus.PROTECTED
        
        # 회복
        protection.update(9500.0, base_time + timedelta(days=2))
        assert protection.status == ProtectionStatus.NORMAL
        
        # 새 고점
        protection.update(12000.0, base_time + timedelta(days=5))
        
        # 두 번째 사이클
        protection.update(9000.0, base_time + timedelta(days=10))  # 25% 하락
        assert protection.status == ProtectionStatus.PROTECTED
        
        # 이벤트 2개 (activation 2번)
        assert len(protection.events) >= 2


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_disabled_protection(self):
        """보호 비활성화"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(
                mdd_threshold_percentage=20.0,
                enable_protection=False,
            ),
            initial_balance=10000.0,
        )
        
        # 50% 하락
        protection.update(5000.0)
        
        # 보호 발동 안 함
        assert protection.status == ProtectionStatus.NORMAL
    
    def test_zero_balance(self):
        """잔고 0"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(),
            initial_balance=10000.0,
        )
        
        protection.update(0.0)
        
        dd = protection.tracker.calculate_current_drawdown()
        
        assert dd == 100.0
    
    def test_balance_above_peak(self):
        """고점 초과"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(),
            initial_balance=10000.0,
        )
        
        # 신고점
        protection.update(15000.0)
        
        assert protection.tracker.peak_balance == 15000.0
        assert protection.tracker.calculate_current_drawdown() == 0.0
    
    def test_no_callbacks(self):
        """콜백 함수 없음"""
        protection = MaxDrawdownProtection(
            config=DrawdownConfig(mdd_threshold_percentage=20.0),
            initial_balance=10000.0,
            # 콜백 없음
        )
        
        # 보호 발동해도 에러 없음
        protection.update(7500.0)
        
        assert protection.status == ProtectionStatus.PROTECTED


# ============================================
# Test Suite: Factory Function
# ============================================

class TestFactoryFunction:
    """팩토리 함수 테스트"""
    
    def test_create_mdd_protection(self):
        """MDD 보호 생성"""
        protection = create_mdd_protection(
            mdd_threshold_percentage=25.0,
            warning_threshold_percentage=20.0,
            initial_balance=50000.0,
        )
        
        assert isinstance(protection, MaxDrawdownProtection)
        assert protection.config.mdd_threshold_percentage == 25.0
        assert protection.tracker.peak_balance == 50000.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
