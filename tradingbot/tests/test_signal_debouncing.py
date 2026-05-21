"""
Signal Debouncing Tests

신호 디바운싱 모듈의 기능을 검증하는 테스트 스위트
"""

import pytest
from datetime import datetime, timedelta
from tradingbot.app.strategies.signal_debouncing import (
    SignalType,
    PricePoint,
    Signal,
    OutlierDetector,
    SignalDebouncer,
    AdaptiveDebouncer,
    create_debouncer,
)


# ============================================
# Test Suite: OutlierDetector
# ============================================

class TestOutlierDetector:
    """이상치 감지기 테스트"""
    
    def test_zscore_no_outlier(self):
        """정상 범위 가격은 이상치로 감지되지 않아야 함"""
        detector = OutlierDetector(z_threshold=3.0)
        prices = [100, 101, 99, 102, 98, 100, 101]
        
        assert not detector.is_outlier_zscore(prices, 100)
        assert not detector.is_outlier_zscore(prices, 102)
    
    def test_zscore_with_outlier(self):
        """극단적인 가격은 이상치로 감지되어야 함"""
        detector = OutlierDetector(z_threshold=3.0)
        prices = [100, 101, 99, 102, 98, 100, 101]
        
        assert detector.is_outlier_zscore(prices, 200)
        assert detector.is_outlier_zscore(prices, 0)
    
    def test_zscore_insufficient_data(self):
        """데이터가 부족하면 이상치 감지 불가"""
        detector = OutlierDetector()
        prices = [100, 101]
        
        assert not detector.is_outlier_zscore(prices, 200)
    
    def test_iqr_no_outlier(self):
        """IQR 방법으로 정상 범위 가격 테스트"""
        detector = OutlierDetector(iqr_multiplier=1.5)
        prices = [100, 101, 99, 102, 98, 100, 101, 103, 97, 99]
        
        assert not detector.is_outlier_iqr(prices, 100)
        assert not detector.is_outlier_iqr(prices, 102)
    
    def test_iqr_with_outlier(self):
        """IQR 방법으로 이상치 감지"""
        detector = OutlierDetector(iqr_multiplier=1.5)
        prices = [100, 101, 99, 102, 98, 100, 101, 103, 97, 99]
        
        assert detector.is_outlier_iqr(prices, 150)
        assert detector.is_outlier_iqr(prices, 50)
    
    def test_combined_detection(self):
        """Z-Score와 IQR 조합 테스트"""
        detector = OutlierDetector()
        prices = [100, 101, 99, 102, 98, 100, 101, 103, 97, 99]
        
        assert not detector.is_outlier(prices, 100, method="both")
        assert detector.is_outlier(prices, 200, method="both")


# ============================================
# Test Suite: SignalDebouncer
# ============================================

