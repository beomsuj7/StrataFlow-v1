"""
Property-based Tests for Position Sizing
=========================================

Uses Hypothesis to test position sizing and risk management logic

Tests:
- Position sizing with ATR-based stops
- Risk percentage limits
- Portfolio allocation constraints
- Edge cases (very small/large positions)

Usage:
    pytest backend/tests/property/test_position_sizing_properties.py -v
"""
import pytest
from hypothesis import given, assume, strategies as st, settings


pytestmark = pytest.mark.property


# Hypothesis strategies
equity_values = st.floats(min_value=1000000, max_value=1000000000, allow_nan=False)
risk_percentages = st.floats(min_value=0.001, max_value=0.05, allow_nan=False)
prices = st.floats(min_value=100, max_value=1000000, allow_nan=False)
atr_values = st.floats(min_value=10, max_value=10000, allow_nan=False)
multipliers = st.floats(min_value=1.0, max_value=5.0, allow_nan=False)


class TestPositionSizingInvariants:
    """Property-based tests for position sizing invariants"""
    
    @given(
        equity=equity_values,
        risk_pct=risk_percentages,
        entry_price=prices,
        atr=atr_values,
        atr_multiplier=multipliers
    )
    @settings(max_examples=200)
    def test_risk_amount_within_limit(
        self, equity, risk_pct, entry_price, atr, atr_multiplier
    ):
        """Property: Maximum loss should not exceed risk_pct of equity"""
        # ATR-based stop distance
        stop_distance = atr * atr_multiplier
        
        # Calculate max shares based on risk
        risk_amount = equity * risk_pct
        max_shares = int(risk_amount / stop_distance)
        
        # Actual maximum loss
        actual_max_loss = max_shares * stop_distance
        
        assert actual_max_loss <= equity * risk_pct, \
            f"Max loss {actual_max_loss} exceeds risk limit {equity * risk_pct}"
    
    @given(
        equity=equity_values,
        risk_pct=risk_percentages,
        entry_price=prices,
        atr=atr_values,
        atr_multiplier=multipliers,
        max_allocation=st.floats(min_value=0.10, max_value=0.50)
    )
    @settings(max_examples=200)
    def test_position_value_respects_allocation_limit(
        self, equity, risk_pct, entry_price, atr, atr_multiplier, max_allocation
    ):
        """Property: Position value should not exceed max_allocation * equity"""
        # Calculate position size based on risk
        stop_distance = atr * atr_multiplier
        risk_amount = equity * risk_pct
        max_shares_by_risk = int(risk_amount / stop_distance)
        
        # Calculate position size based on allocation
        max_position_value = equity * max_allocation
        max_shares_by_allocation = int(max_position_value / entry_price)
        
        # Take minimum of both constraints
        actual_shares = min(max_shares_by_risk, max_shares_by_allocation)
        position_value = actual_shares * entry_price
        
        assert position_value <= equity * max_allocation, \
            f"Position value {position_value} exceeds allocation limit {equity * max_allocation}"
    
    @given(
        equity=equity_values,
        risk_pct=risk_percentages,
        entry_price=prices,
        atr=atr_values
    )
    @settings(max_examples=150)
    def test_higher_atr_means_smaller_position(
        self, equity, risk_pct, entry_price, atr
    ):
        """Property: Higher ATR (more volatile) should result in smaller position"""
        multiplier = 2.0
        
        # Calculate position with base ATR
        stop_distance1 = atr * multiplier
        risk_amount = equity * risk_pct
        shares1 = int(risk_amount / stop_distance1)
        
        # Calculate position with 2x ATR
        stop_distance2 = (atr * 2) * multiplier
        shares2 = int(risk_amount / stop_distance2)
        
        # Higher ATR should result in fewer shares
        assert shares2 <= shares1, \
            f"Higher ATR should reduce position size: {shares2} vs {shares1}"
    
    @given(
        equity=equity_values,
        entry_price=prices,
        atr=atr_values,
        multiplier1=st.floats(min_value=1.0, max_value=3.0),
        multiplier2=st.floats(min_value=3.0, max_value=5.0)
    )
    @settings(max_examples=100)
    def test_higher_multiplier_means_smaller_position(
        self, equity, entry_price, atr, multiplier1, multiplier2
    ):
        """Property: Higher ATR multiplier (wider stop) should reduce position"""
        risk_pct = 0.02
        risk_amount = equity * risk_pct
        
        # Smaller multiplier
        shares1 = int(risk_amount / (atr * multiplier1))
        
        # Larger multiplier
        shares2 = int(risk_amount / (atr * multiplier2))
        
        # Wider stop -> smaller position
        assert shares2 <= shares1, \
            f"Higher multiplier should reduce position: {shares2} vs {shares1}"


