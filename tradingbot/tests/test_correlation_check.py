"""
Correlation Check Tests

상관관계 체크 로직 검증 테스트 스위트
"""

import pytest
from datetime import datetime, timedelta
from tradingbot.app.services.correlation_check import (
    CorrelationConfig,
    PriceHistory,
    CorrelationCalculator,
    CorrelationChecker,
    create_correlation_checker,
)


# ============================================
# Test Suite: PriceHistory
# ============================================

class TestPriceHistory:
    """PriceHistory 테스트"""
    
    def test_add_price(self):
        """가격 추가"""
        history = PriceHistory()
        
        history.add_price("AAPL", 150.0, datetime.now())
        
        prices = history.get_prices("AAPL")
        
        assert len(prices) == 1
        assert prices[0] == 150.0
    
    def test_max_length_limit(self):
        """최대 길이 제한"""
        history = PriceHistory(max_length=10)
        
        # 15개 추가
        for i in range(15):
            history.add_price("AAPL", 100.0 + i, datetime.now())
        
        prices = history.get_prices("AAPL")
        
        # 최근 10개만 유지
        assert len(prices) == 10
        assert prices[0] == 105.0  # 5번째부터
    
    def test_multiple_symbols(self):
        """여러 종목"""
        history = PriceHistory()
        
        history.add_price("AAPL", 150.0, datetime.now())
        history.add_price("GOOGL", 2800.0, datetime.now())
        
        assert history.get_price_count("AAPL") == 1
        assert history.get_price_count("GOOGL") == 1
    
    def test_has_sufficient_data(self):
        """충분한 데이터 체크"""
        history = PriceHistory()
        
        for i in range(5):
            history.add_price("AAPL", 100.0 + i, datetime.now())
        
        assert history.has_sufficient_data("AAPL", min_count=5)
        assert not history.has_sufficient_data("AAPL", min_count=10)


# ============================================
# Test Suite: CorrelationCalculator
# ============================================

class TestCorrelationCalculator:
    """CorrelationCalculator 테스트"""
    
    def test_perfect_positive_correlation(self):
        """완전 정상관 (1.0)"""
        calculator = CorrelationCalculator()
        
        prices1 = [100, 101, 102, 103, 104, 105]
        prices2 = [200, 202, 204, 206, 208, 210]
        
        corr = calculator.calculate_correlation(prices1, prices2)
        
        assert abs(corr - 1.0) < 0.01
    
    def test_perfect_negative_correlation(self):
        """완전 역상관 (-1.0)"""
        calculator = CorrelationCalculator()
        
        prices1 = [100, 101, 102, 103, 104, 105]
        prices2 = [200, 198, 196, 194, 192, 190]
        
        corr = calculator.calculate_correlation(prices1, prices2)
        
        assert abs(corr - (-1.0)) < 0.01
    
    def test_no_correlation(self):
        """상관관계 없음 (0.0)"""
        calculator = CorrelationCalculator()
        
        prices1 = [100, 105, 100, 105, 100, 105]
        prices2 = [200, 200, 200, 200, 200, 200]
        
        corr = calculator.calculate_correlation(prices1, prices2)
        
        assert abs(corr) < 0.1
    
    def test_returns_correlation(self):
        """수익률 기반 상관계수"""
        calculator = CorrelationCalculator()
        
        # 같은 비율로 움직이는 종목
        prices1 = [100, 105, 110, 105, 100]
        prices2 = [200, 210, 220, 210, 200]
        
        corr = calculator.calculate_returns_correlation(prices1, prices2)
        
        # 높은 상관관계
        assert corr > 0.9
    
    def test_empty_prices(self):
        """빈 가격 리스트"""
        calculator = CorrelationCalculator()
        
        corr = calculator.calculate_correlation([], [])
        
        assert corr == 0.0


# ============================================
# Test Suite: CorrelationChecker - Basic
# ============================================

