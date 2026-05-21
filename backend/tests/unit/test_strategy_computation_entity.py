"""
Tests for Strategy Computation Domain Module

Covers:
  - OrderFillData, TradeMatch, PerformanceMetrics, ParameterRangeData VOs
  - match_trades_fifo FIFO algorithm
  - compute_sharpe_ratio / compute_max_drawdown / compute_performance_metrics
  - validate_date_range
  - generate_param_combinations (grid search)
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.domain.entities.strategy_computation import (
    ANNUALIZATION_FACTOR,
    BASE_CAPITAL,
    BACKTEST_CACHE_TTL,
    MAX_OPTIMIZATION_COMBINATIONS,
    OrderFillData,
    ParameterRangeData,
    PerformanceMetrics,
    TradeMatch,
    compute_max_drawdown,
    compute_performance_metrics,
    compute_sharpe_ratio,
    generate_param_combinations,
    match_trades_fifo,
    validate_date_range,
)
from shared.core.timezone import KST

# -- Constants ------------------------------------------------------------------


class TestConstants:
    def test_base_capital(self):
        assert BASE_CAPITAL == Decimal("100_000_000")

    def test_max_optimization_combinations(self):
        assert MAX_OPTIMIZATION_COMBINATIONS == 10_000

    def test_annualization_factor(self):
        assert ANNUALIZATION_FACTOR == 252.0

    def test_backtest_cache_ttl(self):
        assert BACKTEST_CACHE_TTL == 86_400


# -- OrderFillData VO -----------------------------------------------------------


class TestOrderFillData:
    def test_create_buy(self):
        fill = OrderFillData(
            order_side="BUY",
            symbol="005930",
            quantity=Decimal("10"),
            price=Decimal("70000"),
        )
        assert fill.order_side == "BUY"
        assert fill.symbol == "005930"
        assert fill.quantity == Decimal("10")
        assert fill.price == Decimal("70000")
        assert fill.filled_at is None

    def test_create_sell_with_timestamp(self):
        ts = datetime(2024, 6, 15, 10, 30, tzinfo=KST)
        fill = OrderFillData(
            order_side="SELL",
            symbol="000660",
            quantity=Decimal("5"),
            price=Decimal("80000"),
            filled_at=ts,
        )
        assert fill.filled_at == ts

    def test_frozen(self):
        fill = OrderFillData("BUY", "005930", Decimal("10"), Decimal("70000"))
        with pytest.raises(AttributeError):
            fill.price = Decimal("99999")  # type: ignore[misc]


# -- TradeMatch VO --------------------------------------------------------------


class TestTradeMatch:
    def test_winning_trade(self):
        tm = TradeMatch("005930", Decimal("10"), Decimal("70000"), Decimal("75000"))
        assert tm.pnl == Decimal("50000")
        assert tm.is_winning is True

    def test_losing_trade(self):
        tm = TradeMatch("005930", Decimal("5"), Decimal("80000"), Decimal("75000"))
        assert tm.pnl == Decimal("-25000")
        assert tm.is_winning is False

    def test_breakeven_trade(self):
        tm = TradeMatch("005930", Decimal("3"), Decimal("60000"), Decimal("60000"))
        assert tm.pnl == Decimal("0")
        assert tm.is_winning is True

    def test_frozen(self):
        tm = TradeMatch("005930", Decimal("1"), Decimal("100"), Decimal("200"))
        with pytest.raises(AttributeError):
            tm.buy_price = Decimal("999")  # type: ignore[misc]


# -- PerformanceMetrics VO ------------------------------------------------------


class TestPerformanceMetrics:
    def test_frozen(self):
        pm = PerformanceMetrics(
            total_trades=10,
            winning_trades=6,
            losing_trades=4,
            total_pnl=Decimal("500000"),
            win_rate=60.0,
            average_win=Decimal("120000"),
            average_loss=Decimal("55000"),
            sharpe_ratio=1.5,
            max_drawdown=Decimal("80000"),
            pnl_percent=0.5,
        )
        assert pm.total_trades == 10
        with pytest.raises(AttributeError):
            pm.total_trades = 20  # type: ignore[misc]


# -- ParameterRangeData VO ------------------------------------------------------


class TestParameterRangeData:
    def test_valid_range(self):
        pr = ParameterRangeData(min_value=5.0, max_value=20.0, step=1.0)
        assert pr.min_value == 5.0
        assert pr.max_value == 20.0
        assert pr.step == 1.0

    def test_step_zero_raises(self):
        with pytest.raises(ValueError, match="Step must be positive"):
            ParameterRangeData(min_value=1.0, max_value=10.0, step=0.0)

    def test_negative_step_raises(self):
        with pytest.raises(ValueError, match="Step must be positive"):
            ParameterRangeData(min_value=1.0, max_value=10.0, step=-1.0)

    def test_min_greater_than_max_raises(self):
        with pytest.raises(ValueError, match="min_value must be <= max_value"):
            ParameterRangeData(min_value=20.0, max_value=5.0, step=1.0)

    def test_equal_min_max(self):
        pr = ParameterRangeData(min_value=10.0, max_value=10.0, step=1.0)
        assert pr.min_value == pr.max_value

    def test_frozen(self):
        pr = ParameterRangeData(min_value=1.0, max_value=10.0, step=1.0)
        with pytest.raises(AttributeError):
            pr.step = 2.0  # type: ignore[misc]


# -- match_trades_fifo ----------------------------------------------------------


class TestMatchTradesFifo:
    def test_empty_fills(self):
        assert match_trades_fifo([]) == []

    def test_buys_only(self):
        fills = [
            OrderFillData("BUY", "005930", Decimal("10"), Decimal("70000")),
            OrderFillData("BUY", "005930", Decimal("5"), Decimal("72000")),
        ]
        # No sells -> no matches
        assert match_trades_fifo(fills) == []

    def test_sells_only(self):
        fills = [
            OrderFillData("SELL", "005930", Decimal("10"), Decimal("75000")),
        ]
        assert match_trades_fifo(fills) == []

    def test_single_buy_sell_exact(self):
        fills = [
            OrderFillData("BUY", "005930", Decimal("10"), Decimal("70000")),
            OrderFillData("SELL", "005930", Decimal("10"), Decimal("75000")),
        ]
        matches = match_trades_fifo(fills)
        assert len(matches) == 1
        assert matches[0].quantity == Decimal("10")
        assert matches[0].buy_price == Decimal("70000")
        assert matches[0].sell_price == Decimal("75000")
        assert matches[0].pnl == Decimal("50000")

    def test_partial_sell(self):
        fills = [
            OrderFillData("BUY", "005930", Decimal("10"), Decimal("70000")),
            OrderFillData("SELL", "005930", Decimal("6"), Decimal("75000")),
        ]
        matches = match_trades_fifo(fills)
        assert len(matches) == 1
        assert matches[0].quantity == Decimal("6")
        assert matches[0].pnl == Decimal("30000")

    def test_sell_spans_multiple_buys(self):
        fills = [
            OrderFillData("BUY", "005930", Decimal("3"), Decimal("70000")),
            OrderFillData("BUY", "005930", Decimal("7"), Decimal("72000")),
            OrderFillData("SELL", "005930", Decimal("10"), Decimal("75000")),
        ]
        matches = match_trades_fifo(fills)
        assert len(matches) == 2
        assert matches[0].quantity == Decimal("3")
        assert matches[0].buy_price == Decimal("70000")
        assert matches[1].quantity == Decimal("7")
        assert matches[1].buy_price == Decimal("72000")
        total_pnl = sum(m.pnl for m in matches)
        expected = (Decimal("75000") - Decimal("70000")) * Decimal("3") + (
            Decimal("75000") - Decimal("72000")
        ) * Decimal("7")
        assert total_pnl == expected

    def test_multiple_buy_sell_pairs(self):
        fills = [
            OrderFillData("BUY", "005930", Decimal("10"), Decimal("100")),
            OrderFillData("SELL", "005930", Decimal("10"), Decimal("110")),
            OrderFillData("BUY", "005930", Decimal("5"), Decimal("105")),
            OrderFillData("SELL", "005930", Decimal("5"), Decimal("95")),
        ]
        matches = match_trades_fifo(fills)
        assert len(matches) == 2
        assert matches[0].pnl == Decimal("100")
        assert matches[1].pnl == Decimal("-50")

    def test_sell_larger_than_buy_queue(self):
        fills = [
            OrderFillData("BUY", "005930", Decimal("5"), Decimal("100")),
            OrderFillData("SELL", "005930", Decimal("10"), Decimal("110")),
        ]
        matches = match_trades_fifo(fills)
        assert len(matches) == 1
        assert matches[0].quantity == Decimal("5")

    def test_fifo_order_preserved(self):
        fills = [
            OrderFillData("BUY", "A", Decimal("10"), Decimal("100")),
            OrderFillData("BUY", "A", Decimal("10"), Decimal("200")),
            OrderFillData("SELL", "A", Decimal("10"), Decimal("150")),
        ]
        matches = match_trades_fifo(fills)
        assert len(matches) == 1
        assert matches[0].buy_price == Decimal("100")


# -- compute_sharpe_ratio -------------------------------------------------------


class TestComputeSharpeRatio:
    def test_empty(self):
        assert compute_sharpe_ratio([]) == 0.0

    def test_single_trade(self):
        assert compute_sharpe_ratio([Decimal("100")]) == 0.0

    def test_zero_std(self):
        assert compute_sharpe_ratio([Decimal("100"), Decimal("100")]) == 0.0

    def test_positive_sharpe(self):
        pnls = [Decimal("100"), Decimal("200"), Decimal("150"), Decimal("180")]
        sharpe = compute_sharpe_ratio(pnls)
        assert sharpe > 0

    def test_negative_sharpe(self):
        pnls = [Decimal("-100"), Decimal("-200"), Decimal("-50"), Decimal("-150")]
        sharpe = compute_sharpe_ratio(pnls)
        assert sharpe < 0

    def test_mixed_trades(self):
        pnls = [Decimal("500"), Decimal("-200"), Decimal("300"), Decimal("-100")]
        sharpe = compute_sharpe_ratio(pnls)
        assert isinstance(sharpe, float)


# -- compute_max_drawdown -------------------------------------------------------


class TestComputeMaxDrawdown:
    def test_empty(self):
        assert compute_max_drawdown([]) == Decimal("0")

    def test_all_positive(self):
        pnls = [Decimal("100"), Decimal("200"), Decimal("300")]
        assert compute_max_drawdown(pnls) == Decimal("0")

    def test_simple_drawdown(self):
        pnls = [Decimal("100"), Decimal("-150")]
        dd = compute_max_drawdown(pnls)
        assert dd == Decimal("150")

    def test_multiple_drawdowns(self):
        pnls = [
            Decimal("100"),
            Decimal("-50"),
            Decimal("200"),
            Decimal("-300"),
        ]
        dd = compute_max_drawdown(pnls)
        assert dd == Decimal("300")

    def test_all_negative(self):
        pnls = [Decimal("-100"), Decimal("-200"), Decimal("-50")]
        dd = compute_max_drawdown(pnls)
        assert dd == Decimal("350")

    def test_recovery_then_deeper_drop(self):
        pnls = [Decimal("100"), Decimal("-50"), Decimal("30"), Decimal("-200")]
        dd = compute_max_drawdown(pnls)
        assert dd == Decimal("220")


# -- compute_performance_metrics ------------------------------------------------


class TestComputePerformanceMetrics:
    def test_empty_matches(self):
        pm = compute_performance_metrics([])
        assert pm.total_trades == 0
        assert pm.total_pnl == Decimal("0")
        assert pm.win_rate == 0.0
        assert pm.sharpe_ratio == 0.0
        assert pm.pnl_percent == 0.0

    def test_all_winners(self):
        matches = [
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("120")),
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("130")),
        ]
        pm = compute_performance_metrics(matches)
        assert pm.total_trades == 2
        assert pm.winning_trades == 2
        assert pm.losing_trades == 0
        assert pm.total_pnl == Decimal("500")
        assert pm.win_rate == 100.0
        assert pm.average_loss == Decimal("0")

    def test_all_losers(self):
        matches = [
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("90")),
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("80")),
        ]
        pm = compute_performance_metrics(matches)
        assert pm.winning_trades == 0
        assert pm.losing_trades == 2
        assert pm.win_rate == 0.0
        assert pm.average_win == Decimal("0")

    def test_mixed_trades(self):
        matches = [
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("120")),
            TradeMatch("A", Decimal("5"), Decimal("100"), Decimal("90")),
        ]
        pm = compute_performance_metrics(matches)
        assert pm.total_trades == 2
        assert pm.winning_trades == 1
        assert pm.losing_trades == 1
        assert pm.total_pnl == Decimal("150")
        assert pm.win_rate == 50.0

    def test_pnl_percent_with_custom_capital(self):
        matches = [
            TradeMatch("A", Decimal("1"), Decimal("100"), Decimal("200")),
        ]
        pm = compute_performance_metrics(matches, base_capital=Decimal("1000"))
        assert pm.pnl_percent == 10.0

    def test_sharpe_and_drawdown_populated(self):
        matches = [
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("120")),
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("80")),
            TradeMatch("A", Decimal("10"), Decimal("100"), Decimal("110")),
        ]
        pm = compute_performance_metrics(matches)
        assert isinstance(pm.sharpe_ratio, float)
        assert isinstance(pm.max_drawdown, Decimal)


# -- validate_date_range --------------------------------------------------------


class TestValidateDateRange:
    def test_valid_range(self):
        start = datetime(2024, 1, 1, tzinfo=KST)
        end = datetime(2024, 12, 31, tzinfo=KST)
        validate_date_range(start, end)  # should not raise

    def test_start_equals_end_raises(self):
        dt = datetime(2024, 6, 15, tzinfo=KST)
        with pytest.raises(ValueError, match="시작일"):
            validate_date_range(dt, dt)

    def test_start_after_end_raises(self):
        start = datetime(2024, 12, 31, tzinfo=KST)
        end = datetime(2024, 1, 1, tzinfo=KST)
        with pytest.raises(ValueError, match="시작일"):
            validate_date_range(start, end)


# -- generate_param_combinations ------------------------------------------------


class TestGenerateParamCombinations:
    def test_empty_ranges(self):
        assert generate_param_combinations({}) == []

    def test_single_param(self):
        ranges = {"fast_period": ParameterRangeData(5.0, 8.0, 1.0)}
        combos = generate_param_combinations(ranges)
        assert len(combos) == 4
        assert combos[0] == {"fast_period": 5.0}
        assert combos[3] == {"fast_period": 8.0}

    def test_two_params(self):
        ranges = {
            "short": ParameterRangeData(5.0, 6.0, 1.0),
            "long": ParameterRangeData(20.0, 22.0, 1.0),
        }
        combos = generate_param_combinations(ranges)
        assert len(combos) == 6  # 2 × 3

    def test_large_combination_raises(self):
        ranges = {
            "a": ParameterRangeData(0.0, 100.0, 1.0),     # 101
            "b": ParameterRangeData(0.0, 100.0, 1.0),     # 101
        }
        # 101 * 101 = 10201 > 10000
        with pytest.raises(ValueError, match="조합이 너무 많습니다"):
            generate_param_combinations(ranges)

    def test_exact_limit_does_not_raise(self):
        ranges = {
            "a": ParameterRangeData(1.0, 100.0, 1.0),   # 100
            "b": ParameterRangeData(1.0, 100.0, 1.0),   # 100
        }
        combos = generate_param_combinations(ranges)
        assert len(combos) == 10_000

    def test_float_step(self):
        ranges = {"x": ParameterRangeData(0.0, 1.0, 0.5)}
        combos = generate_param_combinations(ranges)
        assert len(combos) == 3
        values = [c["x"] for c in combos]
        assert values == [0.0, 0.5, 1.0]
