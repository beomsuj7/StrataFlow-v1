"""
Portfolio Domain Entity & Risk Calculator Tests

PortfolioPositionData, PortfolioSummary, RiskMetrics 값 객체와
PortfolioRiskCalculator 도메인 서비스의 순수 수학 함수를 검증한다.
"""
import math
from decimal import Decimal

import pytest

from app.domain.entities.portfolio import (
    RISK_FREE_RATE_KRW,
    TRADING_DAYS_PER_YEAR,
    VAR_95_Z,
    VAR_99_Z,
    PortfolioPositionData,
    PortfolioRiskCalculator,
    PortfolioSummary,
    RiskMetrics,
)


# ============================================================================
# PortfolioPositionData -- Computed Properties
# ============================================================================


class TestPortfolioPositionData:
    """PortfolioPositionData 불변 값 객체 테스트."""

    def test_position_value(self):
        pos = PortfolioPositionData(symbol="005930", quantity=10, current_price=Decimal("70000"))
        assert pos.position_value == Decimal("700000")

    def test_position_cost(self):
        pos = PortfolioPositionData(symbol="005930", quantity=10, avg_price=Decimal("60000"))
        assert pos.position_cost == Decimal("600000")

    def test_unrealized_pl_profit(self):
        pos = PortfolioPositionData(
            symbol="005930", quantity=10, avg_price=Decimal("60000"), current_price=Decimal("70000"),
        )
        assert pos.unrealized_pl == Decimal("100000")

    def test_unrealized_pl_loss(self):
        pos = PortfolioPositionData(
            symbol="005930", quantity=5, avg_price=Decimal("80000"), current_price=Decimal("70000"),
        )
        assert pos.unrealized_pl == Decimal("-50000")

    def test_profit_loss_percent_positive(self):
        pos = PortfolioPositionData(
            symbol="005930", quantity=1, avg_price=Decimal("50000"), current_price=Decimal("60000"),
        )
        assert abs(pos.profit_loss_percent - Decimal("20")) < Decimal("0.01")

    def test_profit_loss_percent_negative(self):
        pos = PortfolioPositionData(
            symbol="005930", quantity=1, avg_price=Decimal("100000"), current_price=Decimal("90000"),
        )
        assert abs(pos.profit_loss_percent - Decimal("-10")) < Decimal("0.01")

    def test_profit_loss_percent_zero_avg_price(self):
        pos = PortfolioPositionData(
            symbol="005930", quantity=1, avg_price=Decimal("0"), current_price=Decimal("100"),
        )
        assert pos.profit_loss_percent == Decimal("0")

    def test_default_values(self):
        pos = PortfolioPositionData(symbol="000660")
        assert pos.symbol_name == ""
        assert pos.quantity == 0
        assert pos.avg_price == Decimal("0")
        assert pos.current_price == Decimal("0")
        assert pos.realized_pl == Decimal("0")
        assert pos.position_value == Decimal("0")
        assert pos.position_cost == Decimal("0")
        assert pos.unrealized_pl == Decimal("0")

    def test_frozen_immutable(self):
        pos = PortfolioPositionData(symbol="005930", quantity=10)
        with pytest.raises(AttributeError):
            pos.quantity = 20  # type: ignore[misc]


# ============================================================================
# PortfolioSummary / RiskMetrics -- Value Objects
# ============================================================================


class TestPortfolioSummary:
    """PortfolioSummary 불변 값 객체 테스트."""

    def test_default_values(self):
        summary = PortfolioSummary()
        assert summary.total_value == Decimal("0")
        assert summary.positions == []
        assert summary.timestamp == 0

    def test_with_positions(self):
        pos = PortfolioPositionData(symbol="005930", quantity=10, current_price=Decimal("70000"))
        summary = PortfolioSummary(total_value=Decimal("700000"), positions=[pos])
        assert len(summary.positions) == 1
        assert summary.total_value == Decimal("700000")

    def test_frozen_immutable(self):
        summary = PortfolioSummary()
        with pytest.raises(AttributeError):
            summary.total_value = Decimal("100")  # type: ignore[misc]


class TestRiskMetrics:
    """RiskMetrics 불변 값 객체 테스트."""

    def test_default_values(self):
        rm = RiskMetrics()
        assert rm.var_95 == 0.0
        assert rm.position_count == 0
        assert rm.timestamp == 0

    def test_frozen_immutable(self):
        rm = RiskMetrics()
        with pytest.raises(AttributeError):
            rm.var_95 = 1.0  # type: ignore[misc]