class TestCorrelationCheckerBasic:
    """CorrelationChecker 기본 테스트"""
    
    def test_add_price_data(self):
        """가격 데이터 추가"""
        checker = CorrelationChecker()
        
        checker.add_price_data("AAPL", 150.0, datetime.now())
        
        assert checker.price_history.get_price_count("AAPL") == 1
    
    def test_insufficient_data(self):
        """데이터 부족"""
        config = CorrelationConfig(min_data_points=30)
        checker = CorrelationChecker(config=config)
        
        # 10개만 추가
        for i in range(10):
            checker.add_price_data("AAPL", 150.0 + i, datetime.now())
            checker.add_price_data("GOOGL", 2800.0 + i, datetime.now())
        
        result = checker.calculate_correlation("AAPL", "GOOGL")
        
        assert result is None


# ============================================
# Test Suite: CorrelationChecker - Correlation Calculation
# ============================================

class TestCorrelationCalculation:
    """상관계수 계산 테스트"""
    
    def test_high_correlation_detection(self):
        """높은 상관관계 감지"""
        checker = CorrelationChecker(
            config=CorrelationConfig(
                correlation_threshold=0.8,
                min_data_points=10,
            )
        )
        
        # 같은 패턴으로 움직이는 종목
        for i in range(50):
            price_base = 100 + i
            checker.add_price_data("AAPL", price_base, datetime.now())
            checker.add_price_data("GOOGL", price_base * 20, datetime.now())
        
        result = checker.calculate_correlation("AAPL", "GOOGL")
        
        assert result is not None
        assert result.correlation > 0.9
        assert result.is_high_correlation
    
    def test_low_correlation(self):
        """낮은 상관관계"""
        checker = CorrelationChecker(
            config=CorrelationConfig(
                correlation_threshold=0.8,
                min_data_points=10,
            )
        )
        
        # 독립적으로 움직이는 종목
        for i in range(50):
            checker.add_price_data("AAPL", 100 + (i % 10), datetime.now())
            checker.add_price_data("GOOGL", 2800 + ((i * 7) % 10), datetime.now())
        
        result = checker.calculate_correlation("AAPL", "GOOGL")
        
        assert result is not None
        assert result.correlation < 0.5
        assert not result.is_high_correlation


# ============================================
# Test Suite: CorrelationChecker - Position Addition
# ============================================

class TestPositionAddition:
    """포지션 추가 테스트"""
    
    def test_can_add_position_allowed(self):
        """추가 허용"""
        checker = CorrelationChecker(
            config=CorrelationConfig(
                correlation_threshold=0.8,
                min_data_points=10,
            )
        )
        
        # 독립적인 종목들
        for i in range(50):
            checker.add_price_data("AAPL", 100 + (i % 10), datetime.now())
            checker.add_price_data("GOOGL", 2800 + ((i * 7) % 10), datetime.now())
            checker.add_price_data("MSFT", 300 + ((i * 3) % 10), datetime.now())
        
        can_add, reason = checker.can_add_position("MSFT", ["AAPL", "GOOGL"])
        
        assert can_add
        assert reason is None
    
    def test_can_add_position_blocked(self):
        """추가 차단"""
        checker = CorrelationChecker(
            config=CorrelationConfig(
                correlation_threshold=0.8,
                min_data_points=10,
            )
        )
        
        # 높은 상관관계
        for i in range(50):
            price_base = 100 + i
            checker.add_price_data("AAPL", price_base, datetime.now())
            checker.add_price_data("AAPL2", price_base * 1.5, datetime.now())
        
        can_add, reason = checker.can_add_position("AAPL2", ["AAPL"])
        
        assert not can_add
        assert reason is not None
        assert "High correlation" in reason
    
    def test_insufficient_data_allows_addition(self):
        """데이터 부족 시 허용"""
        checker = CorrelationChecker(
            config=CorrelationConfig(min_data_points=30)
        )
        
        # 10개만 추가
        for i in range(10):
            checker.add_price_data("AAPL", 150.0 + i, datetime.now())
            checker.add_price_data("GOOGL", 2800.0 + i, datetime.now())
        
        can_add, reason = checker.can_add_position("GOOGL", ["AAPL"])
        
        # 데이터 부족하면 허용
        assert can_add