class TestSignalDebouncer:
    """신호 디바운서 테스트"""
    
    def test_initialization(self):
        """디바운서 초기화 테스트"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=5),
            min_confirmations=3,
        )
        
        assert debouncer.debounce_duration == timedelta(seconds=5)
        assert debouncer.min_confirmations == 3
        assert len(debouncer.price_history) == 0
        assert debouncer.last_confirmed_signal is None
    
    def test_add_price_point(self):
        """가격 포인트 추가 테스트"""
        debouncer = SignalDebouncer()
        now = datetime.now()
        
        debouncer.add_price_point(PricePoint(now, 100.0, 1000))
        debouncer.add_price_point(PricePoint(now + timedelta(seconds=1), 101.0, 1100))
        
        assert len(debouncer.price_history) == 2
        assert debouncer.price_history[0].price == 100.0
        assert debouncer.price_history[1].price == 101.0
    
    def test_insufficient_confirmations(self):
        """확인 횟수 부족 시 신호 미확정"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=10),
            min_confirmations=3,
        )
        
        now = datetime.now()
        
        # 2번만 신호 추가 (min_confirmations=3 미달)
        signal1 = Signal(now, SignalType.BUY, 100.0)
        signal2 = Signal(now + timedelta(seconds=1), SignalType.BUY, 101.0)
        
        assert debouncer.add_signal(signal1) is None
        assert debouncer.add_signal(signal2) is None
    
    def test_sufficient_confirmations(self):
        """확인 횟수 충족 시 신호 확정"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=10),
            min_confirmations=3,
        )
        
        now = datetime.now()
        
        # 3번 신호 추가
        signal1 = Signal(now, SignalType.BUY, 100.0)
        signal2 = Signal(now + timedelta(seconds=1), SignalType.BUY, 101.0)
        signal3 = Signal(now + timedelta(seconds=2), SignalType.BUY, 102.0)
        
        assert debouncer.add_signal(signal1) is None
        assert debouncer.add_signal(signal2) is None
        confirmed = debouncer.add_signal(signal3)
        
        assert confirmed is not None
        assert confirmed.signal_type == SignalType.BUY
        assert confirmed.confidence > 0
    
    def test_debounce_duration_expired(self):
        """디바운스 기간 초과 시 신호 히스토리 제거"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=5),
            min_confirmations=3,
        )
        
        now = datetime.now()
        
        # 오래된 신호 추가
        signal1 = Signal(now, SignalType.BUY, 100.0)
        signal2 = Signal(now + timedelta(seconds=1), SignalType.BUY, 101.0)
        
        debouncer.add_signal(signal1)
        debouncer.add_signal(signal2)
        
        # 10초 후 새 신호 (debounce_duration=5초 초과)
        signal3 = Signal(now + timedelta(seconds=10), SignalType.BUY, 102.0)
        debouncer.add_signal(signal3)
        
        # 오래된 신호는 제거되어야 함
        assert len(debouncer.signal_history) == 1
    
    def test_different_signal_types(self):
        """다른 타입 신호는 별도로 카운트"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=10),
            min_confirmations=3,
        )
        
        now = datetime.now()
        
        # BUY 2번, SELL 1번
        debouncer.add_signal(Signal(now, SignalType.BUY, 100.0))
        debouncer.add_signal(Signal(now + timedelta(seconds=1), SignalType.BUY, 101.0))
        confirmed = debouncer.add_signal(Signal(now + timedelta(seconds=2), SignalType.SELL, 102.0))
        
        # BUY는 2번으로 부족, SELL도 1번으로 부족
        assert confirmed is None
    
    def test_outlier_rejection(self):
        """이상치 가격 신호는 거부되어야 함"""
        debouncer = SignalDebouncer(
            outlier_detection_enabled=True,
            min_confirmations=2,
        )
        
        now = datetime.now()
        
        # 정상 가격 히스토리 구축
        for i in range(20):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0 + i * 0.5))
        
        # 정상 신호
        signal1 = Signal(now + timedelta(seconds=20), SignalType.BUY, 110.0)
        debouncer.add_signal(signal1)
        
        # 이상치 신호
        outlier_signal = Signal(now + timedelta(seconds=21), SignalType.BUY, 500.0)
        result = debouncer.add_signal(outlier_signal)
        
        assert result is None
        assert debouncer.stats["outliers_detected"] == 1
    
    def test_duplicate_signal_prevention(self):
        """동일 타입 신호 중복 확정 방지"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=10),
            min_confirmations=3,
        )
        
        now = datetime.now()
        
        # 첫 번째 BUY 신호 확정
        for i in range(3):
            debouncer.add_signal(Signal(now + timedelta(seconds=i), SignalType.BUY, 100.0))
        
        # 추가 BUY 신호 (이미 확정됨)
        additional = debouncer.add_signal(Signal(now + timedelta(seconds=3), SignalType.BUY, 101.0))
        
        assert additional is None
    
    def test_reset(self):
        """디바운서 리셋 테스트"""
        debouncer = SignalDebouncer()
        now = datetime.now()
        
        # 신호 추가
        debouncer.add_signal(Signal(now, SignalType.BUY, 100.0))
        debouncer.add_signal(Signal(now + timedelta(seconds=1), SignalType.BUY, 101.0))
        
        assert len(debouncer.signal_history) > 0
        
        # 리셋
        debouncer.reset()
        
        assert len(debouncer.signal_history) == 0
        assert debouncer.last_confirmed_signal is None
    
    def test_statistics(self):
        """통계 수집 테스트"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=10),
            min_confirmations=3,
        )
        
        now = datetime.now()
        
        # 3개 신호 추가 (1개 확정)
        for i in range(3):
            debouncer.add_signal(Signal(now + timedelta(seconds=i), SignalType.BUY, 100.0))
        
        stats = debouncer.get_statistics()
        
        assert stats["total_signals"] == 3
        assert stats["confirmed_signals"] == 1
        assert stats["confirmation_rate"] > 0


# ============================================
# Test Suite: AdaptiveDebouncer
# ============================================

class TestAdaptiveDebouncer:
    """적응형 디바운서 테스트"""
    
    def test_initialization(self):
        """적응형 디바운서 초기화"""
        debouncer = AdaptiveDebouncer(
            base_debounce_duration=timedelta(seconds=5),
            base_min_confirmations=3,
        )
        
        assert debouncer.base_debounce_duration == timedelta(seconds=5)
        assert debouncer.base_min_confirmations == 3
    
    def test_volatility_calculation(self):
        """변동성 계산 테스트"""
        debouncer = AdaptiveDebouncer()
        now = datetime.now()
        
        # 낮은 변동성 데이터
        for i in range(20):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0 + i * 0.1))
        
        volatility = debouncer.calculate_volatility()
        assert volatility > 0
        assert volatility < 1.0
    
    def test_parameter_adjustment_high_volatility(self):
        """높은 변동성 시 파라미터 조정"""
        debouncer = AdaptiveDebouncer(
            base_debounce_duration=timedelta(seconds=5),
            base_min_confirmations=3,
        )
        
        now = datetime.now()
        
        # 높은 변동성 데이터 (평균 100, 변동성 >5%)
        prices = [100, 110, 95, 105, 90, 115, 85, 120, 95, 105,
                  100, 110, 95, 105, 90, 115, 85, 120, 95, 105]
        
        for i, price in enumerate(prices):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), price))
        
        # 파라미터가 조정되어야 함
        assert debouncer.min_confirmations >= debouncer.base_min_confirmations
        assert debouncer.debounce_duration >= debouncer.base_debounce_duration
    
    def test_parameter_adjustment_low_volatility(self):
        """낮은 변동성 시 기본 파라미터 유지"""
        debouncer = AdaptiveDebouncer(
            base_debounce_duration=timedelta(seconds=5),
            base_min_confirmations=3,
        )
        
        now = datetime.now()
        
        # 낮은 변동성 데이터 (평균 100, 변동성 <2%)
        for i in range(20):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0 + i * 0.1))
        
        # 기본 파라미터 유지
        assert debouncer.min_confirmations == debouncer.base_min_confirmations
        assert debouncer.debounce_duration == debouncer.base_debounce_duration


# ============================================
# Test Suite: Factory Function
# ============================================

class TestCreateDebouncer:
    """팩토리 함수 테스트"""
    
    def test_create_standard_debouncer(self):
        """표준 디바운서 생성"""
        debouncer = create_debouncer(adaptive=False, debounce_seconds=10, min_confirmations=5)
        
        assert isinstance(debouncer, SignalDebouncer)
        assert not isinstance(debouncer, AdaptiveDebouncer)
        assert debouncer.debounce_duration == timedelta(seconds=10)
        assert debouncer.min_confirmations == 5
    
    def test_create_adaptive_debouncer(self):
        """적응형 디바운서 생성"""
        debouncer = create_debouncer(adaptive=True, debounce_seconds=10, min_confirmations=5)
        
        assert isinstance(debouncer, AdaptiveDebouncer)
        assert debouncer.base_debounce_duration == timedelta(seconds=10)
        assert debouncer.base_min_confirmations == 5


# ============================================
# Test Suite: Integration Tests
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_trading_scenario(self):
        """실제 트레이딩 시나리오 시뮬레이션"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=10),
            min_confirmations=3,
            outlier_detection_enabled=True,
        )
        
        now = datetime.now()
        
        # 가격 히스토리 구축
        for i in range(30):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0 + i * 0.5))
        
        # 정상 BUY 신호 3번
        for i in range(3):
            signal = Signal(now + timedelta(seconds=30 + i), SignalType.BUY, 115.0 + i * 0.1)
            result = debouncer.add_signal(signal)
            
            if i == 2:
                assert result is not None
                assert result.signal_type == SignalType.BUY
            else:
                assert result is None
        
        # 통계 확인
        stats = debouncer.get_statistics()
        assert stats["confirmed_signals"] == 1
        assert stats["outliers_detected"] == 0
    
    def test_outlier_filtering_scenario(self):
        """이상치 필터링 시나리오"""
        debouncer = SignalDebouncer(
            debounce_duration=timedelta(seconds=10),
            min_confirmations=2,
            outlier_detection_enabled=True,
        )
        
        now = datetime.now()
        
        # 정상 가격 히스토리
        for i in range(20):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0 + i * 0.2))
        
        # 정상 신호 1번
        debouncer.add_signal(Signal(now + timedelta(seconds=20), SignalType.BUY, 104.0))
        
        # 이상치 신호 (거부되어야 함)
        debouncer.add_signal(Signal(now + timedelta(seconds=21), SignalType.BUY, 500.0))
        
        # 정상 신호 1번 더 (총 2번으로 확정)
        result = debouncer.add_signal(Signal(now + timedelta(seconds=22), SignalType.BUY, 105.0))
        
        assert result is not None
        assert debouncer.stats["outliers_detected"] == 1


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_empty_price_history(self):
        """빈 가격 히스토리 처리"""
        debouncer = SignalDebouncer()
        
        assert not debouncer.is_price_outlier(100.0)
    
    def test_zero_price(self):
        """0원 가격 처리"""
        debouncer = SignalDebouncer()
        now = datetime.now()
        
        debouncer.add_price_point(PricePoint(now, 0.0))
        signal = Signal(now, SignalType.BUY, 0.0)
        
        # 오류 없이 처리되어야 함
        result = debouncer.add_signal(signal)
        assert result is None
    
    def test_negative_price(self):
        """음수 가격 처리"""
        debouncer = SignalDebouncer()
        now = datetime.now()
        
        # 정상 가격 히스토리
        for i in range(10):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0))
        
        # 음수 가격 신호
        signal = Signal(now + timedelta(seconds=10), SignalType.SELL, -10.0)
        result = debouncer.add_signal(signal)
        
        # 이상치로 감지되어야 함
        assert result is None
    
    def test_very_large_price(self):
        """매우 큰 가격 처리"""
        debouncer = SignalDebouncer(outlier_detection_enabled=True)
        now = datetime.now()
        
        # 정상 가격 히스토리
        for i in range(20):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0 + i))
        
        # 비정상적으로 큰 가격
        signal = Signal(now + timedelta(seconds=20), SignalType.BUY, 1000000.0)
        result = debouncer.add_signal(signal)
        
        assert result is None
        assert debouncer.stats["outliers_detected"] > 0
    
    def test_constant_price(self):
        """일정한 가격 (변동 없음) 처리"""
        debouncer = SignalDebouncer()
        now = datetime.now()
        
        # 동일 가격 반복
        for i in range(20):
            debouncer.add_price_point(PricePoint(now + timedelta(seconds=i), 100.0))
        
        volatility = debouncer.outlier_detector.is_outlier([100.0] * 20, 100.0)
        assert not volatility


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
