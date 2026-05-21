"""
Fat Finger Protection Tests

주문 실수 방지 기능에 대한 포괄적인 테스트:
1. 절대값 한도 검증
2. 비율 한도 검증
3. 평균 대비 배수 검증
4. 빈도 제한 검증
5. 경고 수준 검증
"""

import pytest
from datetime import datetime, timedelta

from tradingbot.app.services.fat_finger_protection import (
    FatFingerProtection,
    FatFingerConfig,
    OrderSide,
    ValidationResult,
    OrderStatistics,
    create_fat_finger_protection,
)


class TestOrderStatistics:
    """주문 통계 테스트"""
    
    def test_record_order(self):
        """주문 기록"""
        stats = OrderStatistics()
        
        stats.record_order("AAPL", 100)
        stats.record_order("AAPL", 150)
        stats.record_order("GOOGL", 50)
        
        assert len(stats.order_history["AAPL"]) == 2
        assert len(stats.order_history["GOOGL"]) == 1
    
    def test_average_quantity(self):
        """평균 수량 계산"""
        stats = OrderStatistics()
        
        stats.record_order("AAPL", 100)
        stats.record_order("AAPL", 200)
        stats.record_order("AAPL", 150)
        
        avg = stats.get_average_quantity("AAPL")
        
        assert avg == 150.0  # (100 + 200 + 150) / 3
    
    def test_max_quantity(self):
        """최대 수량"""
        stats = OrderStatistics()
        
        stats.record_order("AAPL", 100)
        stats.record_order("AAPL", 300)
        stats.record_order("AAPL", 150)
        
        max_qty = stats.get_max_quantity("AAPL")
        
        assert max_qty == 300.0
    
    def test_empty_history(self):
        """빈 기록"""
        stats = OrderStatistics()
        
        avg = stats.get_average_quantity("AAPL")
        max_qty = stats.get_max_quantity("AAPL")
        
        assert avg == 0.0
        assert max_qty == 0.0


class TestBasicValidation:
    """기본 검증 테스트"""
    
    def test_initialization(self):
        """초기화"""
        config = FatFingerConfig()
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        assert protection.account_balance == 100000.0
        assert protection.total_validations == 0
        assert protection.approved_orders == 0
        assert protection.rejected_orders == 0
    
    def test_normal_order_approved(self):
        """정상 주문 승인"""
        config = FatFingerConfig(
            max_order_value=50000.0,
            max_order_quantity=1000.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            price=150.0,
        )
        
        # 100 * 150 = 15,000 (< 50,000)
        assert validation.result == ValidationResult.APPROVED
        assert validation.total_value == 15000.0
        assert len(validation.violations) == 0
    
    def test_disabled_protection(self):
        """보호 비활성화"""
        config = FatFingerConfig(
            max_order_value=10000.0,
            enable_protection=False,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 과도한 주문이지만 보호 비활성화
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=1000,
            price=200.0,
        )
        
        # 1000 * 200 = 200,000 (> 10,000 but protection disabled)
        assert validation.result == ValidationResult.APPROVED
        assert len(validation.violations) == 0


class TestAbsoluteLimits:
    """절대값 한도 테스트"""
    
    def test_order_value_exceeds_limit(self):
        """주문 금액 한도 초과"""
        config = FatFingerConfig(
            max_order_value=50000.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=500,
            price=150.0,
        )
        
        # 500 * 150 = 75,000 (> 50,000)
        assert validation.result == ValidationResult.REJECTED
        assert len(validation.violations) > 0
        assert any("value" in v.lower() for v in validation.violations)
    
    def test_order_quantity_exceeds_limit(self):
        """주문 수량 한도 초과"""
        config = FatFingerConfig(
            max_order_quantity=1000.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=1500,
            price=100.0,
        )
        
        # quantity 1500 > 1000
        assert validation.result == ValidationResult.REJECTED
        assert any("quantity" in v.lower() for v in validation.violations)
    
    def test_both_limits_exceeded(self):
        """금액 + 수량 동시 초과"""
        config = FatFingerConfig(
            max_order_value=50000.0,
            max_order_quantity=1000.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=1500,
            price=100.0,
        )
        
        # 1500 * 100 = 150,000 (> 50,000)
        # quantity 1500 > 1000
        # 또한 percentage 및 frequency 한도도 초과
        assert validation.result == ValidationResult.REJECTED
        assert len(validation.violations) == 4  # value, quantity, percentage, frequency


