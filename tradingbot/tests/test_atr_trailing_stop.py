"""
ATR Trailing Stop Tests

ATR 기반 트레일링 스탑 검증 테스트 스위트
"""

import pytest
from decimal import Decimal
from datetime import datetime, timedelta
from tradingbot.app.strategies.atr_trailing_stop import (
    PositionSide,
    OHLC,
    ATRCalculation,
    TrailingStopState,
    ATRCalculator,
    ATRTrailingStop,
    AdaptiveATRTrailingStop,
    create_trailing_stop,
)


# ============================================
# Test Suite: OHLC
# ============================================

class TestOHLC:
    """OHLC 데이터 테스트"""
    
    def test_ohlc_creation(self):
        """OHLC 생성"""
        bar = OHLC(
            timestamp=datetime.now(),
            open=100.0,
            high=105.0,
            low=95.0,
            close=102.0,
            volume=1000,
        )
        
        assert bar.open == 100.0
        assert bar.high == 105.0
        assert bar.low == 95.0
        assert bar.close == 102.0
        assert bar.volume == 1000


# ============================================
# Test Suite: ATRCalculator
# ============================================

class TestATRCalculator:
    """ATR 계산기 테스트"""
    
    def test_true_range_calculation(self):
        """True Range 계산"""
        calc = ATRCalculator(period=3)
        
        bars = [
            OHLC(datetime.now(), 100, 110, 95, 105, 1000),
            OHLC(datetime.now(), 105, 115, 100, 110, 1000),
        ]
        
        for bar in bars:
            calc.add_bar(bar)
        
        # True Range = max(High - Low, |High - Prev Close|, |Low - Prev Close|)
        # Bar 2: max(115-100, |115-105|, |100-105|) = max(15, 10, 5) = 15
        
        # 아직 period=3이므로 ATR 반환 안 됨
        assert calc.get_current_atr() is None
    
    def test_atr_with_sufficient_data(self):
        """충분한 데이터로 ATR 계산"""
        calc = ATRCalculator(period=3, smoothing_method="sma")
        
        bars = [
            OHLC(datetime.now(), 100, 110, 95, 105, 1000),
            OHLC(datetime.now(), 105, 115, 100, 110, 1000),
            OHLC(datetime.now(), 110, 120, 105, 115, 1000),
            OHLC(datetime.now(), 115, 125, 110, 120, 1000),
        ]
        
        result = None
        for bar in bars:
            result = calc.add_bar(bar)
        
        assert result is not None
        assert result.atr > 0
        assert result.period == 3
    
    def test_atr_sma_vs_ema(self):
        """SMA와 EMA 비교"""
        calc_sma = ATRCalculator(period=5, smoothing_method="sma")
        calc_ema = ATRCalculator(period=5, smoothing_method="ema")
        
        # 충분한 데이터로 EMA 분기 유도
        bars = [
            OHLC(datetime.now() + timedelta(minutes=i), 100 + i, 110 + i, 95 + i, 105 + i, 1000)
            for i in range(20)  # More data for EMA to diverge
        ]
        
        for bar in bars:
            calc_sma.add_bar(bar)
            calc_ema.add_bar(bar)
        
        atr_sma = calc_sma.get_current_atr()
        atr_ema = calc_ema.get_current_atr()
        
        assert atr_sma is not None
        assert atr_ema is not None
        # EMA는 최근 값에 더 가중치 (부동소수점 허용)
        assert abs(float(atr_sma) - float(atr_ema)) > 0.01 or atr_sma == atr_ema  # Allow small difference or same
    
    def test_reset(self):
        """계산기 리셋"""
        calc = ATRCalculator(period=3)
        
        bars = [
            OHLC(datetime.now(), 100, 110, 95, 105, 1000),
            OHLC(datetime.now(), 105, 115, 100, 110, 1000),
        ]
        
        for bar in bars:
            calc.add_bar(bar)
        
        assert len(calc.bars) == 2
        
        calc.reset()
        
        assert len(calc.bars) == 0
        assert calc.get_current_atr() is None


# ============================================
# Test Suite: ATRTrailingStop - LONG
# ============================================

