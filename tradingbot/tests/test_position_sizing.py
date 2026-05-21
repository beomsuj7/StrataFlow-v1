"""
Position Sizing (Kelly Criterion) Tests

켈리 공식 기반 포지션 크기 계산 검증 테스트 스위트
"""

import pytest
from decimal import Decimal
from tradingbot.app.services.position_sizing import (
    KellyMode,
    TradingStatistics,
    KellyConfig,
    PositionSizeResult,
    KellyCriterionCalculator,
    DynamicKellyCalculator,
    create_kelly_calculator,
)


# ============================================
# Test Suite: TradingStatistics
# ============================================

class TestTradingStatistics:
    """TradingStatistics 테스트"""
    
    def test_win_rate_calculation(self):
        """승률 계산"""
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            total_profit=6000.0,
            total_loss=-4000.0,
        )
        
        assert stats.win_rate == 60.0
    
    def test_average_win(self):
        """평균 수익"""
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=50,
            losing_trades=50,
            total_profit=10000.0,
            total_loss=-5000.0,
        )
        
        assert stats.average_win == 200.0  # 10000 / 50
    
    def test_average_loss(self):
        """평균 손실"""
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=50,
            losing_trades=50,
            total_profit=10000.0,
            total_loss=-5000.0,
        )
        
        assert stats.average_loss == 100.0  # 5000 / 50
    
    def test_risk_reward_ratio(self):
        """손익비"""
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=50,
            losing_trades=50,
            total_profit=10000.0,
            total_loss=-5000.0,
        )
        
        assert stats.risk_reward_ratio == 2.0  # 200 / 100


# ============================================
# Test Suite: KellyCriterionCalculator - Kelly Fraction
# ============================================

class TestKellyFraction:
    """켈리 비율 계산 테스트"""
    
    def test_positive_kelly_fraction(self):
        """양수 켈리 비율"""
        calculator = KellyCriterionCalculator()
        
        # 승률 60%, 손익비 2:1
        kelly = calculator.calculate_kelly_fraction(
            win_rate=60.0,
            risk_reward_ratio=2.0,
        )
        
        # f* = (2*0.6 - 0.4) / 2 = 0.4
        assert abs(kelly - 0.4) < 0.01
    
    def test_negative_kelly_fraction(self):
        """음수 켈리 비율 (베팅 불리)"""
        calculator = KellyCriterionCalculator()
        
        # 승률 30%, 손익비 1:1 (불리한 조건)
        kelly = calculator.calculate_kelly_fraction(
            win_rate=30.0,
            risk_reward_ratio=1.0,
        )
        
        # 음수는 0 반환
        assert kelly == 0.0
    
    def test_high_win_rate_low_rr(self):
        """높은 승률, 낮은 손익비"""
        calculator = KellyCriterionCalculator()
        
        # 승률 80%, 손익비 0.5:1
        kelly = calculator.calculate_kelly_fraction(
            win_rate=80.0,
            risk_reward_ratio=0.5,
        )
        
        # f* = (0.5*0.8 - 0.2) / 0.5 = 0.4
        assert abs(kelly - 0.4) < 0.01
    
    def test_low_win_rate_high_rr(self):
        """낮은 승률, 높은 손익비"""
        calculator = KellyCriterionCalculator()
        
        # 승률 40%, 손익비 3:1
        kelly = calculator.calculate_kelly_fraction(
            win_rate=40.0,
            risk_reward_ratio=3.0,
        )
        
        # f* = (3*0.4 - 0.6) / 3 = 0.2
        assert abs(kelly - 0.2) < 0.01


# ============================================
# Test Suite: KellyCriterionCalculator - Position Sizing
# ============================================

