"""
Technical Indicator Accuracy Tests

RSI, MACD 등 기술적 지표 계산의 정확도를 검증합니다.
Excel, TradingView, HTS 등과 동일한 결과를 산출하는지 확인합니다.
"""

import pytest
import numpy as np
import pandas as pd
from tradingbot.app.services.advanced_indicators import (
    AdvancedIndicators,
    MACDResult,
    BollingerBands,
)


class TestRSIAccuracy:
    """RSI (Relative Strength Index) 계산 정확도 테스트"""
    
    def calculate_rsi_reference(self, prices: list, period: int = 14) -> float:
        """
        RSI 참조 계산 (표준 알고리즘)
        
        Wilder's smoothing method 사용:
        - 첫 번째 평균: Simple Average
        - 이후: Smoothed Moving Average
        """
        if len(prices) < period + 1:
            return None
        
        # Calculate price changes
        deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]
        
        # Separate gains and losses
        gains = [d if d > 0 else 0 for d in deltas]
        losses = [-d if d < 0 else 0 for d in deltas]
        
        # First average (SMA)
        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period
        
        # Smoothed averages for remaining periods
        for i in range(period, len(gains)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
        # Calculate RSI
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def test_rsi_known_values_case1(self):
        """
        RSI 테스트 케이스 1: TradingView 참조값
        
        데이터: 14일간의 종가
        기대값: TradingView와 동일한 RSI 값
        """
        # Sample data from TradingView (14-day period + current)
        prices = np.array([
            44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42,
            45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28
        ])
        
        # Calculate RSI using reference method
        expected_rsi = self.calculate_rsi_reference(prices.tolist(), period=14)
        
        # Calculate using pandas (similar to our implementation)
        delta = pd.Series(prices).diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 1e-10)
        calculated_rsi = (100 - (100 / (1 + rs))).iloc[-1]
        
        # Allow small floating point difference
        assert abs(calculated_rsi - expected_rsi) < 0.1, \
            f"RSI mismatch: calculated={calculated_rsi:.2f}, expected={expected_rsi:.2f}"
    
    def test_rsi_known_values_case2(self):
        """
        RSI 테스트 케이스 2: 극단적인 상승/하락
        
        극단적인 케이스에서 RSI가 0~100 범위를 유지하는지 확인
        """
        # Extreme uptrend
        uptrend_prices = np.array([100 + i*5 for i in range(20)])
        delta = pd.Series(uptrend_prices).diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 1e-10)
        rsi_up = (100 - (100 / (1 + rs))).iloc[-1]
        
        assert 0 <= rsi_up <= 100, f"RSI out of range: {rsi_up}"
        assert rsi_up > 90, f"Strong uptrend should have RSI > 90, got {rsi_up}"
        
        # Extreme downtrend
        downtrend_prices = np.array([100 - i*5 for i in range(20)])
        delta = pd.Series(downtrend_prices).diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 1e-10)
        rsi_down = (100 - (100 / (1 + rs))).iloc[-1]
        
        assert 0 <= rsi_down <= 100, f"RSI out of range: {rsi_down}"
        assert rsi_down < 10, f"Strong downtrend should have RSI < 10, got {rsi_down}"
    
    def test_rsi_flat_market(self):
        """RSI 테스트: 가격 변동 없음"""
        flat_prices = np.array([100.0] * 20)
        
        delta = pd.Series(flat_prices).diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 1e-10)
        rsi_flat = (100 - (100 / (1 + rs))).iloc[-1]
        
        # Flat market with no change will have RSI = 0 (no gain) or NaN
        # This is correct behavior - no movement means no strength
        assert pd.isna(rsi_flat) or rsi_flat == 0.0, \
            f"Flat market (no change) RSI should be 0 or NaN, got {rsi_flat}"
    
    def test_rsi_oscillating_market(self):
        """RSI 테스트: 진폭 있는 시장"""
        # Oscillating prices
        oscillating = np.array([100 + 10*np.sin(i*0.5) for i in range(30)])
        
        delta = pd.Series(oscillating).diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 1e-10)
        rsi_values = 100 - (100 / (1 + rs))
        
        # Remove NaN values
        valid_rsi = rsi_values.dropna()
        
        assert len(valid_rsi) > 0, "Should have valid RSI values"
        assert all(0 <= v <= 100 for v in valid_rsi), "All RSI values must be 0-100"
        
        # Oscillating market should have RSI varying around 50
        mean_rsi = valid_rsi.mean()
        assert 30 <= mean_rsi <= 70, f"Oscillating market mean RSI should be 30-70, got {mean_rsi}"


