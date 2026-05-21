"""
Cycle 68 -- RSI / ADX numba-vs-fallback parity

Verifies that the pure-Python fallback paths in oscillators.py (RSI)
and trend.py (ADX) produce identical results to the numba-optimized paths.

Strategy:
  - Call the numba jitted function directly
  - Call the fallback path (force NUMBA_AVAILABLE=False via monkeypatch)
  - Assert arrays match within floating-point tolerance
"""
import numpy as np
import pytest


# -- RSI parity tests ---------------------------------------------

class TestRSIParity:
    """RSI numba and fallback must produce identical output."""

    @staticmethod
    def _generate_trending_prices(n: int = 200, seed: int = 42) -> np.ndarray:
        """Generate realistic price data with trends and pullbacks."""
        rng = np.random.RandomState(seed)
        returns = rng.normal(0.0005, 0.02, n)
        prices = 100.0 * np.exp(np.cumsum(returns))
        return prices

    def test_rsi_parity_default_period(self, monkeypatch):
        from shared.indicators.oscillators import _calculate_rsi_numba, calculate_rsi
        import shared.indicators.oscillators as osc_mod

        prices = self._generate_trending_prices(200)
        numba_result = _calculate_rsi_numba(prices, 14)

        # Force fallback
        monkeypatch.setattr(osc_mod, "NUMBA_AVAILABLE", False)
        fallback_result = calculate_rsi(prices, 14)

        # Compare non-NaN values
        mask = ~np.isnan(numba_result) & ~np.isnan(fallback_result)
        assert mask.sum() > 0, "No valid RSI values"
        np.testing.assert_allclose(
            fallback_result[mask], numba_result[mask],
            rtol=1e-10, atol=1e-10,
            err_msg="RSI fallback diverges from numba"
        )

    def test_rsi_parity_short_period(self, monkeypatch):
        from shared.indicators.oscillators import _calculate_rsi_numba, calculate_rsi
        import shared.indicators.oscillators as osc_mod

        prices = self._generate_trending_prices(100, seed=123)
        numba_result = _calculate_rsi_numba(prices, 5)

        monkeypatch.setattr(osc_mod, "NUMBA_AVAILABLE", False)
        fallback_result = calculate_rsi(prices, 5)

        mask = ~np.isnan(numba_result) & ~np.isnan(fallback_result)
        np.testing.assert_allclose(
            fallback_result[mask], numba_result[mask],
            rtol=1e-10, atol=1e-10,
        )

    def test_rsi_parity_long_period(self, monkeypatch):
        from shared.indicators.oscillators import _calculate_rsi_numba, calculate_rsi
        import shared.indicators.oscillators as osc_mod

        prices = self._generate_trending_prices(300, seed=77)
        numba_result = _calculate_rsi_numba(prices, 28)

        monkeypatch.setattr(osc_mod, "NUMBA_AVAILABLE", False)
        fallback_result = calculate_rsi(prices, 28)

        mask = ~np.isnan(numba_result) & ~np.isnan(fallback_result)
        np.testing.assert_allclose(
            fallback_result[mask], numba_result[mask],
            rtol=1e-10, atol=1e-10,
        )

    def test_rsi_parity_nan_positions_match(self, monkeypatch):
        """NaN positions must be identical between paths."""
        from shared.indicators.oscillators import _calculate_rsi_numba, calculate_rsi
        import shared.indicators.oscillators as osc_mod

        prices = self._generate_trending_prices(50)
        numba_result = _calculate_rsi_numba(prices, 14)

        monkeypatch.setattr(osc_mod, "NUMBA_AVAILABLE", False)
        fallback_result = calculate_rsi(prices, 14)

        np.testing.assert_array_equal(
            np.isnan(numba_result), np.isnan(fallback_result),
            err_msg="NaN positions differ"
        )

    def test_rsi_too_short_returns_all_nan(self, monkeypatch):
        """Input shorter than period+1 -> all NaN from both paths."""
        from shared.indicators.oscillators import _calculate_rsi_numba, calculate_rsi
        import shared.indicators.oscillators as osc_mod

        prices = np.array([100.0, 101.0, 99.0])
        numba_result = _calculate_rsi_numba(prices, 14)

        monkeypatch.setattr(osc_mod, "NUMBA_AVAILABLE", False)
        fallback_result = calculate_rsi(prices, 14)

        assert np.all(np.isnan(numba_result))
        assert np.all(np.isnan(fallback_result))

    def test_rsi_all_gains_100(self, monkeypatch):
        """Monotonically increasing -> RSI = 100."""
        from shared.indicators.oscillators import _calculate_rsi_numba, calculate_rsi
        import shared.indicators.oscillators as osc_mod

        prices = np.arange(1.0, 50.0)  # 1,2,3...49
        numba_result = _calculate_rsi_numba(prices, 14)

        monkeypatch.setattr(osc_mod, "NUMBA_AVAILABLE", False)
        fallback_result = calculate_rsi(prices, 14)

        mask = ~np.isnan(numba_result)
        np.testing.assert_allclose(numba_result[mask], 100.0, atol=1e-10)
        np.testing.assert_allclose(fallback_result[mask], 100.0, atol=1e-10)