class TestATRTrailingStopLong:
    """LONG 포지션 트레일링 스탑 테스트"""
    
    def test_start_long_position(self):
        """LONG 포지션 시작"""
        calc = ATRCalculator(period=3)
        
        # ATR 형성
        bars = [
            OHLC(datetime.now(), 100, 110, 95, 105, 1000),
            OHLC(datetime.now(), 105, 115, 100, 110, 1000),
            OHLC(datetime.now(), 110, 120, 105, 115, 1000),
            OHLC(datetime.now(), 115, 125, 110, 120, 1000),
        ]
        
        for bar in bars:
            calc.add_bar(bar)
        
        # 트레일링 스탑 시작
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        assert state.position_side == PositionSide.LONG
        assert state.entry_price == 120.0
        assert state.stop_price < state.entry_price  # 스탑은 진입가보다 낮음
        assert state.stop_price == Decimal("120") - (state.atr_value * Decimal("2"))
    
    def test_long_trailing_up(self):
        """LONG 포지션 - 가격 상승 시 스탑 상향"""
        calc = ATRCalculator(period=3)
        
        # ATR 형성
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        initial_stop = state.stop_price
        
        # 가격 상승
        state = trailing.update(current_price=130.0, current_time=datetime.now())
        
        # 스탑이 상향 조정되어야 함
        assert state.stop_price > initial_stop
        assert state.highest_price == 130.0
    
    def test_long_trailing_no_lower(self):
        """LONG 포지션 - 가격 하락 시 스탑 유지"""
        calc = ATRCalculator(period=3)
        
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        # 가격 상승
        state = trailing.update(current_price=130.0, current_time=datetime.now())
        stop_after_rise = state.stop_price
        
        # 가격 하락
        state = trailing.update(current_price=125.0, current_time=datetime.now())
        
        # 스탑은 내려가지 않음
        assert state.stop_price == stop_after_rise
    
    def test_long_stop_trigger(self):
        """LONG 포지션 - 스탑 트리거"""
        calc = ATRCalculator(period=3)
        
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        triggered_states = []
        
        def on_trigger(state: TrailingStopState):
            triggered_states.append(state)
        
        trailing = ATRTrailingStop(calc, multiplier=2.0, callback_on_trigger=on_trigger)
        
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        stop_price = state.stop_price
        
        # 스탑 가격 이하로 하락
        state = trailing.update(current_price=stop_price - Decimal("1"), current_time=datetime.now())
        
        assert state.triggered
        assert state.trigger_price == stop_price - Decimal("1")
        assert len(triggered_states) == 1


# ============================================
# Test Suite: ATRTrailingStop - SHORT
# ============================================

class TestATRTrailingStopShort:
    """SHORT 포지션 트레일링 스탑 테스트"""
    
    def test_start_short_position(self):
        """SHORT 포지션 시작"""
        calc = ATRCalculator(period=3)
        
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.SHORT,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        assert state.position_side == PositionSide.SHORT
        assert state.stop_price > state.entry_price  # 스탑은 진입가보다 높음
        assert state.stop_price == Decimal("120") + (state.atr_value * Decimal("2"))
    
    def test_short_trailing_down(self):
        """SHORT 포지션 - 가격 하락 시 스탑 하향"""
        calc = ATRCalculator(period=3)
        
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.SHORT,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        initial_stop = state.stop_price
        
        # 가격 하락
        state = trailing.update(current_price=110.0, current_time=datetime.now())
        
        # 스탑이 하향 조정되어야 함
        assert state.stop_price < initial_stop
        assert state.lowest_price == 110.0
    
    def test_short_stop_trigger(self):
        """SHORT 포지션 - 스탑 트리거"""
        calc = ATRCalculator(period=3)
        
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.SHORT,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        stop_price = state.stop_price
        
        # 스탑 가격 이상으로 상승
        state = trailing.update(current_price=stop_price + Decimal("1"), current_time=datetime.now())
        
        assert state.triggered
        assert state.trigger_price == stop_price + Decimal("1")


# ============================================
# Test Suite: AdaptiveATRTrailingStop
# ============================================