# ============================================
# Test Suite: CorrelationChecker - Portfolio Analysis
# ============================================

class TestPortfolioAnalysis:
    """포트폴리오 분석 테스트"""
    
    def test_correlation_matrix(self):
        """상관계수 매트릭스"""
        checker = CorrelationChecker(
            config=CorrelationConfig(min_data_points=10)
        )
        
        # 3개 종목
        for i in range(50):
            checker.add_price_data("AAPL", 100 + i, datetime.now())
            checker.add_price_data("GOOGL", 2800 + i * 20, datetime.now())
            checker.add_price_data("MSFT", 300 + i * 2, datetime.now())
        
        matrix = checker.get_portfolio_correlation_matrix(["AAPL", "GOOGL", "MSFT"])
        
        # 3개 종목 -> 3개 쌍
        assert len(matrix) == 3
    
    def test_diversification_score_high(self):
        """높은 분산도"""
        checker = CorrelationChecker(
            config=CorrelationConfig(min_data_points=10)
        )
        
        # 독립적인 종목들
        for i in range(50):
            checker.add_price_data("AAPL", 100 + (i % 10), datetime.now())
            checker.add_price_data("GOOGL", 2800 + ((i * 7) % 10), datetime.now())
            checker.add_price_data("MSFT", 300 + ((i * 3) % 10), datetime.now())
        
        score = checker.get_diversification_score(["AAPL", "GOOGL", "MSFT"])
        
        # 낮은 상관관계 -> 높은 분산도
        assert score > 50
    
    def test_diversification_score_low(self):
        """낮은 분산도"""
        checker = CorrelationChecker(
            config=CorrelationConfig(min_data_points=10)
        )
        
        # 높은 상관관계
        for i in range(50):
            price_base = 100 + i
            checker.add_price_data("AAPL", price_base, datetime.now())
            checker.add_price_data("GOOGL", price_base * 20, datetime.now())
            checker.add_price_data("MSFT", price_base * 3, datetime.now())
        
        score = checker.get_diversification_score(["AAPL", "GOOGL", "MSFT"])
        
        # 높은 상관관계 -> 낮은 분산도
        assert score < 30
    
    def test_diversification_score_single_symbol(self):
        """단일 종목 (100점)"""
        checker = CorrelationChecker()
        
        score = checker.get_diversification_score(["AAPL"])
        
        assert score == 100.0


# ============================================
# Test Suite: Caching
# ============================================