# -- ADX parity tests ---------------------------------------------

class TestADXParity:
    """ADX numba and fallback must produce identical output."""

    @staticmethod
    def _generate_ohlc(n: int = 200, seed: int = 42):
        """Generate realistic OHLC data."""
        rng = np.random.RandomState(seed)
        close = 100.0 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, n)))
        spread = rng.uniform(0.5, 2.0, n)
        high = close + spread
        low = close - spread
        return high, low, close

    def test_adx_parity_default_period(self, monkeypatch):
        from shared.indicators.trend import _calculate_adx_numba, calculate_adx
        import shared.indicators.trend as trend_mod

        high, low, close = self._generate_ohlc(200)
        n_adx, n_pdi, n_mdi = _calculate_adx_numba(high, low, close, 14)

        monkeypatch.setattr(trend_mod, "NUMBA_AVAILABLE", False)
        f_adx, f_pdi, f_mdi = calculate_adx(high, low, close, 14)

        for label, n_arr, f_arr in [("ADX", n_adx, f_adx), ("+DI", n_pdi, f_pdi), ("-DI", n_mdi, f_mdi)]:
            mask = ~np.isnan(n_arr) & ~np.isnan(f_arr)
            assert mask.sum() > 0, f"No valid {label} values"
            np.testing.assert_allclose(
                f_arr[mask], n_arr[mask],
                rtol=1e-10, atol=1e-10,
                err_msg=f"{label} fallback diverges from numba"
            )

    def test_adx_parity_short_period(self, monkeypatch):
        from shared.indicators.trend import _calculate_adx_numba, calculate_adx
        import shared.indicators.trend as trend_mod

        high, low, close = self._generate_ohlc(100, seed=99)
        n_adx, n_pdi, n_mdi = _calculate_adx_numba(high, low, close, 7)

        monkeypatch.setattr(trend_mod, "NUMBA_AVAILABLE", False)
        f_adx, f_pdi, f_mdi = calculate_adx(high, low, close, 7)

        for n_arr, f_arr in [(n_adx, f_adx), (n_pdi, f_pdi), (n_mdi, f_mdi)]:
            mask = ~np.isnan(n_arr) & ~np.isnan(f_arr)
            np.testing.assert_allclose(f_arr[mask], n_arr[mask], rtol=1e-10, atol=1e-10)

    def test_adx_parity_long_period(self, monkeypatch):
        from shared.indicators.trend import _calculate_adx_numba, calculate_adx
        import shared.indicators.trend as trend_mod

        high, low, close = self._generate_ohlc(400, seed=7)
        n_adx, n_pdi, n_mdi = _calculate_adx_numba(high, low, close, 28)

        monkeypatch.setattr(trend_mod, "NUMBA_AVAILABLE", False)
        f_adx, f_pdi, f_mdi = calculate_adx(high, low, close, 28)

        for n_arr, f_arr in [(n_adx, f_adx), (n_pdi, f_pdi), (n_mdi, f_mdi)]:
            mask = ~np.isnan(n_arr) & ~np.isnan(f_arr)
            np.testing.assert_allclose(f_arr[mask], n_arr[mask], rtol=1e-10, atol=1e-10)

    def test_adx_nan_positions_match(self, monkeypatch):
        from shared.indicators.trend import _calculate_adx_numba, calculate_adx
        import shared.indicators.trend as trend_mod

        high, low, close = self._generate_ohlc(50)
        n_adx, n_pdi, n_mdi = _calculate_adx_numba(high, low, close, 14)

        monkeypatch.setattr(trend_mod, "NUMBA_AVAILABLE", False)
        f_adx, f_pdi, f_mdi = calculate_adx(high, low, close, 14)

        for n_arr, f_arr in [(n_adx, f_adx), (n_pdi, f_pdi), (n_mdi, f_mdi)]:
            np.testing.assert_array_equal(np.isnan(n_arr), np.isnan(f_arr))

    def test_adx_too_short_returns_all_nan(self, monkeypatch):
        from shared.indicators.trend import _calculate_adx_numba, calculate_adx
        import shared.indicators.trend as trend_mod

        high = np.array([110.0, 112.0, 111.0])
        low = np.array([100.0, 101.0, 99.0])
        close = np.array([105.0, 106.0, 104.0])
        n_adx, _, _ = _calculate_adx_numba(high, low, close, 14)

        monkeypatch.setattr(trend_mod, "NUMBA_AVAILABLE", False)
        f_adx, _, _ = calculate_adx(high, low, close, 14)

        assert np.all(np.isnan(n_adx))
        assert np.all(np.isnan(f_adx))

    def test_adx_value_range(self, monkeypatch):
        """ADX and DI values should be in [0, 100] range."""
        from shared.indicators.trend import calculate_adx
        import shared.indicators.trend as trend_mod

        high, low, close = self._generate_ohlc(200)
        monkeypatch.setattr(trend_mod, "NUMBA_AVAILABLE", False)
        adx, pdi, mdi = calculate_adx(high, low, close, 14)

        for arr in [adx, pdi, mdi]:
            valid = arr[~np.isnan(arr)]
            assert np.all(valid >= 0), "Negative values found"
            assert np.all(valid <= 100), "Values > 100 found"