class TestPercentageLimits:
    """비율 한도 테스트"""
    
    def test_order_percentage_exceeds_limit(self):
        """계좌 대비 비율 초과"""
        config = FatFingerConfig(
            max_order_percentage=20.0,  # 20%
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=200,
            price=150.0,
        )
        
        # 200 * 150 = 30,000 (30% of 100,000 > 20%)
        assert validation.result == ValidationResult.REJECTED
        assert any("account" in v.lower() and "%" in v for v in validation.violations)
    
    def test_warning_level(self):
        """경고 수준"""
        config = FatFingerConfig(
            max_order_percentage=20.0,
            warning_percentage=15.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=170,
            price=100.0,
        )
        
        # 170 * 100 = 17,000 (17% - 경고 수준 15% 초과, 거부 수준 20% 미만)
        assert validation.result == ValidationResult.WARNING
        assert len(validation.violations) == 0
        assert len(validation.warnings) > 0
    
    def test_percentage_below_warning(self):
        """경고 미만"""
        config = FatFingerConfig(
            max_order_percentage=20.0,
            warning_percentage=15.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            price=100.0,
        )
        
        # 100 * 100 = 10,000 (10% < 15%)
        assert validation.result == ValidationResult.APPROVED
        assert len(validation.warnings) == 0


class TestQuantityMultiplier:
    """평균 대비 배수 테스트"""
    
    def test_quantity_multiplier_exceeded(self):
        """평균 대비 배수 초과"""
        config = FatFingerConfig(
            max_quantity_multiplier=10.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 평균 주문 생성
        for _ in range(5):
            protection.validate_order("AAPL", OrderSide.BUY, 100, 150.0)
        
        # 평균 100의 15배 주문
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=1500,
            price=150.0,
        )
        
        assert validation.result == ValidationResult.REJECTED
        assert any("average" in v.lower() for v in validation.violations)
    
    def test_first_order_no_multiplier_check(self):
        """첫 주문은 배수 체크 안 함"""
        config = FatFingerConfig(
            max_quantity_multiplier=5.0,
            max_order_value=150000.0,  # 충분히 큰 값
            max_order_percentage=30.0,  # percentage 트리거 방지
            warning_percentage=25.0,  # warning 트리거 방지
        )
        protection = FatFingerProtection(config, account_balance=1000000.0)  # 100만 달러
        
        # 첫 주문 (평균 없음)
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=1000,
            price=100.0,
        )
        
        # 100k / 1M = 10% < 25% -> 승인
        assert validation.result == ValidationResult.APPROVED


class TestFrequencyLimits:
    """빈도 제한 테스트"""
    
    def test_orders_per_minute_exceeded(self):
        """분당 주문 수 초과"""
        config = FatFingerConfig(
            max_orders_per_minute=3,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 3개 주문 승인
        for i in range(3):
            validation = protection.validate_order(
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=10,
                price=100.0,
            )
            assert validation.result == ValidationResult.APPROVED
        
        # 4번째 주문 거부
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            price=100.0,
        )
        
        assert validation.result == ValidationResult.REJECTED
        assert any("too many" in v.lower() for v in validation.violations)
    
    def test_total_value_per_minute_exceeded(self):
        """분당 총 거래 금액 초과"""
        config = FatFingerConfig(
            max_total_value_per_minute=50000.0,
            max_order_percentage=50.0,  # percentage 트리거 방지
        )
        protection = FatFingerProtection(config, account_balance=200000.0)  # 큰 잠고
        
        # 30,000 주문 (승인)
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=300,
            price=100.0,
        )
        # 30k / 200k = 15% < 50% -> 승인
        assert validation.result == ValidationResult.APPROVED
        
        # 추가 30,000 주문 (총 60,000 > 50,000)
        validation = protection.validate_order(
            symbol="GOOGL",
            side=OrderSide.BUY,
            quantity=300,
            price=100.0,
        )
        
        assert validation.result == ValidationResult.REJECTED
        assert any("total" in v.lower() and "minute" in v.lower() for v in validation.violations)