# ============================================================================
# PortfolioRiskCalculator -- HHI / Largest Position
# ============================================================================


class TestHHI:
    """HHI 집중도 지수 테스트."""

    def test_single_position(self):
        """하나의 포지션 -> HHI = 1.0 (최대 집중)."""
        assert PortfolioRiskCalculator.calculate_hhi([100_000]) == 1.0

    def test_equal_two_positions(self):
        """동일 2포지션 -> HHI = 0.5."""
        hhi = PortfolioRiskCalculator.calculate_hhi([50_000, 50_000])
        assert abs(hhi - 0.5) < 1e-9

    def test_equal_four_positions(self):
        """동일 4포지션 -> HHI = 0.25."""
        hhi = PortfolioRiskCalculator.calculate_hhi([25_000] * 4)
        assert abs(hhi - 0.25) < 1e-9

    def test_skewed_positions(self):
        """비대칭 포지션."""
        hhi = PortfolioRiskCalculator.calculate_hhi([90_000, 10_000])
        # (0.9)^2 + (0.1)^2 = 0.81 + 0.01 = 0.82
        assert abs(hhi - 0.82) < 1e-9

    def test_empty_returns_zero(self):
        assert PortfolioRiskCalculator.calculate_hhi([]) == 0.0

    def test_all_zero_values(self):
        assert PortfolioRiskCalculator.calculate_hhi([0, 0, 0]) == 0.0


class TestLargestPositionPct:
    """최대 포지션 비중 테스트."""

    def test_single_position(self):
        assert PortfolioRiskCalculator.calculate_largest_position_pct([100]) == 100.0

    def test_equal_positions(self):
        pct = PortfolioRiskCalculator.calculate_largest_position_pct([50, 50])
        assert abs(pct - 50.0) < 0.01

    def test_skewed(self):
        pct = PortfolioRiskCalculator.calculate_largest_position_pct([90, 10])
        assert abs(pct - 90.0) < 0.01

    def test_empty(self):
        assert PortfolioRiskCalculator.calculate_largest_position_pct([]) == 0.0


# ============================================================================
# PortfolioRiskCalculator -- Volatility
# ============================================================================


class TestVolatility:
    """연환산 변동성 테스트."""

    def test_constant_returns_zero_vol(self):
        """일정 수익률 -> 변동성 0."""
        returns = [0.01] * 10
        vol = PortfolioRiskCalculator.calculate_volatility(returns)
        assert vol == 0.0

    def test_known_std_dev(self):
        """알려진 표준편차로 연환산 변동성 검증."""
        # std_dev = 0.01, annualized = 0.01 * sqrt(252) * 100
        returns = [0.01, -0.01, 0.01, -0.01, 0.01]
        mean = sum(returns) / len(returns)
        variance = sum((r - mean) ** 2 for r in returns) / len(returns)
        std_dev = math.sqrt(variance)
        expected = std_dev * math.sqrt(TRADING_DAYS_PER_YEAR) * 100
        actual = PortfolioRiskCalculator.calculate_volatility(returns)
        assert abs(actual - expected) < 0.01

    def test_insufficient_data(self):
        assert PortfolioRiskCalculator.calculate_volatility([0.01, 0.02]) == 0.0


# ============================================================================
# PortfolioRiskCalculator -- VaR
# ============================================================================


class TestVaR:
    """Value at Risk 테스트."""

    def test_var_95_positive(self):
        """VaR 95%가 양수 결과 반환."""
        returns = [0.02, -0.03, 0.01, -0.02, 0.005, -0.015, 0.01]
        var = PortfolioRiskCalculator.calculate_var(returns, 1_000_000, 0.95)
        assert var >= 0.0

    def test_var_99_greater_than_95(self):
        """VaR 99% ≥ VaR 95%."""
        returns = [0.02, -0.03, 0.01, -0.02, 0.005, -0.015, 0.01]
        var_95 = PortfolioRiskCalculator.calculate_var(returns, 1_000_000, 0.95)
        var_99 = PortfolioRiskCalculator.calculate_var(returns, 1_000_000, 0.99)
        assert var_99 >= var_95

    def test_var_insufficient_data(self):
        assert PortfolioRiskCalculator.calculate_var([0.01], 1_000_000) == 0.0

    def test_var_zero_exposure(self):
        returns = [0.01, -0.01, 0.01, -0.01, 0.01]
        var = PortfolioRiskCalculator.calculate_var(returns, 0.0)
        assert var == 0.0

    def test_var_manual_calculation(self):
        """수동 계산과 대조."""
        returns = [0.01, -0.02, 0.015, -0.01, 0.005]
        exposure = 500_000
        mean = sum(returns) / len(returns)
        var_val = sum((r - mean) ** 2 for r in returns) / len(returns)
        std = math.sqrt(var_val)
        expected = exposure * (mean - VAR_95_Z * std) * -1
        expected = max(expected, 0.0)
        actual = PortfolioRiskCalculator.calculate_var(returns, exposure, 0.95)
        assert abs(actual - expected) < 0.01


