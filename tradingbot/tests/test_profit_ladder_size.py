"""
Tests for ProfitLadder initial_position_size fix.

Before fix: check_tier_execution used *current* (reduced) position size
as the base for percentage calculations, causing later tiers to sell
fewer shares than intended -- up to 28% of the position unsold.

After fix: initial_position_size is captured on first call and used
for all subsequent tier calculations.
"""
from decimal import Decimal

import pytest

from tradingbot.app.services.risk_management import ProfitLadder


# ===================================================================
# Core fix: aggressive ladder 50%+30%+20% = 100% of original
# ===================================================================

class TestProfitLadderInitialSize:

    def test_aggressive_ladder_sells_all_shares(self):
        """Aggressive ladder (50/30/20) must sell entire 100 shares."""
        ladder = ProfitLadder.create_aggressive_ladder()
        remaining = 100

        # Tier 0: +5% -> sell 50% of 100 = 50
        result = ladder.check_tier_execution(Decimal("0.05"), remaining)
        assert result is not None
        _, shares, _ = result
        assert shares == 50
        remaining -= shares  # 50

        # Tier 1: +10% -> sell 30% of 100 = 30 (NOT 30% of 50 = 15)
        result = ladder.check_tier_execution(Decimal("0.10"), remaining)
        assert result is not None
        _, shares, _ = result
        assert shares == 30
        remaining -= shares  # 20

        # Tier 2: +20% -> sell 20% of 100 = 20 (NOT 20% of 20 = 4)
        result = ladder.check_tier_execution(Decimal("0.20"), remaining)
        assert result is not None
        _, shares, _ = result
        assert shares == 20
        remaining -= shares  # 0

        assert remaining == 0, f"Unsold shares: {remaining}"

    def test_conservative_ladder_sells_all(self):
        """Conservative (33/33/34): also sells everything."""
        ladder = ProfitLadder.create_conservative_ladder()
        remaining = 100

        result = ladder.check_tier_execution(Decimal("0.15"), remaining)
        _, s1, _ = result
        remaining -= s1

        result = ladder.check_tier_execution(Decimal("0.30"), remaining)
        _, s2, _ = result
        remaining -= s2

        result = ladder.check_tier_execution(Decimal("0.50"), remaining)
        _, s3, _ = result
        remaining -= s3

        total_sold = s1 + s2 + s3
        assert total_sold == 100
        assert remaining == 0

    def test_balanced_ladder_sells_all(self):
        """Balanced (40/35/25): sells everything."""
        ladder = ProfitLadder.create_balanced_ladder()
        remaining = 100

        result = ladder.check_tier_execution(Decimal("0.10"), remaining)
        _, s1, _ = result
        remaining -= s1

        result = ladder.check_tier_execution(Decimal("0.20"), remaining)
        _, s2, _ = result
        remaining -= s2

        result = ladder.check_tier_execution(Decimal("0.35"), remaining)
        _, s3, _ = result
        remaining -= s3

        assert s1 + s2 + s3 == 100

    def test_initial_size_captured_once(self):
        """initial_position_size captured on first call, not updated."""
        ladder = ProfitLadder.create_aggressive_ladder()

        ladder.check_tier_execution(Decimal("0.05"), 100)
        assert ladder.initial_position_size == 100

        # Second call with smaller remaining -- initial_size stays 100
        ladder.check_tier_execution(Decimal("0.10"), 50)
        assert ladder.initial_position_size == 100

    def test_shares_clamped_to_remaining(self):
        """If calculated shares exceed remaining, clamp to remaining."""
        # Create ladder where first tier = 80%, manually
        ladder = ProfitLadder(tiers=[
            (Decimal("0.05"), Decimal("0.80")),
            (Decimal("0.10"), Decimal("0.30")),
        ])

        # First: 80% of 100 = 80, remaining = 20
        result = ladder.check_tier_execution(Decimal("0.05"), 100)
        _, s1, _ = result
        assert s1 == 80

        # Second: 30% of 100 = 30, but only 20 remain -> clamped to 20
        result = ladder.check_tier_execution(Decimal("0.10"), 20)
        _, s2, _ = result
        assert s2 == 20  # Clamped

    def test_reset_clears_initial_size(self):
        """reset() must clear initial_position_size for reuse."""
        ladder = ProfitLadder.create_aggressive_ladder()
        ladder.check_tier_execution(Decimal("0.05"), 100)
        assert ladder.initial_position_size == 100

        ladder.reset()
        assert ladder.initial_position_size is None
        assert ladder.executed_tiers == []

    def test_no_tier_triggered_below_threshold(self):
        """ROI below first tier -> None returned, no side effects."""
        ladder = ProfitLadder.create_aggressive_ladder()
        result = ladder.check_tier_execution(Decimal("0.03"), 100)
        assert result is None
        # initial_position_size still captured even if no tier triggered
        assert ladder.initial_position_size == 100

    def test_skip_already_executed_tier(self):
        """Already-executed tier is skipped even if ROI jumps."""
        ladder = ProfitLadder.create_aggressive_ladder()

        # Trigger tier 0
        ladder.check_tier_execution(Decimal("0.05"), 100)

        # ROI jumps to 25% -- tier 0 already done, so tier 1 triggers
        result = ladder.check_tier_execution(Decimal("0.25"), 50)
        assert result is not None
        tier_idx, shares, _ = result
        assert tier_idx == 1
        assert shares == 30  # 30% of 100, not 30% of 50