class TestPositionSizing:
    """포지션 크기 계산 테스트"""
    
    def test_insufficient_trade_data(self):
        """거래 데이터 부족"""
        config = KellyConfig(min_trades_required=30)
        calculator = KellyCriterionCalculator(config=config)
        
        stats = TradingStatistics(
            total_trades=10,  # 부족
            winning_trades=6,
            losing_trades=4,
            total_profit=600.0,
            total_loss=-400.0,
        )
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        assert result.confidence_level == "low"
        assert result.actual_size == config.min_position_size
    
    def test_full_kelly_mode(self):
        """Full Kelly 모드"""
        config = KellyConfig(
            mode=KellyMode.FULL,
            min_position_size=0.01,
            max_position_size=0.50,
        )
        
        calculator = KellyCriterionCalculator(config=config)
        
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            total_profit=12000.0,  # 평균 200
            total_loss=-4000.0,  # 평균 100
        )
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        # 승률 60%, 손익비 2.0 -> Kelly 0.4
        assert abs(result.kelly_fraction - 0.4) < 0.01
        assert abs(result.recommended_size - 0.4) < 0.01  # Full Kelly
    
    def test_half_kelly_mode(self):
        """Half Kelly 모드 (권장)"""
        config = KellyConfig(mode=KellyMode.HALF)
        calculator = KellyCriterionCalculator(config=config)
        
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            total_profit=12000.0,
            total_loss=-4000.0,
        )
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        # Half Kelly = 0.4 * 0.5 = 0.2
        assert abs(result.recommended_size - 0.2) < 0.01
    
    def test_quarter_kelly_mode(self):
        """Quarter Kelly 모드 (보수적)"""
        config = KellyConfig(mode=KellyMode.QUARTER)
        calculator = KellyCriterionCalculator(config=config)
        
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            total_profit=12000.0,
            total_loss=-4000.0,
        )
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        # Quarter Kelly = 0.4 * 0.25 = 0.1
        assert abs(result.recommended_size - 0.1) < 0.01
    
    def test_max_position_size_limit(self):
        """최대 포지션 크기 제한"""
        config = KellyConfig(
            mode=KellyMode.FULL,
            max_position_size=0.25,
        )
        
        calculator = KellyCriterionCalculator(config=config)
        
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=80,
            losing_trades=20,
            total_profit=32000.0,  # 평균 400
            total_loss=-2000.0,  # 평균 100
        )
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        # 켈리 비율이 높아도 최대 25%로 제한
        assert result.actual_size == 0.25
    
    def test_capital_to_risk_calculation(self):
        """투입 자본 계산"""
        calculator = KellyCriterionCalculator()
        
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            total_profit=12000.0,
            total_loss=-4000.0,
        )
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        # Half Kelly 0.2 * 10000 = 2000
        assert abs(result.capital_to_risk - Decimal("2000")) < 1


# ============================================
# Test Suite: KellyCriterionCalculator - Trade Recording
# ============================================

class TestTradeRecording:
    """거래 기록 테스트"""
    
    def test_record_winning_trade(self):
        """수익 거래 기록"""
        calculator = KellyCriterionCalculator()
        
        calculator.record_trade(profit=100.0)
        
        stats = calculator.get_statistics()
        
        assert stats.total_trades == 1
        assert stats.winning_trades == 1
        assert stats.total_profit == 100.0
    
    def test_record_losing_trade(self):
        """손실 거래 기록"""
        calculator = KellyCriterionCalculator()
        
        calculator.record_trade(profit=-50.0)
        
        stats = calculator.get_statistics()
        
        assert stats.total_trades == 1
        assert stats.losing_trades == 1
        assert stats.total_loss == -50.0
    
    def test_multiple_trades(self):
        """여러 거래 기록"""
        calculator = KellyCriterionCalculator()
        
        # 10개 거래 (6승 4패)
        for _ in range(6):
            calculator.record_trade(profit=200.0)
        
        for _ in range(4):
            calculator.record_trade(profit=-100.0)
        
        stats = calculator.get_statistics()
        
        assert stats.total_trades == 10
        assert stats.win_rate == 60.0
        assert stats.risk_reward_ratio == 2.0


# ============================================
# Test Suite: DynamicKellyCalculator
# ============================================