# ============================================================================
# PortfolioRiskCalculator -- Sharpe / Sortino
# ============================================================================


class TestSharpe:
    """Sharpe Ratio 테스트."""

    def test_positive_sharpe(self):
        """강한 양의 수익률 -> 양의 샤프."""
        returns = [0.05, 0.04, 0.06, 0.03, 0.05]
        sharpe = PortfolioRiskCalculator.calculate_sharpe(returns)
        assert sharpe > 0

    def test_negative_sharpe(self):
        """강한 음의 수익률 -> 음의 샤프."""
        returns = [-0.05, -0.04, -0.06, -0.03, -0.05]
        sharpe = PortfolioRiskCalculator.calculate_sharpe(returns)
        assert sharpe < 0

    def test_insufficient_data(self):
        assert PortfolioRiskCalculator.calculate_sharpe([0.01]) == 0.0

    def test_zero_variance(self):
        """일정 수익률 (분산 0) -> 0."""
        returns = [0.01] * 10
        assert PortfolioRiskCalculator.calculate_sharpe(returns) == 0.0


class TestSortino:
    """Sortino Ratio 테스트."""

    def test_no_downside(self):
        """모든 수익률 양수 -> 하방 없음 -> 0."""
        returns = [0.01, 0.02, 0.03, 0.04, 0.05]
        assert PortfolioRiskCalculator.calculate_sortino(returns) == 0.0

    def test_with_downside(self):
        """음의 수익률 포함 시 sortino 계산."""
        returns = [0.03, -0.02, 0.01, -0.03, 0.02]
        sortino = PortfolioRiskCalculator.calculate_sortino(returns)
        # Should return a value (positive or negative depending on excess return)
        assert isinstance(sortino, float)

    def test_insufficient_data(self):
        assert PortfolioRiskCalculator.calculate_sortino([0.01]) == 0.0


# ============================================================================
# PortfolioRiskCalculator -- Max Drawdown
# ============================================================================


class TestMaxDrawdown:
    """최대 낙폭 테스트."""

    def test_no_drawdown(self):
        """연속 양의 수익 -> 낙폭 0."""
        returns = [0.01, 0.02, 0.03]
        dd = PortfolioRiskCalculator.calculate_max_drawdown(returns)
        assert dd == 0.0

    def test_single_drop(self):
        """단일 하락 후 회복."""
        returns = [0.10, -0.05, 0.10]
        dd = PortfolioRiskCalculator.calculate_max_drawdown(returns)
        # peak = 1.1, after drop = 1.1*0.95 = 1.045
        # dd = (1.1 - 1.045)/1.1 = 0.055/1.1 = 0.05 -> 5%
        assert abs(dd - 5.0) < 0.1

    def test_major_crash(self):
        """-50% 하락."""
        returns = [0.0, -0.50]
        dd = PortfolioRiskCalculator.calculate_max_drawdown(returns)
        assert abs(dd - 50.0) < 0.01

    def test_insufficient_data(self):
        assert PortfolioRiskCalculator.calculate_max_drawdown([0.01]) == 0.0

    def test_cumulative_drops(self):
        """연속 하락."""
        returns = [-0.10, -0.10, -0.10]
        dd = PortfolioRiskCalculator.calculate_max_drawdown(returns)
        # cumulative: 0.9, 0.81, 0.729 -> dd from 1.0: (1-0.729)/1 = 27.1%
        assert abs(dd - 27.1) < 0.1


# ============================================================================
# PortfolioRiskCalculator -- Beta / Correlation
# ============================================================================


class TestBeta:
    """베타 추정 테스트."""

    def test_concentrated_portfolio(self):
        """3포지션 이하 -> 1 + std*0.1."""
        returns = [0.01, -0.01, 0.02, -0.02, 0.01]
        beta = PortfolioRiskCalculator.calculate_beta(returns, 2)
        assert beta > 1.0

    def test_diversified_portfolio(self):
        """4포지션 이상 -> 1.0."""
        returns = [0.01, -0.01, 0.02, -0.02, 0.01]
        beta = PortfolioRiskCalculator.calculate_beta(returns, 5)
        assert beta == 1.0

    def test_insufficient_data(self):
        assert PortfolioRiskCalculator.calculate_beta([0.01], 5) == 0.0


