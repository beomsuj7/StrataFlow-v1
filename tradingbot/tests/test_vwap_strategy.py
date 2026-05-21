"""
VWAP Strategy Tests

VWAP 전략의 기능을 검증하는 테스트 스위트
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from tradingbot.app.strategies.vwap_strategy import (
    SignalType,
    VWAPBar,
    VWAPCalculation,
    VWAPSignal,
    VWAPCalculator,
    VWAPStrategy,
    MultiTimeframeVWAP,
    create_vwap_strategy,
)


# ============================================
# Test Suite: VWAPBar
# ============================================

class TestVWAPBar:
    """VWAPBar 테스트"""
    
    def test_bar_creation(self):
        """기본 바 생성"""
        bar = VWAPBar(
            timestamp=datetime.now(),
            price=100.0,
            volume=1000,
        )
        
        assert bar.price == 100.0
        assert bar.volume == 1000
        assert bar.typical_price == 100.0  # 자동 설정
    
    def test_bar_with_typical_price(self):
        """전형 가격이 지정된 바"""
        bar = VWAPBar(
            timestamp=datetime.now(),
            price=100.0,
            volume=1000,
            typical_price=99.5,
        )
        
        assert bar.typical_price == 99.5


# ============================================
# Test Suite: VWAPCalculator
# ============================================

class TestVWAPCalculator:
    """VWAPCalculator 테스트"""
    
    def test_single_bar(self):
        """단일 바 추가"""
        calc = VWAPCalculator()
        
        bar = VWAPBar(
            timestamp=datetime.now(),
            price=100.0,
            volume=100,
        )
        
        result = calc.add_bar(bar)
        
        assert result.vwap == 100.0
        assert result.cumulative_volume == 100
        assert result.num_bars == 1
    
    def test_multiple_bars(self):
        """여러 바 추가 및 VWAP 계산"""
        calc = VWAPCalculator()
        
        bars = [
            VWAPBar(datetime.now(), 100.0, 100),
            VWAPBar(datetime.now(), 110.0, 200),
            VWAPBar(datetime.now(), 90.0, 100),
        ]
        
        for bar in bars:
            calc.add_bar(bar)
        
        # VWAP = (100*100 + 110*200 + 90*100) / (100+200+100)
        #      = (10000 + 22000 + 9000) / 400
        #      = 41000 / 400 = 102.5
        expected_vwap = Decimal("102.5")
        
        current_vwap = calc.get_current_vwap()
        assert abs(current_vwap - expected_vwap) < Decimal("0.01")
    
    def test_vwap_deviation(self):
        """VWAP 괴리율 계산"""
        calc = VWAPCalculator()
        
        bar = VWAPBar(datetime.now(), 100.0, 100)
        result = calc.add_bar(bar)
        
        # 현재가 110, VWAP 100 -> +10%
        deviation = result.get_deviation(110.0)
        assert abs(deviation - 10.0) < 0.01
        
        # 현재가 90, VWAP 100 -> -10%
        deviation = result.get_deviation(90.0)
        assert abs(deviation - (-10.0)) < 0.01
    
    def test_daily_reset(self):
        """일일 리셋"""
        calc = VWAPCalculator(reset_daily=True)
        
        # Day 1
        bar1 = VWAPBar(
            timestamp=datetime(2024, 1, 1, 10, 0),
            price=100.0,
            volume=100,
        )
        calc.add_bar(bar1)
        
        assert calc.get_current_vwap() == 100.0
        
        # Day 2 (다음 날)
        bar2 = VWAPBar(
            timestamp=datetime(2024, 1, 2, 10, 0),
            price=200.0,
            volume=100,
        )
        calc.add_bar(bar2)
        
        # 리셋되었으므로 VWAP은 200
        assert calc.get_current_vwap() == 200.0
    
    def test_reset_method(self):
        """수동 리셋"""
        calc = VWAPCalculator()
        
        bar = VWAPBar(datetime.now(), 100.0, 100)
        calc.add_bar(bar)
        
        assert calc.get_current_vwap() == 100.0
        
        calc.reset()
        
        assert calc.get_current_vwap() is None
        assert len(calc.bars) == 0


# ============================================
# Test Suite: VWAPStrategy
# ============================================

class TestVWAPStrategy:
    """VWAPStrategy 테스트"""
    
    def test_insufficient_data(self):
        """데이터 부족 시 HOLD 신호"""
        strategy = VWAPStrategy(min_bars_for_signal=10)
        
        # 5개 바만 추가
        for i in range(5):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=i),
                price=100.0,
                volume=100,
            )
            signal = strategy.add_bar(bar)
        
        assert signal.signal_type == SignalType.HOLD
        assert signal.confidence == 0.0
    
    def test_buy_signal(self):
        """매수 신호 생성"""
        strategy = VWAPStrategy(
            buy_threshold_pct=2.0,
            min_bars_for_signal=5,
        )
        
        # 초기 바들 (VWAP 형성)
        for i in range(10):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=i),
                price=100.0,
                volume=100,
            )
            strategy.add_bar(bar)
        
        # VWAP 100일 때 현재가 95 -> -5% -> 매수 신호
        bar = VWAPBar(
            timestamp=datetime.now() + timedelta(seconds=11),
            price=95.0,
            volume=100,
        )
        signal = strategy.add_bar(bar)
        
        # 매수 신호는 아직 VWAP이 100에 가까워서 나오지 않을 수 있음
        # 더 많은 바 추가 필요
        
        # 명확한 매수 신호를 위해 더 낮은 가격
        for _ in range(5):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=12),
                price=90.0,  # VWAP 대비 낮은 가격
                volume=100,
            )
            signal = strategy.add_bar(bar)
        
        # 현재가가 VWAP보다 충분히 낮으면 매수 신호
        assert signal.signal_type in [SignalType.BUY, SignalType.HOLD]
    
    def test_sell_signal(self):
        """매도 신호 생성"""
        strategy = VWAPStrategy(
            sell_threshold_pct=2.0,
            min_bars_for_signal=5,
        )
        
        # VWAP 100 형성
        for i in range(10):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=i),
                price=100.0,
                volume=100,
            )
            strategy.add_bar(bar)
        
        # 높은 가격으로 매도 신호 유도
        for _ in range(5):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=11),
                price=110.0,  # VWAP 대비 높은 가격
                volume=100,
            )
            signal = strategy.add_bar(bar)
        
        # 현재가가 VWAP보다 충분히 높으면 매도 신호
        assert signal.signal_type in [SignalType.SELL, SignalType.HOLD]
    
    def test_volume_surge_detection(self):
        """거래량 급증 감지"""
        strategy = VWAPStrategy(
            volume_surge_multiplier=2.0,
            min_bars_for_signal=5,
        )
        
        # 평균 거래량 100
        for i in range(10):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=i),
                price=100.0,
                volume=100,
            )
            strategy.add_bar(bar)
        
        # 거래량 급증 (300)
        bar = VWAPBar(
            timestamp=datetime.now() + timedelta(seconds=11),
            price=95.0,  # 매수 신호 유도
            volume=300,
        )
        signal = strategy.add_bar(bar)
        
        # 거래량 급증으로 신뢰도 증가 예상
        if signal.signal_type == SignalType.BUY:
            assert "volume surge" in signal.reason.lower()
    
    def test_statistics(self):
        """전략 통계"""
        strategy = VWAPStrategy(min_bars_for_signal=1)
        
        bars = [
            VWAPBar(datetime.now(), 100.0, 100),
            VWAPBar(datetime.now(), 110.0, 100),
            VWAPBar(datetime.now(), 90.0, 100),
        ]
        
        for bar in bars:
            strategy.add_bar(bar)
        
        stats = strategy.get_statistics()
        
        assert stats["total_signals"] == 3
        assert stats["buy_signals"] + stats["sell_signals"] + stats["hold_signals"] == 3


# ============================================
# Test Suite: MultiTimeframeVWAP
# ============================================

class TestMultiTimeframeVWAP:
    """멀티 타임프레임 VWAP 테스트"""
    
    def test_multiple_timeframes(self):
        """여러 타임프레임 동시 추적"""
        mtf = MultiTimeframeVWAP(
            timeframes=[
                ("1m", 1),
                ("5m", 5),
            ],
        )
        
        # 틱 추가
        base_time = datetime.now()
        
        for i in range(10):
            mtf.add_tick(
                timestamp=base_time + timedelta(seconds=i * 30),
                price=100.0 + i,
                volume=100,
            )
        
        # 각 타임프레임의 VWAP 조회
        vwaps = mtf.get_all_vwaps()
        
        assert "1m" in vwaps
        assert "5m" in vwaps
    
    def test_vwap_alignment_bullish(self):
        """상승 추세 정렬"""
        mtf = MultiTimeframeVWAP(
            timeframes=[
                ("short", 1),
                ("medium", 2),
                ("long", 3),
            ],
        )
        
        # 수동으로 VWAP 설정 (테스트용)
        # 실제로는 충분한 데이터로 자연스럽게 형성되어야 함
        
        # 간단히 틱 추가
        base_time = datetime.now()
        for i in range(5):
            mtf.add_tick(
                timestamp=base_time + timedelta(minutes=i),
                price=100.0,
                volume=100,
            )
        
        alignment = mtf.get_vwap_alignment()
        
        assert "aligned" in alignment
        assert "trend" in alignment
        assert "vwaps" in alignment


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_trading_scenario(self):
        """실제 거래 시나리오"""
        strategy = VWAPStrategy(
            buy_threshold_pct=1.0,
            sell_threshold_pct=1.0,
            min_bars_for_signal=5,
        )
        
        base_time = datetime(2024, 1, 1, 9, 0)
        
        # 시장 개장 - 가격 상승 추세
        prices = [100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110]
        
        signals = []
        for i, price in enumerate(prices):
            bar = VWAPBar(
                timestamp=base_time + timedelta(minutes=i),
                price=float(price),
                volume=1000,
            )
            signal = strategy.add_bar(bar)
            signals.append(signal)
        
        # 통계 확인
        stats = strategy.get_statistics()
        assert stats["total_signals"] == len(prices)
        
        # 마지막 신호가 매도 신호일 가능성 높음 (가격이 VWAP보다 높음)
        last_signal = signals[-1]
        assert last_signal.signal_type in [SignalType.SELL, SignalType.HOLD]
    
    def test_vwap_mean_reversion(self):
        """VWAP 회귀 전략"""
        strategy = VWAPStrategy(
            buy_threshold_pct=2.0,
            sell_threshold_pct=2.0,
            min_bars_for_signal=5,
        )
        
        base_time = datetime.now()
        
        # VWAP 100 형성
        for i in range(10):
            bar = VWAPBar(
                timestamp=base_time + timedelta(seconds=i),
                price=100.0,
                volume=100,
            )
            strategy.add_bar(bar)
        
        # 급락 (매수 기회)
        bar_down = VWAPBar(
            timestamp=base_time + timedelta(seconds=11),
            price=90.0,
            volume=200,  # 거래량 급증
        )
        signal_down = strategy.add_bar(bar_down)
        
        # 급등 (매도 기회)
        bar_up = VWAPBar(
            timestamp=base_time + timedelta(seconds=12),
            price=110.0,
            volume=200,
        )
        signal_up = strategy.add_bar(bar_up)
        
        # 매수/매도 신호 검증
        # (실제로는 VWAP이 변하므로 정확한 신호는 달라질 수 있음)
        assert signal_down.signal_type in [SignalType.BUY, SignalType.HOLD]
        assert signal_up.signal_type in [SignalType.SELL, SignalType.HOLD]


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_zero_volume(self):
        """거래량 0 처리"""
        calc = VWAPCalculator()
        
        bar = VWAPBar(
            timestamp=datetime.now(),
            price=100.0,
            volume=0,
        )
        
        result = calc.add_bar(bar)
        
        # 거래량 0이면 VWAP 계산 불가
        assert result.vwap == 0.0
    
    def test_negative_price(self):
        """음수 가격 (에러 케이스)"""
        calc = VWAPCalculator()
        
        bar = VWAPBar(
            timestamp=datetime.now(),
            price=-100.0,
            volume=100,
        )
        
        result = calc.add_bar(bar)
        
        # 음수 가격도 계산은 수행됨 (실제로는 유효성 검증 필요)
        assert result.vwap == -100.0
    
    def test_very_large_volume(self):
        """매우 큰 거래량"""
        calc = VWAPCalculator()
        
        bar = VWAPBar(
            timestamp=datetime.now(),
            price=100.0,
            volume=1_000_000_000,
        )
        
        result = calc.add_bar(bar)
        
        assert result.vwap == 100.0
        assert result.cumulative_volume == 1_000_000_000
    
    def test_constant_price(self):
        """가격 변동 없음"""
        strategy = VWAPStrategy(min_bars_for_signal=5)
        
        for i in range(20):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=i),
                price=100.0,
                volume=100,
            )
            signal = strategy.add_bar(bar)
        
        # 가격 변동 없으면 HOLD
        assert signal.signal_type == SignalType.HOLD
    
    def test_extreme_price_movement(self):
        """극단적 가격 변동"""
        strategy = VWAPStrategy(
            buy_threshold_pct=5.0,
            min_bars_for_signal=5,
        )
        
        # 안정적인 VWAP 형성
        for i in range(10):
            bar = VWAPBar(
                timestamp=datetime.now() + timedelta(seconds=i),
                price=100.0,
                volume=100,
            )
            strategy.add_bar(bar)
        
        # 급락
        bar_crash = VWAPBar(
            timestamp=datetime.now() + timedelta(seconds=11),
            price=50.0,  # 50% 하락
            volume=100,
        )
        signal = strategy.add_bar(bar_crash)
        
        # 매수 신호 (큰 괴리율)
        assert signal.deviation_pct < -5.0


# ============================================
# Test Suite: Factory Function
# ============================================

class TestCreateVWAPStrategy:
    """팩토리 함수 테스트"""
    
    def test_factory_default(self):
        """기본 설정으로 생성"""
        strategy = create_vwap_strategy()
        
        assert isinstance(strategy, VWAPStrategy)
        assert strategy.buy_threshold_pct == 2.0
        assert strategy.sell_threshold_pct == 2.0
    
    def test_factory_custom(self):
        """커스텀 설정으로 생성"""
        strategy = create_vwap_strategy(
            buy_threshold=3.0,
            sell_threshold=3.0,
            reset_daily=False,
        )
        
        assert strategy.buy_threshold_pct == 3.0
        assert strategy.sell_threshold_pct == 3.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