class TestDynamicKellyCalculator:
    """동적 켈리 계산기 테스트"""
    
    def test_recent_trade_window(self):
        """최근 거래 윈도우"""
        calculator = DynamicKellyCalculator(recent_trade_window=10)
        
        # 초기 20개 거래 (승률 50%)
        for _ in range(10):
            calculator.record_trade(profit=100.0)
        for _ in range(10):
            calculator.record_trade(profit=-100.0)
        
        # 최근 10개 거래 (승률 80%)
        for _ in range(8):
            calculator.record_trade(profit=100.0)
        for _ in range(2):
            calculator.record_trade(profit=-100.0)
        
        stats = calculator.get_statistics()
        
        # 최근 10개만 반영
        assert stats.total_trades == 10
        assert stats.win_rate == 80.0


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_profitable_strategy(self):
        """실제 수익성 전략 시나리오"""
        calculator = KellyCriterionCalculator(
            config=KellyConfig(mode=KellyMode.HALF)
        )
        
        # 100개 거래 시뮬레이션
        # 승률 55%, 손익비 2:1
        for _ in range(55):
            calculator.record_trade(profit=200.0)
        
        for _ in range(45):
            calculator.record_trade(profit=-100.0)
        
        stats = calculator.get_statistics()
        
        assert abs(stats.win_rate - 55.0) < 0.01
        assert abs(stats.risk_reward_ratio - 2.0) < 0.01
        
        # 포지션 크기 계산
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=100000.0,
        )
        
        # 켈리 비율: (2*0.55 - 0.45) / 2 = 0.325
        # Half Kelly: 0.325 * 0.5 = 0.1625
        assert result.actual_size > 0.1
        assert result.capital_to_risk > 10000.0
    
    def test_realistic_losing_strategy(self):
        """실제 손실 전략 시나리오"""
        calculator = KellyCriterionCalculator()
        
        # 승률 40%, 손익비 1:1 (손실 전략)
        for _ in range(40):
            calculator.record_trade(profit=100.0)
        
        for _ in range(60):
            calculator.record_trade(profit=-100.0)
        
        stats = calculator.get_statistics()
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        # 켈리 비율이 음수 -> 최소 포지션
        assert result.kelly_fraction == 0.0
        # recommended_size is 0.0 but actual_size is clamped to min_position_size
        assert result.recommended_size == 0.0
        assert result.actual_size >= result.recommended_size
    
    def test_high_confidence_scenario(self):
        """높은 신뢰도 시나리오"""
        calculator = KellyCriterionCalculator()
        
        # 150개 거래, 승률 60%, 손익비 2.5:1
        for _ in range(90):
            calculator.record_trade(profit=250.0)
        
        for _ in range(60):
            calculator.record_trade(profit=-100.0)
        
        stats = calculator.get_statistics()
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=50000.0,
        )
        
        # 높은 신뢰도
        assert result.confidence_level == "high"
        assert stats.total_trades >= 100
        assert stats.win_rate >= 55
        assert stats.risk_reward_ratio >= 2.0


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_zero_win_rate(self):
        """승률 0%"""
        calculator = KellyCriterionCalculator()
        
        kelly = calculator.calculate_kelly_fraction(
            win_rate=0.0,
            risk_reward_ratio=2.0,
        )
        
        assert kelly == 0.0
    
    def test_zero_risk_reward(self):
        """손익비 0"""
        calculator = KellyCriterionCalculator()
        
        kelly = calculator.calculate_kelly_fraction(
            win_rate=60.0,
            risk_reward_ratio=0.0,
        )
        
        assert kelly == 0.0
    
    def test_100_percent_win_rate(self):
        """승률 100%"""
        calculator = KellyCriterionCalculator()
        
        kelly = calculator.calculate_kelly_fraction(
            win_rate=100.0,
            risk_reward_ratio=1.0,
        )
        
        # f* = (1*1.0 - 0) / 1 = 1.0
        assert abs(kelly - 1.0) < 0.01
    
    def test_no_trades(self):
        """거래 기록 없음"""
        calculator = KellyCriterionCalculator()
        
        stats = calculator.get_statistics()
        
        assert stats.total_trades == 0
        assert stats.win_rate == 0.0
    
    def test_custom_mode(self):
        """커스텀 모드"""
        config = KellyConfig(
            mode=KellyMode.CUSTOM,
            custom_fraction=0.3,
        )
        
        calculator = KellyCriterionCalculator(config=config)
        
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            total_profit=12000.0,
            total_loss=-4000.0,
        )
        
        result = calculator.calculate_position_size(
            statistics=stats,
            account_balance=10000.0,
        )
        
        # Custom 30% = 0.4 * 0.3 = 0.12
        assert abs(result.recommended_size - 0.12) < 0.01


# ============================================
# Test Suite: Factory Function
# ============================================

class TestFactoryFunction:
    """팩토리 함수 테스트"""
    
    def test_create_standard_calculator(self):
        """표준 계산기 생성"""
        calculator = create_kelly_calculator(mode=KellyMode.HALF)
        
        assert isinstance(calculator, KellyCriterionCalculator)
        assert not isinstance(calculator, DynamicKellyCalculator)
    
    def test_create_dynamic_calculator(self):
        """동적 계산기 생성"""
        calculator = create_kelly_calculator(
            mode=KellyMode.QUARTER,
            dynamic=True,
        )
        
        assert isinstance(calculator, DynamicKellyCalculator)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