class TestCorrelationAvg:
    """평균 상관관계 테스트."""

    def test_single_position(self):
        assert PortfolioRiskCalculator.calculate_correlation_avg(1) == 1.0

    def test_four_positions(self):
        assert PortfolioRiskCalculator.calculate_correlation_avg(4) == 0.25

    def test_zero_positions(self):
        assert PortfolioRiskCalculator.calculate_correlation_avg(0) == 1.0


# ============================================================================
# PortfolioRiskCalculator -- Utility Methods
# ============================================================================


class TestComputeDailyReturns:
    """날짜별 가격 -> 일별 수익률 변환 테스트."""

    def test_basic(self):
        date_prices = {
            "2024-01-01": [Decimal("100")],
            "2024-01-02": [Decimal("110")],
            "2024-01-03": [Decimal("105")],
        }
        returns = PortfolioRiskCalculator.compute_daily_returns_from_prices(date_prices)
        assert len(returns) == 2
        assert abs(returns[0] - 0.10) < 0.001  # 100->110 = +10%
        assert abs(returns[1] - (-0.04545)) < 0.001  # 110->105 = -4.545%

    def test_single_day(self):
        """일 데이터 -> 수익률 없음."""
        returns = PortfolioRiskCalculator.compute_daily_returns_from_prices(
            {"2024-01-01": [Decimal("100")]}
        )
        assert returns == []

    def test_empty(self):
        returns = PortfolioRiskCalculator.compute_daily_returns_from_prices({})
        assert returns == []

    def test_multiple_prices_per_day(self):
        """하루에 여러 체결가 -> 평균 사용."""
        date_prices = {
            "2024-01-01": [Decimal("100"), Decimal("200")],  # avg = 150
            "2024-01-02": [Decimal("150"), Decimal("150")],  # avg = 150
        }
        returns = PortfolioRiskCalculator.compute_daily_returns_from_prices(date_prices)
        assert len(returns) == 1
        assert abs(returns[0]) < 0.001  # 150->150 = 0%


class TestCalculateDayPL:
    """당일 손익 계산 테스트."""

    def test_basic_day_pl(self):
        positions = [
            PortfolioPositionData(symbol="005930", quantity=10, current_price=Decimal("70000")),
            PortfolioPositionData(symbol="000660", quantity=5, current_price=Decimal("150000")),
        ]
        day_open = {"005930": Decimal("68000"), "000660": Decimal("145000")}
        # (70000-68000)*10 + (150000-145000)*5 = 20000 + 25000 = 45000
        pl = PortfolioRiskCalculator.calculate_day_pl(positions, day_open)
        assert pl == Decimal("45000")

    def test_no_open_prices(self):
        """시가 데이터 없으면 PL = 0."""
        positions = [
            PortfolioPositionData(symbol="005930", quantity=10, current_price=Decimal("70000")),
        ]
        pl = PortfolioRiskCalculator.calculate_day_pl(positions, {})
        assert pl == Decimal("0")

    def test_partial_open_prices(self):
        """일부 종목만 시가 존재."""
        positions = [
            PortfolioPositionData(symbol="005930", quantity=10, current_price=Decimal("70000")),
            PortfolioPositionData(symbol="000660", quantity=5, current_price=Decimal("150000")),
        ]
        day_open = {"005930": Decimal("68000")}
        # Only 005930: (70000-68000)*10 = 20000
        pl = PortfolioRiskCalculator.calculate_day_pl(positions, day_open)
        assert pl == Decimal("20000")

    def test_negative_day_pl(self):
        """당일 손실."""
        positions = [
            PortfolioPositionData(symbol="005930", quantity=10, current_price=Decimal("65000")),
        ]
        day_open = {"005930": Decimal("70000")}
        # (65000-70000)*10 = -50000
        pl = PortfolioRiskCalculator.calculate_day_pl(positions, day_open)
        assert pl == Decimal("-50000")


# ============================================================================
# PortfolioRiskCalculator -- calculate_all (Batch)
# ============================================================================