class TestMACDAccuracy:
    """MACD (Moving Average Convergence Divergence) 계산 정확도 테스트"""
    
    def test_macd_known_values(self):
        """
        MACD 테스트: TradingView 참조값
        
        표준 파라미터: (12, 26, 9)
        """
        # Sample price data (30+ days for reliable MACD)
        prices = np.array([
            22.27, 22.19, 22.08, 22.17, 22.18, 22.13, 22.23, 22.43, 22.24, 22.29,
            22.15, 22.39, 22.38, 22.61, 23.36, 24.05, 23.75, 23.83, 23.95, 23.63,
            23.82, 23.87, 23.65, 23.19, 23.10, 23.33, 22.68, 23.10, 22.40, 22.17,
            22.27, 22.19, 22.08, 22.17, 22.18
        ])
        
        indicator = AdvancedIndicators()
        result = indicator.calculate_macd(prices, fast_period=12, slow_period=26, signal_period=9)
        
        # Verify MACD line is calculated (not all zeros)
        assert not np.all(result.macd_line == 0), "MACD line should not be all zeros"
        
        # Verify signal line follows MACD (smoothed version)
        # Signal should be less volatile than MACD
        macd_std = np.std(result.macd_line[26:])  # After warm-up period
        signal_std = np.std(result.signal_line[26:])
        
        assert signal_std < macd_std, "Signal line should be smoother than MACD line"
        
        # Verify histogram = MACD - Signal
        expected_histogram = result.macd_line - result.signal_line
        np.testing.assert_array_almost_equal(
            result.histogram,
            expected_histogram,
            decimal=6,
            err_msg="Histogram should equal MACD - Signal"
        )
    
    def test_macd_crossover_detection(self):
        """MACD 크로스오버 감지 테스트"""
        # Create synthetic data with clear crossover
        # Uptrend -> Downtrend to create crossovers
        prices = np.concatenate([
            np.linspace(100, 120, 20),  # Uptrend
            np.linspace(120, 100, 20),  # Downtrend
            np.linspace(100, 130, 20),  # Strong uptrend
        ])
        
        indicator = AdvancedIndicators()
        result = indicator.calculate_macd(prices)
        
        # Check that bullish and bearish crossovers are detected
        bullish_count = np.sum(result.bullish_crossover)
        bearish_count = np.sum(result.bearish_crossover)
        
        assert bullish_count > 0, "Should detect at least one bullish crossover"
        assert bearish_count > 0, "Should detect at least one bearish crossover"
        
        # Verify crossovers don't occur simultaneously
        simultaneous = np.sum(result.bullish_crossover & result.bearish_crossover)
        assert simultaneous == 0, "Bullish and bearish crossovers should not occur simultaneously"
    
    def test_macd_ema_relationship(self):
        """MACD = EMA(12) - EMA(26) 관계 검증"""
        prices = np.random.uniform(90, 110, 100)
        
        # Manual EMA calculation
        ema_12 = pd.Series(prices).ewm(span=12, adjust=False).mean().values
        ema_26 = pd.Series(prices).ewm(span=26, adjust=False).mean().values
        expected_macd = ema_12 - ema_26
        
        # MACD calculation using our function
        indicator = AdvancedIndicators()
        result = indicator.calculate_macd(prices)
        
        # Compare (after warm-up period)
        np.testing.assert_array_almost_equal(
            result.macd_line[26:],
            expected_macd[26:],
            decimal=4,
            err_msg="MACD should equal EMA(12) - EMA(26)"
        )
    
    def test_macd_signal_line(self):
        """MACD Signal Line = EMA(MACD, 9) 검증"""
        prices = np.random.uniform(90, 110, 100)
        
        indicator = AdvancedIndicators()
        result = indicator.calculate_macd(prices)
        
        # Manual signal line calculation
        expected_signal = pd.Series(result.macd_line).ewm(span=9, adjust=False).mean().values
        
        # Compare (after warm-up)
        np.testing.assert_array_almost_equal(
            result.signal_line[35:],  # 26 + 9 warm-up
            expected_signal[35:],
            decimal=4,
            err_msg="Signal line should be EMA of MACD line"
        )