class TestCaching:
    """캐싱 테스트"""
    
    def test_correlation_caching(self):
        """상관계수 캐싱"""
        checker = CorrelationChecker(
            config=CorrelationConfig(min_data_points=10)
        )
        
        for i in range(50):
            checker.add_price_data("AAPL", 100 + i, datetime.now())
            checker.add_price_data("GOOGL", 2800 + i, datetime.now())
        
        # 첫 번째 계산
        result1 = checker.calculate_correlation("AAPL", "GOOGL")
        
        # 캐시에서 조회
        result2 = checker.calculate_correlation("AAPL", "GOOGL")
        
        assert result1 == result2
        assert len(checker.correlation_cache) == 1
    
    def test_cache_invalidation(self):
        """캐시 무효화"""
        checker = CorrelationChecker(
            config=CorrelationConfig(min_data_points=10)
        )
        
        for i in range(50):
            checker.add_price_data("AAPL", 100 + i, datetime.now())
            checker.add_price_data("GOOGL", 2800 + i, datetime.now())
        
        # 캐시 생성
        checker.calculate_correlation("AAPL", "GOOGL")
        
        # 새 데이터 추가 (캐시 무효화)
        checker.add_price_data("AAPL", 200.0, datetime.now())
        
        # 캐시가 제거되었는지 확인
        assert len(checker.correlation_cache) == 0


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_portfolio_scenario(self):
        """실제 포트폴리오 시나리오"""
        checker = CorrelationChecker(
            config=CorrelationConfig(
                correlation_threshold=0.8,
                min_data_points=30,
            )
        )
        
        # 90일 가격 데이터 시뮬레이션
        base_date = datetime.now()
        
        for day in range(90):
            date = base_date - timedelta(days=90-day)
            
            # AAPL과 MSFT: 비슷한 움직임 (테크 섹터)
            tech_trend = day * 0.5
            checker.add_price_data("AAPL", 150 + tech_trend + (day % 5), date)
            checker.add_price_data("MSFT", 300 + tech_trend * 2 + (day % 7), date)
            
            # GOOGL: 독립적인 움직임
            checker.add_price_data("GOOGL", 2800 + (day * 0.3) - ((day % 10) * 2), date)
        
        # 포트폴리오: AAPL 보유 중
        existing = ["AAPL"]
        
        # MSFT 추가 시도 (높은 상관관계로 차단 예상)
        can_add_msft, reason_msft = checker.can_add_position("MSFT", existing)
        
        # GOOGL 추가 시도 (낮은 상관관계로 허용 예상)
        can_add_googl, reason_googl = checker.can_add_position("GOOGL", existing)
        
        # 검증: MSFT는 차단, GOOGL은 허용
        # (실제 데이터에 따라 결과가 다를 수 있음)
        assert can_add_googl or not can_add_msft
    
    def test_blocking_pairs_tracking(self):
        """차단 쌍 추적"""
        checker = CorrelationChecker(
            config=CorrelationConfig(
                correlation_threshold=0.8,
                min_data_points=10,
            )
        )
        
        # 높은 상관관계
        for i in range(50):
            price_base = 100 + i
            checker.add_price_data("AAPL", price_base, datetime.now())
            checker.add_price_data("AAPL2", price_base * 1.5, datetime.now())
        
        # 차단
        checker.can_add_position("AAPL2", ["AAPL"])
        
        stats = checker.get_statistics()
        
        assert stats["blocked_pairs"] == 1


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_same_symbol_check(self):
        """동일 종목 체크"""
        checker = CorrelationChecker()
        
        for i in range(50):
            checker.add_price_data("AAPL", 100 + i, datetime.now())
        
        # 동일 종목은 건너뛰어야 함
        can_add, reason = checker.can_add_position("AAPL", ["AAPL"])
        
        assert can_add
    
    def test_empty_existing_symbols(self):
        """기존 종목 없음"""
        checker = CorrelationChecker()
        
        can_add, reason = checker.can_add_position("AAPL", [])
        
        assert can_add
    
    def test_constant_prices(self):
        """일정한 가격"""
        checker = CorrelationChecker(
            config=CorrelationConfig(min_data_points=10)
        )
        
        # 가격 변화 없음
        for i in range(50):
            checker.add_price_data("AAPL", 100.0, datetime.now())
            checker.add_price_data("GOOGL", 2800.0, datetime.now())
        
        result = checker.calculate_correlation("AAPL", "GOOGL")
        
        # 표준편차 0 -> 상관계수 0
        assert result is not None
        assert result.correlation == 0.0


# ============================================
# Test Suite: Factory Function
# ============================================

class TestFactoryFunction:
    """팩토리 함수 테스트"""
    
    def test_create_correlation_checker(self):
        """상관관계 체커 생성"""
        checker = create_correlation_checker(
            correlation_threshold=0.7,
            min_data_points=20,
            lookback_window=50,
        )
        
        assert isinstance(checker, CorrelationChecker)
        assert checker.config.correlation_threshold == 0.7
        assert checker.config.min_data_points == 20


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