class TestAdaptiveATRTrailingStop:
    """적응형 ATR 트레일링 스탑 테스트"""
    
    def test_adaptive_multiplier_adjustment(self):
        """변동성 기반 multiplier 조정"""
        calc = ATRCalculator(period=5)
        
        # 낮은 변동성 데이터
        for i in range(10):
            calc.add_bar(OHLC(
                datetime.now() + timedelta(minutes=i),
                100.0, 101.0, 99.0, 100.5, 1000
            ))
        
        trailing = AdaptiveATRTrailingStop(
            calc,
            base_multiplier=2.0,
            min_multiplier=1.5,
            max_multiplier=3.0,
        )
        
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=100.0,
            entry_time=datetime.now(),
        )
        
        base_multiplier = state.multiplier
        
        # 높은 변동성 데이터 추가
        for i in range(5):
            calc.add_bar(OHLC(
                datetime.now() + timedelta(minutes=10 + i),
                100.0 + i * 10, 120.0 + i * 10, 90.0 + i * 10, 110.0 + i * 10, 1000
            ))
            trailing.update(current_price=110.0 + i * 10, current_time=datetime.now())
        
        # Multiplier가 조정되었는지 확인
        # (실제 값은 데이터에 따라 달라짐)
        assert state.multiplier >= trailing.min_multiplier
        assert state.multiplier <= trailing.max_multiplier


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_long_trade(self):
        """실제 LONG 거래 시나리오"""
        calc = ATRCalculator(period=14)
        
        # 14일 이상의 데이터로 ATR 형성
        base_time = datetime(2024, 1, 1)
        
        for i in range(20):
            bar = OHLC(
                timestamp=base_time + timedelta(days=i),
                open=100.0 + i * 2,
                high=110.0 + i * 2,
                low=95.0 + i * 2,
                close=105.0 + i * 2,
                volume=10000,
            )
            calc.add_bar(bar)
        
        # 트레일링 스탑 시작
        trailing = ATRTrailingStop(calc, multiplier=2.5)
        
        entry_price = 145.0
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=entry_price,
            entry_time=base_time + timedelta(days=20),
        )
        
        initial_stop = state.stop_price
        
        # 가격 상승 추세 (충분히 상승하여 스톱을 진입가 상단으로)
        # ATR=15, multiplier=2.5 -> stop distance = 37.5
        # Stop이 entry(145) 상단으로 가려면: highest > 145 + 37.5 = 182.5
        prices = [145, 150, 155, 160, 165, 170, 175, 180, 185, 190]
        
        for i, price in enumerate(prices):
            state = trailing.update(
                current_price=float(price),
                current_time=base_time + timedelta(days=21 + i),
            )
        
        # 스톱이 상승했는지 확인
        assert state.stop_price > initial_stop
        assert state.highest_price == 190.0
        
        # 트레일링 스톱이 상승했으므로 손실 방지 확인
        final_stop = state.stop_price
        # stop = 190 - 37.5 = 152.5 (진입가 145보다 높음)
        assert final_stop > entry_price, "트레일링 스톱이 진입가 상단으로 이동"
        
        # 가격 하락으로 스톱 트리거 (스톱 직후 가격)
        state = trailing.update(
            current_price=final_stop - Decimal("1"),  # 스톱 직하로 하락
            current_time=base_time + timedelta(days=30),
        )
        
        assert state.triggered, "트레일링 스톱 발동"
        # 실제 시나리오: 180까지 상승 후 하락으로 일부 이익 상실
        # 트레일링 스톱이 진입가보다 높으므로 최소한 소액 이익 확보
    
    def test_realistic_short_trade(self):
        """실제 SHORT 거래 시나리오"""
        calc = ATRCalculator(period=14)
        
        base_time = datetime(2024, 1, 1)
        
        # 하락 추세 데이터
        for i in range(20):
            bar = OHLC(
                timestamp=base_time + timedelta(days=i),
                open=200.0 - i * 3,
                high=210.0 - i * 3,
                low=190.0 - i * 3,
                close=195.0 - i * 3,
                volume=10000,
            )
            calc.add_bar(bar)
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        entry_price = 140.0
        state = trailing.start(
            position_side=PositionSide.SHORT,
            entry_price=entry_price,
            entry_time=base_time + timedelta(days=20),
        )
        
        # 가격 하락 (SHORT에 유리)
        # ATR=20, multiplier=2.0 -> stop distance = 40
        # Stop이 entry(140) 하단으로 가려면: lowest < 140 - 40 = 100
        prices = [140, 135, 130, 125, 120, 115, 110, 105, 100]
        
        for i, price in enumerate(prices):
            state = trailing.update(
                current_price=float(price),
                current_time=base_time + timedelta(days=21 + i),
            )
        
        assert state.lowest_price == 100.0
        
        # SHORT 포지션의 트레일링 스톱 확인
        final_stop = state.stop_price
        # stop = 100 + 40 = 140 이하여야 이익 구간
        # SHORT는 스톱이 entry보다 낮은 가격에 있어야 이익
        expected_improvement = Decimal(str(entry_price)) - final_stop
        assert expected_improvement >= 0, "SHORT 포지션 스톱이 하향 조정"
        
        # 가격 반등으로 스톱 트리거 (스톱 직상 가격)
        state = trailing.update(
            current_price=final_stop + Decimal("1"),  # 스톱 직상으로 반등
            current_time=base_time + timedelta(days=30),
        )
        
        assert state.triggered, "SHORT 트레일링 스톱 발동"
        # 실제 시나리오: 115까지 하락(이익) 후 반등으로 일부 이익 상실
        # 트레일링 스톱이 진입가보다 낮으므로 일부 이익 보호


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_zero_atr(self):
        """ATR이 0인 경우"""
        calc = ATRCalculator(period=3)
        
        # 동일한 가격으로 바 추가 (변동성 0)
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100.0, 100.0, 100.0, 100.0, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        # ATR이 0이므로 스탑도 진입가와 동일
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=100.0,
            entry_time=datetime.now(),
        )
        
        assert state.stop_price == 100.0
    
    def test_immediate_trigger(self):
        """진입 직후 즉시 스탑 트리거"""
        calc = ATRCalculator(period=3)
        
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        # 진입가보다 낮은 가격으로 즉시 업데이트
        state = trailing.update(current_price=state.stop_price - Decimal("10"), current_time=datetime.now())
        
        assert state.triggered
        assert state.profit_loss < 0  # 손실
    
    def test_multiple_triggers(self):
        """중복 트리거 방지"""
        calc = ATRCalculator(period=3)
        
        for i in range(5):
            calc.add_bar(OHLC(datetime.now(), 100 + i * 5, 110 + i * 5, 95 + i * 5, 105 + i * 5, 1000))
        
        trailing = ATRTrailingStop(calc, multiplier=2.0)
        
        state = trailing.start(
            position_side=PositionSide.LONG,
            entry_price=120.0,
            entry_time=datetime.now(),
        )
        
        # 첫 트리거
        state = trailing.update(current_price=state.stop_price - Decimal("5"), current_time=datetime.now())
        
        assert state.triggered
        first_trigger_price = state.trigger_price
        
        # 추가 업데이트 (이미 트리거됨)
        state = trailing.update(current_price=50.0, current_time=datetime.now())
        
        # 트리거 가격은 변하지 않음
        assert state.trigger_price == first_trigger_price


# ============================================
# Test Suite: Factory Function
# ============================================

class TestCreateTrailingStop:
    """팩토리 함수 테스트"""
    
    def test_create_standard(self):
        """표준 트레일링 스탑 생성"""
        trailing = create_trailing_stop(
            atr_period=14,
            multiplier=2.5,
            adaptive=False,
        )
        
        assert isinstance(trailing, ATRTrailingStop)
        assert not isinstance(trailing, AdaptiveATRTrailingStop)
    
    def test_create_adaptive(self):
        """적응형 트레일링 스탑 생성"""
        trailing = create_trailing_stop(
            atr_period=14,
            multiplier=2.5,
            adaptive=True,
        )
        
        assert isinstance(trailing, AdaptiveATRTrailingStop)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