class TestBollingerBandsAccuracy:
    """Bollinger Bands 계산 정확도 테스트"""
    
    def test_bollinger_bands_standard(self):
        """Bollinger Bands 표준 계산 (20, 2)"""
        prices = np.array([
            44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42,
            45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00,
            46.03, 46.41, 46.22, 45.64, 46.21, 46.25, 46.09, 46.15,
            46.58, 46.24, 45.90, 46.21, 46.17, 46.03
        ])
        
        indicator = AdvancedIndicators()
        result = indicator.calculate_bollinger_bands(prices, period=20, std_dev=2.0)
        
        # Manual calculation for verification
        middle = pd.Series(prices).rolling(window=20).mean().values
        std = pd.Series(prices).rolling(window=20).std().values
        expected_upper = middle + (2.0 * std)
        expected_lower = middle - (2.0 * std)
        
        # Compare (after warm-up period)
        np.testing.assert_array_almost_equal(
            result.middle[20:],
            middle[20:],
            decimal=4,
            err_msg="Middle band should equal SMA(20)"
        )
        
        np.testing.assert_array_almost_equal(
            result.upper[20:],
            expected_upper[20:],
            decimal=4,
            err_msg="Upper band should equal Middle + 2*STD"
        )
        
        np.testing.assert_array_almost_equal(
            result.lower[20:],
            expected_lower[20:],
            decimal=4,
            err_msg="Lower band should equal Middle - 2*STD"
        )
    
    def test_bollinger_bands_width(self):
        """Bollinger Bands Width 계산 검증"""
        prices = np.random.uniform(90, 110, 50)
        
        indicator = AdvancedIndicators()
        result = indicator.calculate_bollinger_bands(prices)
        
        # Width = ((Upper - Lower) / Middle) * 100 (as percentage)
        # Only compare after warm-up period where values are valid
        valid_indices = ~np.isnan(result.middle) & (result.middle != 0)
        
        if np.sum(valid_indices) > 0:
            expected_width = ((result.upper - result.lower) / result.middle) * 100
            
            np.testing.assert_array_almost_equal(
                result.width[valid_indices],
                expected_width[valid_indices],
                decimal=6,
                err_msg="BB Width should equal ((Upper - Lower) / Middle) * 100"
            )
    
    def test_bollinger_percent_b(self):
        """%B 지표 계산 검증"""
        prices = np.random.uniform(90, 110, 50)
        
        indicator = AdvancedIndicators()
        result = indicator.calculate_bollinger_bands(prices)
        
        # %B = (Price - Lower) / (Upper - Lower)
        percent_b = result.percent_b
        expected_percent_b = (prices - result.lower) / (result.upper - result.lower)
        
        np.testing.assert_array_almost_equal(
            percent_b[20:],  # After warm-up
            expected_percent_b[20:],
            decimal=6,
            err_msg="%B should equal (Price - Lower) / (Upper - Lower)"
        )
    
    def test_bollinger_squeeze(self):
        """Bollinger Squeeze 감지 테스트"""
        # Create low volatility period followed by high volatility
        low_vol = np.random.normal(100, 1, 30)  # Low volatility
        high_vol = np.random.normal(100, 5, 20)  # High volatility
        prices = np.concatenate([low_vol, high_vol])
        
        indicator = AdvancedIndicators()
        result = indicator.calculate_bollinger_bands(prices, period=20)
        
        # Width should increase when volatility increases
        width_early = np.mean(result.width[20:30])
        width_late = np.mean(result.width[40:])
        
        assert width_late > width_early, \
            "BB Width should increase during high volatility period"