class TestOrderRecording:
    """주문 기록 테스트"""
    
    def test_approved_order_recorded(self):
        """승인된 주문 기록됨"""
        config = FatFingerConfig()
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        protection.validate_order("AAPL", OrderSide.BUY, 100, 150.0)
        
        assert len(protection.recent_orders) == 1
        assert protection.statistics.get_average_quantity("AAPL") == 100.0
    
    def test_rejected_order_not_recorded(self):
        """거부된 주문 기록 안 됨"""
        config = FatFingerConfig(
            max_order_value=10000.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 과도한 주문 (거부됨)
        protection.validate_order("AAPL", OrderSide.BUY, 1000, 150.0)
        
        assert len(protection.recent_orders) == 0
        assert protection.statistics.get_average_quantity("AAPL") == 0.0
    
    def test_warning_order_recorded(self):
        """경고 주문도 기록됨"""
        config = FatFingerConfig(
            max_order_percentage=20.0,
            warning_percentage=15.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 경고 수준 주문 (17%)
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=170,
            price=100.0,
        )
        
        assert validation.result == ValidationResult.WARNING
        assert len(protection.recent_orders) == 1


class TestStatistics:
    """통계 테스트"""
    
    def test_statistics_tracking(self):
        """통계 추적"""
        config = FatFingerConfig(
            max_order_value=50000.0,
            max_order_percentage=20.0,
            warning_percentage=15.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 승인 주문
        protection.validate_order("AAPL", OrderSide.BUY, 100, 100.0)
        
        # 경고 주문
        protection.validate_order("AAPL", OrderSide.BUY, 170, 100.0)
        
        # 거부 주문
        protection.validate_order("AAPL", OrderSide.BUY, 1000, 100.0)
        
        stats = protection.get_statistics()
        
        assert stats["total_validations"] == 3
        assert stats["approved_orders"] == 1
        assert stats["rejected_orders"] == 1
        assert stats["warning_orders"] == 1
    
    def test_approval_rate(self):
        """승인률 계산"""
        config = FatFingerConfig()
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 8개 승인, 2개 거부
        for _ in range(8):
            protection.validate_order("AAPL", OrderSide.BUY, 100, 100.0)
        
        for _ in range(2):
            protection.validate_order("AAPL", OrderSide.BUY, 10000, 100.0)
        
        stats = protection.get_statistics()
        
        assert stats["approval_rate"] == 80.0
        assert stats["rejection_rate"] == 20.0


class TestAccountBalanceUpdate:
    """계좌 잔고 업데이트 테스트"""
    
    def test_update_balance(self):
        """잔고 업데이트"""
        config = FatFingerConfig(
            max_order_percentage=20.0,
            warning_percentage=15.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 초기: 20,000 경고 (20% of 100,000 일치)
        validation = protection.validate_order("AAPL", OrderSide.BUY, 200, 100.0)
        assert validation.result == ValidationResult.WARNING  # 20% = warning threshold
        
        # 잔고 증가
        protection.update_account_balance(200000.0)
        
        # 이제 20,000은 10%만 차지
        validation = protection.validate_order("GOOGL", OrderSide.BUY, 200, 100.0)
        assert validation.result == ValidationResult.APPROVED


class TestIntegrationScenarios:
    """통합 시나리오 테스트"""
    
    def test_realistic_trading_session(self):
        """실제 거래 세션"""
        config = FatFingerConfig(
            max_order_value=50000.0,
            max_order_percentage=20.0,
            warning_percentage=15.0,
            max_orders_per_minute=5,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 정상 주문들
        orders = [
            ("AAPL", 100, 150.0),  # 15,000 (15%)
            ("GOOGL", 50, 200.0),  # 10,000 (10%)
            ("MSFT", 75, 100.0),   # 7,500 (7.5%)
        ]
        
        for symbol, quantity, price in orders:
            validation = protection.validate_order(symbol, OrderSide.BUY, quantity, price)
            assert validation.result == ValidationResult.APPROVED
        
        # 과도한 주문
        validation = protection.validate_order("TSLA", OrderSide.BUY, 1000, 200.0)
        assert validation.result == ValidationResult.REJECTED
        
        stats = protection.get_statistics()
        assert stats["approved_orders"] == 3
        assert stats["rejected_orders"] == 1
    
    def test_fat_finger_detection(self):
        """Fat Finger 감지"""
        config = FatFingerConfig(
            max_order_quantity=1000.0,
            max_quantity_multiplier=10.0,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        # 평균 주문 100주
        for _ in range(10):
            protection.validate_order("AAPL", OrderSide.BUY, 100, 150.0)
        
        # Fat Finger: 100주 -> 10000주 (실수로 0 하나 더 입력)
        validation = protection.validate_order("AAPL", OrderSide.BUY, 10000, 150.0)
        
        assert validation.result == ValidationResult.REJECTED
        # 절대값 + 배수 위반
        assert len(validation.violations) >= 2
    
    def test_high_frequency_trading_blocked(self):
        """고빈도 거래 차단"""
        config = FatFingerConfig(
            max_orders_per_minute=3,
        )
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        approved_count = 0
        rejected_count = 0
        
        # 5개 주문 시도
        for i in range(5):
            validation = protection.validate_order(
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=10,
                price=100.0,
            )
            
            if validation.result == ValidationResult.APPROVED:
                approved_count += 1
            elif validation.result == ValidationResult.REJECTED:
                rejected_count += 1
        
        assert approved_count == 3
        assert rejected_count == 2


class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_zero_price(self):
        """가격 0"""
        config = FatFingerConfig()
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            price=0.0,
        )
        
        assert validation.total_value == 0.0
        assert validation.result == ValidationResult.APPROVED
    
    def test_market_order(self):
        """시장가 주문 (가격 None)"""
        config = FatFingerConfig()
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            price=None,
        )
        
        assert validation.price is None
        assert validation.total_value == 0.0
    
    def test_zero_account_balance(self):
        """계좌 잔고 0"""
        config = FatFingerConfig(
            max_order_percentage=20.0,
        )
        protection = FatFingerProtection(config, account_balance=0.0)
        
        # 잠고가 0이므로 주문 불가 (거부됨)
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            price=100.0,
        )
        
        # Zero balance should reject any buy order
        assert validation.result == ValidationResult.REJECTED
        assert any("zero" in v.lower() or "account balance" in v.lower() for v in validation.violations)
    
    def test_very_small_order(self):
        """매우 작은 주문"""
        config = FatFingerConfig()
        protection = FatFingerProtection(config, account_balance=100000.0)
        
        validation = protection.validate_order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=0.01,
            price=100.0,
        )
        
        assert validation.result == ValidationResult.APPROVED
        assert validation.total_value == 1.0


class TestFactory:
    """팩토리 함수 테스트"""
    
    def test_create_fat_finger_protection(self):
        """팩토리 함수로 생성"""
        protection = create_fat_finger_protection(
            max_order_value=30000.0,
            max_order_percentage=15.0,
            max_orders_per_minute=5,
            account_balance=50000.0,
        )
        
        assert protection.config.max_order_value == 30000.0
        assert protection.config.max_order_percentage == 15.0
        assert protection.config.max_orders_per_minute == 5
        assert protection.account_balance == 50000.0
    
    def test_factory_defaults(self):
        """팩토리 기본값"""
        protection = create_fat_finger_protection()
        
        assert protection.config.max_order_value == 50000.0
        assert protection.config.max_order_percentage == 20.0
        assert protection.account_balance == 100000.0