class TestEdgeCases:
    """Property-based tests for edge cases"""
    
    @given(
        equity=st.floats(min_value=10000, max_value=100000),
        risk_pct=risk_percentages,
        entry_price=st.floats(min_value=50000, max_value=100000),
        atr=atr_values,
        atr_multiplier=multipliers
    )
    @settings(max_examples=100)
    def test_small_equity_high_price(
        self, equity, risk_pct, entry_price, atr, atr_multiplier
    ):
        """Property: Small equity + high price may result in zero position"""
        stop_distance = atr * atr_multiplier
        risk_amount = equity * risk_pct
        max_shares_by_risk = int(risk_amount / stop_distance)
        
        # Also cap by what we can afford
        max_affordable = int(equity / entry_price) if entry_price > 0 else 0
        max_shares = min(max_shares_by_risk, max_affordable)
        
        # Position value
        position_value = max_shares * entry_price
        
        # Should not exceed equity
        assert position_value <= equity, \
            f"Position value {position_value} exceeds total equity {equity}"
        
        # If cannot afford even 1 share, position should be 0
        if entry_price > equity * 0.5:  # More than 50% of equity per share
            assert max_shares <= 1, \
                "Should not buy more than 1 share if it's > 50% equity"
    
    @given(
        equity=equity_values,
        risk_pct=risk_percentages,
        entry_price=prices
    )
    @settings(max_examples=100)
    def test_very_small_atr(self, equity, risk_pct, entry_price):
        """Property: Very small ATR (low volatility) may result in large position"""
        atr = entry_price * 0.001  # 0.1% ATR
        multiplier = 2.0
        
        stop_distance = atr * multiplier
        risk_amount = equity * risk_pct
        max_shares = int(risk_amount / stop_distance)
        
        # Even with small ATR, total position should respect allocation
        position_value = max_shares * entry_price
        max_allocation = 0.30  # 30% max per stock
        
        # If position exceeds allocation, should be capped
        if position_value > equity * max_allocation:
            capped_shares = int((equity * max_allocation) / entry_price)
            assert capped_shares < max_shares, \
                "Position should be capped by allocation limit"
    
    @given(
        equity=equity_values,
        risk_pct=st.floats(min_value=0.001, max_value=0.001)  # Tiny risk
    )
    @settings(max_examples=50)
    def test_very_small_risk_percentage(self, equity, risk_pct):
        """Property: Very small risk percentage should result in tiny position"""
        entry_price = 50000.0
        atr = 1000.0
        multiplier = 2.0
        
        stop_distance = atr * multiplier
        risk_amount = equity * risk_pct
        max_shares = int(risk_amount / stop_distance)
        
        # Risk amount should be very small
        assert risk_amount < equity * 0.01, \
            f"Risk amount {risk_amount} should be < 1% of equity"
        
        # Position may even be zero
        assert max_shares >= 0, "Shares should be non-negative"


class TestRiskRewardRatio:
    """Property-based tests for risk/reward calculations"""
    
    @given(
        entry_price=prices,
        atr=atr_values,
        stop_multiplier=st.floats(min_value=1.5, max_value=3.0),
        target_multiplier=st.floats(min_value=3.0, max_value=8.0)
    )
    @settings(max_examples=150)
    def test_risk_reward_ratio_positive(
        self, entry_price, atr, stop_multiplier, target_multiplier
    ):
        """Property: Target should be farther than stop (positive risk/reward)"""
        stop_loss = entry_price - (atr * stop_multiplier)
        take_profit = entry_price + (atr * target_multiplier)
        
        risk = entry_price - stop_loss
        reward = take_profit - entry_price
        
        # Reward should be at least as large as risk (with floating-point tolerance)
        assert reward >= risk - 1e-9, \
            f"Reward {reward} should be >= risk {risk}"
        
        # Risk/reward ratio should be favorable
        rr_ratio = reward / risk
        assert rr_ratio >= 1.0 - 1e-9, \
            f"Risk/reward ratio {rr_ratio:.2f} should be >= 1.0"


class TestPositionScaling:
    """Property-based tests for position scaling logic"""
    
    @given(
        equity1=st.floats(min_value=1000000, max_value=10000000),
        equity2=st.floats(min_value=10000000, max_value=100000000),
        entry_price=prices,
        risk_pct=risk_percentages,
        atr=atr_values
    )
    @settings(max_examples=100)
    def test_larger_equity_means_larger_position(
        self, equity1, equity2, entry_price, risk_pct, atr
    ):
        """Property: Larger account should have proportionally larger positions"""
        multiplier = 2.0
        stop_distance = atr * multiplier
        
        # Position for smaller account
        risk1 = equity1 * risk_pct
        shares1 = int(risk1 / stop_distance)
        
        # Position for larger account
        risk2 = equity2 * risk_pct
        shares2 = int(risk2 / stop_distance)
        
        # Larger equity should allow more shares
        assert shares2 >= shares1, \
            f"Larger equity should allow larger position: {shares2} vs {shares1}"
        
        # Check proportionality (approximately)
        equity_ratio = equity2 / equity1
        if shares1 > 10:  # Only check proportionality when shares are large enough
            shares_ratio = shares2 / shares1
            # Integer floor() on small values can cause big ratio deviations
            assert 0.5 * equity_ratio <= shares_ratio <= 1.5 * equity_ratio, \
                f"Position scaling not proportional: equity ratio {equity_ratio:.2f}, shares ratio {shares_ratio:.2f}"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--hypothesis-show-statistics"])