class TestCalculateAll:
    """일괄 위험 지표 계산 테스트."""

    def test_returns_risk_metrics(self):
        values = [500_000, 300_000, 200_000]
        returns = [0.02, -0.01, 0.015, -0.005, 0.01, -0.02, 0.005]
        result = PortfolioRiskCalculator.calculate_all(
            position_values=values,
            daily_returns=returns,
            position_count=3,
            total_exposure=1_000_000,
            timestamp=12345,
        )
        assert isinstance(result, RiskMetrics)
        assert result.timestamp == 12345
        assert result.position_count == 3
        assert result.total_exposure == 1_000_000
        assert result.var_95 >= 0
        assert result.var_99 >= result.var_95
        assert result.concentration_risk > 0
        assert result.largest_position_pct == 50.0

    def test_empty_returns(self):
        """수익률 데이터 없으면 위험 지표 0."""
        result = PortfolioRiskCalculator.calculate_all(
            position_values=[100_000],
            daily_returns=[],
            position_count=1,
            total_exposure=100_000,
        )
        assert result.var_95 == 0.0
        assert result.sharpe_ratio == 0.0
        assert result.sortino_ratio == 0.0
        assert result.max_drawdown == 0.0
        assert result.volatility == 0.0
        assert result.concentration_risk == 1.0  # single position

    def test_empty_positions(self):
        result = PortfolioRiskCalculator.calculate_all(
            position_values=[],
            daily_returns=[],
            position_count=0,
            total_exposure=0,
        )
        assert result.position_count == 0
        assert result.total_exposure == 0


# ============================================================================
# Trade Marker -- Profit Calculation Source Verification (Cycle 78)
# ============================================================================


class TestTradeMarkerProfitCalculation:
    """PortfolioRepository.get_trade_markers() 의 매도 손익(profit) 계산이
    매수 평균 원가(cost basis)를 사용하는지 소스 수준에서 검증한다.

    History
    -------
    이전 코드에서는 ``order.price`` (매도 주문의 지정가)를 기준으로
    profit 을 계산해 (1) 슬리피지만 표시하거나 (2) MARKET 매도 시
    profit 이 항상 None 이 되는 버그가 있었음.
    """

    @staticmethod
    def _get_source() -> str:
        import inspect
        from app.infrastructure.database.repositories.portfolio_repository import (
            PortfolioRepository,
        )
        return inspect.getsource(PortfolioRepository.get_trade_markers)

    def test_no_order_price_for_profit(self):
        """profit 계산에 order.price(지정가)를 사용하지 않아야 한다."""
        source = self._get_source()
        # Strip docstring to avoid false positives from documentation
        # The old broken pattern: "fill_price - order.price"
        code_lines = [
            line for line in source.split("\n")
            if not line.strip().startswith(("#", '"""', "``", "*"))
            and '"""' not in line
        ]
        code_only = "\n".join(code_lines)
        assert "- order.price" not in code_only, (
            "get_trade_markers() must not use order.price for profit -- "
            "it is the limit-price of the sell order, not the cost basis"
        )

    def test_uses_buy_average_for_cost_basis(self):
        """BUY fill 가중평균(cost basis)을 조회하는 서브쿼리가 존재해야 한다."""
        source = self._get_source()
        assert "avg_buy_price" in source, (
            "get_trade_markers() should calculate buy-side weighted average"
        )
        assert "OrderSideDB.BUY" in source, (
            "get_trade_markers() should filter BUY orders for cost basis"
        )

    def test_cost_basis_lookup_per_account(self):
        """cost basis 는 account_id 별로 그룹핑되어야 한다."""
        source = self._get_source()
        assert "buy_avg_by_account" in source, (
            "cost basis should be grouped by account_id"
        )

    def test_market_sell_calculates_profit(self):
        """MARKET 매도(order.price=None)에서도 profit 이 계산되어야 한다.

        이전 코드에서는 ``if trade_type == 'sell' and order.price:`` 로
        시장가 주문을 무시했음.
        """
        source = self._get_source()
        # Should NOT have the old pattern that required order.price to be truthy
        assert 'and order.price' not in source, (
            "Profit calculation should not be gated by order.price"
        )

    def test_no_buy_history_yields_none_profit(self):
        """매수 이력이 없으면 profit=None 이어야 한다."""
        source = self._get_source()
        assert "cost_basis" in source, (
            "get_trade_markers() should use a cost_basis variable"
        )
        # cost_basis comes from buy_avg_by_account.get() which returns None
        # when no buy fills exist
        assert ".get(" in source, (
            "cost_basis should use dict .get() to safely handle missing accounts"
        )