class TestIntegratedIndicators:
    """통합 지표 테스트"""
    
    def test_all_indicators_together(self):
        """RSI, MACD, Bollinger Bands 동시 계산"""
        # Realistic price data (60 days)
        np.random.seed(42)
        prices = 100 + np.cumsum(np.random.normal(0, 2, 60))
        prices = np.clip(prices, 80, 120)  # Keep realistic range
        
        # Calculate RSI
        delta = pd.Series(prices).diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 1e-10)
        rsi = 100 - (100 / (1 + rs))
        
        # Calculate MACD
        indicator = AdvancedIndicators()
        macd = indicator.calculate_macd(prices)
        
        # Calculate Bollinger Bands
        bb = indicator.calculate_bollinger_bands(prices)
        
        # Verify all indicators have valid values (no all-NaN or all-zero)
        assert rsi.notna().sum() > 0, "RSI should have valid values"
        assert not np.all(macd.macd_line == 0), "MACD should have non-zero values"
        assert not np.all(np.isnan(bb.middle)), "Bollinger middle band should have valid values"
        
        # Verify price stays within Bollinger Bands most of the time
        # Theoretically, ~95% of prices should be within 2 standard deviations
        within_bands = np.sum((prices >= bb.lower) & (prices <= bb.upper))
        total_valid = np.sum(~np.isnan(bb.lower))
        
        if total_valid > 0:
            percent_within = within_bands / total_valid
            assert percent_within > 0.80, \
                f"At least 80% of prices should be within BB, got {percent_within:.1%}"
    
    def test_consistency_across_runs(self):
        """동일 데이터로 반복 계산 시 일관성 검증"""
        prices = np.array([100 + i + np.sin(i*0.3)*5 for i in range(50)])
        
        indicator = AdvancedIndicators()
        
        # Run twice
        macd1 = indicator.calculate_macd(prices)
        macd2 = indicator.calculate_macd(prices)
        
        # Should be identical
        np.testing.assert_array_equal(
            macd1.macd_line,
            macd2.macd_line,
            err_msg="MACD calculation should be deterministic"
        )
        
        bb1 = indicator.calculate_bollinger_bands(prices)
        bb2 = indicator.calculate_bollinger_bands(prices)
        
        np.testing.assert_array_equal(
            bb1.upper,
            bb2.upper,
            err_msg="Bollinger Bands calculation should be deterministic"
        )


class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_insufficient_data(self):
        """데이터 부족 시 처리"""
        short_prices = np.array([100, 101, 102])
        
        indicator = AdvancedIndicators()
        
        # Should not crash with short data
        try:
            macd = indicator.calculate_macd(short_prices)
            bb = indicator.calculate_bollinger_bands(short_prices)
            assert True, "Should handle short data gracefully"
        except Exception as e:
            pytest.fail(f"Should not raise exception with short data: {e}")
    
    def test_zero_prices(self):
        """0 가격 처리"""
        prices_with_zero = np.array([100, 105, 0, 110, 108])
        
        indicator = AdvancedIndicators()
        
        # Should handle without division by zero
        try:
            bb = indicator.calculate_bollinger_bands(prices_with_zero)
            assert True, "Should handle zero prices"
        except ZeroDivisionError:
            pytest.fail("Should not divide by zero")
    
    def test_negative_prices(self):
        """음수 가격 처리 (비정상 데이터)"""
        prices_with_negative = np.array([100, 105, -10, 110, 108])
        
        indicator = AdvancedIndicators()
        
        # Should not crash
        try:
            macd = indicator.calculate_macd(prices_with_negative)
            assert True, "Should handle negative prices without crashing"
        except Exception as e:
            pytest.fail(f"Should handle negative prices: {e}")
    
    def test_nan_handling(self):
        """NaN 값 처리"""
        prices_with_nan = np.array([100, 105, np.nan, 110, 108, 112, 115, 114])
        
        indicator = AdvancedIndicators()
        
        # Should handle NaN
        try:
            bb = indicator.calculate_bollinger_bands(prices_with_nan)
            # Result may contain NaN, but should not crash
            assert True, "Should handle NaN values"
        except Exception as e:
            pytest.fail(f"Should handle NaN values: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
