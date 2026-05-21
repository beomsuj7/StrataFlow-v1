"""
Execution Algorithm Tests
=========================

Unit tests for TWAP, VWAP, Iceberg execution algorithms
and SmartOrderRouter selection logic.
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal

from shared.execution.base import SliceOrder, ExecutionAlgorithm
from shared.execution.twap import TWAPExecutor
from shared.execution.vwap import VWAPExecutor
from shared.execution.iceberg import IcebergExecutor
from shared.execution.router import SmartOrderRouter


# ============================================
# Fixtures
# ============================================

SYMBOL = "005930"
PRICE = Decimal("73000")
START_TIME = datetime(2026, 2, 24, 9, 0, 0)


# ============================================
# Test Suite: SliceOrder
# ============================================


class TestSliceOrder:
    """SliceOrder dataclass tests"""

    def test_basic_creation(self):
        """기본 생성"""
        order = SliceOrder(
            symbol=SYMBOL,
            side="BUY",
            quantity=100,
            price=PRICE,
            execution_time=START_TIME,
            slice_number=1,
            total_slices=10,
        )
        assert order.symbol == SYMBOL
        assert order.side == "BUY"
        assert order.quantity == 100
        assert order.price == PRICE
        assert order.order_type == "LIMIT"

    def test_market_order(self):
        """시장가 주문 (price=None)"""
        order = SliceOrder(
            symbol=SYMBOL,
            side="SELL",
            quantity=50,
            price=None,
            execution_time=START_TIME,
            slice_number=1,
            total_slices=1,
            order_type="MARKET",
        )
        assert order.price is None
        assert order.order_type == "MARKET"

    def test_repr_with_price(self):
        """repr - 지정가"""
        order = SliceOrder(
            symbol=SYMBOL,
            side="BUY",
            quantity=100,
            price=PRICE,
            execution_time=START_TIME,
            slice_number=3,
            total_slices=10,
        )
        text = repr(order)
        assert SYMBOL in text
        assert "BUY" in text
        assert "3/10" in text

    def test_repr_market_order(self):
        """repr - 시장가 (MKT 표시)"""
        order = SliceOrder(
            symbol=SYMBOL,
            side="SELL",
            quantity=50,
            price=None,
            execution_time=START_TIME,
            slice_number=1,
            total_slices=1,
        )
        assert "MKT" in repr(order)


# ============================================
# Test Suite: ExecutionAlgorithm Base
# ============================================


class TestExecutionAlgorithmBase:
    """ExecutionAlgorithm ABC tests"""

    def test_cannot_instantiate_abc(self):
        """추상 클래스 직접 인스턴스화 불가"""
        with pytest.raises(TypeError):
            ExecutionAlgorithm(total_quantity=100)

    def test_remaining_quantity(self):
        """잔여 수량 계산"""
        executor = TWAPExecutor(total_quantity=1000, duration_minutes=60)
        assert executor.remaining_quantity == 1000
        executor.executed_quantity = 300
        assert executor.remaining_quantity == 700

    def test_is_complete(self):
        """체결 완료 확인"""
        executor = TWAPExecutor(total_quantity=1000, duration_minutes=60)
        assert not executor.is_complete
        executor.executed_quantity = 1000
        assert executor.is_complete

    def test_is_complete_over_executed(self):
        """초과 체결 시에도 완료 처리"""
        executor = TWAPExecutor(total_quantity=100, duration_minutes=10)
        executor.executed_quantity = 150
        assert executor.is_complete


# ============================================
# Test Suite: TWAPExecutor
# ============================================


class TestTWAPExecutor:
    """TWAP execution algorithm tests"""

    def test_basic_split(self):
        """기본 분할: 10,000주 / 60분 / 5분 간격 -> 12 슬라이스"""
        executor = TWAPExecutor(
            total_quantity=10000,
            duration_minutes=60,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 12
        total_qty = sum(o.quantity for o in orders)
        assert total_qty == 10000

    def test_even_split(self):
        """균등 분할: 1200주 / 60분 / 5분 -> 12 × 100"""
        executor = TWAPExecutor(
            total_quantity=1200,
            duration_minutes=60,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 12
        for order in orders:
            assert order.quantity == 100
        assert sum(o.quantity for o in orders) == 1200

    def test_remainder_in_last_slice(self):
        """나머지 수량이 마지막 슬라이스에 배분"""
        executor = TWAPExecutor(
            total_quantity=1001,
            duration_minutes=60,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        # 1001 // 12 = 83 per slice, last slice = 1001 - 83*11 = 88
        assert len(orders) == 12
        assert sum(o.quantity for o in orders) == 1001
        assert orders[-1].quantity == 1001 - 83 * 11

    def test_time_intervals(self):
        """시간 간격 검증: 5분 간격으로 배치"""
        executor = TWAPExecutor(
            total_quantity=1000,
            duration_minutes=30,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 6
        for i, order in enumerate(orders):
            expected_time = START_TIME + timedelta(minutes=i * 5)
            assert order.execution_time == expected_time

    def test_slice_numbering(self):
        """슬라이스 번호 검증"""
        executor = TWAPExecutor(
            total_quantity=500,
            duration_minutes=15,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "SELL", PRICE, START_TIME)

        for i, order in enumerate(orders):
            assert order.slice_number == i + 1
            assert order.total_slices == 3

    def test_buy_limit_price_above_market(self):
        """BUY 주문: 시장가 +0.1% 프리미엄"""
        executor = TWAPExecutor(
            total_quantity=100,
            duration_minutes=5,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert orders[0].price == PRICE * Decimal("1.001")

    def test_sell_limit_price_below_market(self):
        """SELL 주문: 시장가 -0.1% 디스카운트"""
        executor = TWAPExecutor(
            total_quantity=100,
            duration_minutes=5,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "SELL", PRICE, START_TIME)

        assert orders[0].price == PRICE * Decimal("0.999")

    def test_randomized_slices(self):
        """랜덤 변동 활성화 시 총량 보존"""
        executor = TWAPExecutor(
            total_quantity=10000,
            duration_minutes=60,
            interval_minutes=5,
            randomize=True,
            randomize_pct=0.1,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        # Total quantity must be preserved even with randomization
        assert sum(o.quantity for o in orders) == 10000
        assert all(o.quantity > 0 for o in orders)

    def test_slices_stored(self):
        """generate_orders 호출 후 slices 저장"""
        executor = TWAPExecutor(
            total_quantity=500,
            duration_minutes=10,
            interval_minutes=5,
            randomize=False,
        )
        assert executor.slices == []
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)
        assert executor.slices == orders

    def test_single_slice(self):
        """단일 슬라이스 (duration == interval)"""
        executor = TWAPExecutor(
            total_quantity=100,
            duration_minutes=5,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 1
        assert orders[0].quantity == 100

    def test_all_orders_are_limit(self):
        """모든 주문은 LIMIT 타입"""
        executor = TWAPExecutor(
            total_quantity=1000,
            duration_minutes=30,
            interval_minutes=5,
            randomize=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        for order in orders:
            assert order.order_type == "LIMIT"
            assert order.symbol == SYMBOL
            assert order.side == "BUY"

    def test_num_slices_calculation(self):
        """슬라이스 수 계산: ceil(60/7) = 9"""
        executor = TWAPExecutor(
            total_quantity=1000,
            duration_minutes=60,
            interval_minutes=7,
            randomize=False,
        )
        assert executor.num_slices == 9


# ============================================
# Test Suite: VWAPExecutor
# ============================================


class TestVWAPExecutor:
    """VWAP execution algorithm tests"""

    def test_custom_volume_profile(self):
        """커스텀 볼륨 프로파일: 정확한 비율 배분"""
        profile = [0.1, 0.2, 0.3, 0.25, 0.15]
        executor = VWAPExecutor(
            total_quantity=10000,
            duration_minutes=25,
            volume_profile=profile,
            interval_minutes=5,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 5
        # Total must be preserved (last slice gets remainder)
        assert sum(o.quantity for o in orders) == 10000

    def test_volume_profile_distribution(self):
        """볼륨 프로파일 비율 적용"""
        profile = [0.5, 0.5]
        executor = VWAPExecutor(
            total_quantity=1000,
            duration_minutes=10,
            volume_profile=profile,
            interval_minutes=5,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 2
        assert orders[0].quantity == 500
        assert orders[1].quantity == 500

    def test_default_u_shaped_profile(self):
        """기본 U자형 볼륨 프로파일: 시작/종료 높고 중간 낮음"""
        executor = VWAPExecutor(
            total_quantity=10000,
            duration_minutes=60,
            interval_minutes=10,
        )
        # Profile should be auto-generated
        assert len(executor.volume_profile) == 6
        assert abs(sum(executor.volume_profile) - 1.0) < 0.01

        # U-shape: first and last should be higher than middle
        first = executor.volume_profile[0]
        middle = executor.volume_profile[len(executor.volume_profile) // 2]
        last = executor.volume_profile[-1]
        assert first > middle
        assert last > middle

    def test_invalid_profile_sum(self):
        """프로파일 합이 1.0이 아닌 경우 ValueError"""
        with pytest.raises(ValueError, match="sum to 1.0"):
            VWAPExecutor(
                total_quantity=1000,
                duration_minutes=10,
                volume_profile=[0.3, 0.3],  # sum = 0.6
            )

    def test_total_quantity_preserved(self):
        """총량 보존 (라운딩 에러 방지)"""
        profile = [0.1, 0.2, 0.3, 0.25, 0.15]
        executor = VWAPExecutor(
            total_quantity=9999,
            duration_minutes=25,
            volume_profile=profile,
            interval_minutes=5,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert sum(o.quantity for o in orders) == 9999

    def test_time_intervals(self):
        """시간 간격 검증"""
        profile = [0.3, 0.4, 0.3]
        executor = VWAPExecutor(
            total_quantity=1000,
            duration_minutes=30,
            volume_profile=profile,
            interval_minutes=10,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        for i, order in enumerate(orders):
            expected_time = START_TIME + timedelta(minutes=i * 10)
            assert order.execution_time == expected_time

    def test_buy_limit_price(self):
        """BUY 지정가: 시장가 + 0.1%"""
        profile = [1.0]
        executor = VWAPExecutor(
            total_quantity=100,
            duration_minutes=5,
            volume_profile=profile,
            interval_minutes=5,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)
        assert orders[0].price == PRICE * Decimal("1.001")

    def test_sell_limit_price(self):
        """SELL 지정가: 시장가 - 0.1%"""
        profile = [1.0]
        executor = VWAPExecutor(
            total_quantity=100,
            duration_minutes=5,
            volume_profile=profile,
            interval_minutes=5,
        )
        orders = executor.generate_orders(SYMBOL, "SELL", PRICE, START_TIME)
        assert orders[0].price == PRICE * Decimal("0.999")

    def test_slices_stored(self):
        """generate_orders 호출 후 slices 저장"""
        profile = [0.5, 0.5]
        executor = VWAPExecutor(
            total_quantity=1000,
            duration_minutes=10,
            volume_profile=profile,
            interval_minutes=5,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)
        assert executor.slices == orders

    def test_default_profile_single_interval(self):
        """단일 인터벌 시 기본 프로파일"""
        executor = VWAPExecutor(
            total_quantity=1000,
            duration_minutes=5,
            interval_minutes=5,
        )
        assert len(executor.volume_profile) == 1
        assert abs(executor.volume_profile[0] - 1.0) < 0.01


# ============================================
# Test Suite: IcebergExecutor
# ============================================


class TestIcebergExecutor:
    """Iceberg execution algorithm tests"""

    def test_basic_split(self):
        """기본 분할: 10,000주 / visible=500 -> 20 빙산"""
        executor = IcebergExecutor(
            total_quantity=10000,
            visible_quantity=500,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 20
        assert sum(o.quantity for o in orders) == 10000

    def test_all_slices_visible_quantity(self):
        """비마지막 슬라이스는 visible_quantity와 동일"""
        executor = IcebergExecutor(
            total_quantity=5000,
            visible_quantity=500,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 10
        for order in orders:
            assert order.quantity == 500

    def test_last_iceberg_remainder(self):
        """마지막 빙산: 나머지 수량"""
        executor = IcebergExecutor(
            total_quantity=1100,
            visible_quantity=500,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 3  # ceil(1100/500) = 3
        assert orders[0].quantity == 500
        assert orders[1].quantity == 500
        assert orders[2].quantity == 100
        assert sum(o.quantity for o in orders) == 1100

    def test_limit_order_at_market_price(self):
        """빙산 주문은 시장가로 LIMIT"""
        executor = IcebergExecutor(
            total_quantity=1000,
            visible_quantity=500,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        for order in orders:
            assert order.price == PRICE
            assert order.order_type == "LIMIT"

    def test_execution_time_intervals(self):
        """5초 간격으로 빙산 표시"""
        executor = IcebergExecutor(
            total_quantity=2000,
            visible_quantity=500,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert len(orders) == 4
        for i, order in enumerate(orders):
            expected_time = START_TIME + timedelta(seconds=i * 5)
            assert order.execution_time == expected_time

    def test_randomized_visible_quantity(self):
        """랜덤 변동 시 총량 보존"""
        executor = IcebergExecutor(
            total_quantity=10000,
            visible_quantity=500,
            randomize_visible=True,
            randomize_pct=0.15,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        assert sum(o.quantity for o in orders) == 10000
        assert all(o.quantity > 0 for o in orders)

    def test_slice_numbering(self):
        """슬라이스 번호 검증"""
        executor = IcebergExecutor(
            total_quantity=1500,
            visible_quantity=500,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)

        for i, order in enumerate(orders):
            assert order.slice_number == i + 1
            assert order.total_slices == 3

    def test_num_icebergs_calculation(self):
        """빙산 수 계산: ceil(9999/500) = 20"""
        executor = IcebergExecutor(
            total_quantity=9999,
            visible_quantity=500,
        )
        assert executor.num_icebergs == 20

    def test_slices_stored(self):
        """generate_orders 호출 후 slices 저장"""
        executor = IcebergExecutor(
            total_quantity=1000,
            visible_quantity=500,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "BUY", PRICE, START_TIME)
        assert executor.slices == orders

    def test_sell_side(self):
        """SELL 사이드 빙산"""
        executor = IcebergExecutor(
            total_quantity=1000,
            visible_quantity=250,
            randomize_visible=False,
        )
        orders = executor.generate_orders(SYMBOL, "SELL", PRICE, START_TIME)

        assert len(orders) == 4
        for order in orders:
            assert order.side == "SELL"
        assert sum(o.quantity for o in orders) == 1000


# ============================================
# Test Suite: SmartOrderRouter
# ============================================


class TestSmartOrderRouter:
    """SmartOrderRouter algorithm selection tests"""

    def setup_method(self):
        self.router = SmartOrderRouter()

    def test_high_urgency_returns_twap(self):
        """HIGH 긴급도 -> 짧은 TWAP"""
        algo = self.router.select_algorithm(
            order_quantity=1000,
            avg_daily_volume=1_000_000,
            urgency="HIGH",
        )
        assert isinstance(algo, TWAPExecutor)
        assert algo.duration_minutes == 15
        assert algo.interval_minutes == 2

    def test_small_order_returns_twap(self):
        """소량 주문 (<1% ADV) -> 표준 TWAP"""
        algo = self.router.select_algorithm(
            order_quantity=5000,
            avg_daily_volume=1_000_000,
            urgency="NORMAL",
        )
        # 5000/1M = 0.5% < 1%
        assert isinstance(algo, TWAPExecutor)
        assert algo.duration_minutes == 30
        assert algo.interval_minutes == 5
        assert algo.randomize is False

    def test_medium_order_returns_vwap(self):
        """중간 주문 (1-5% ADV) -> VWAP"""
        algo = self.router.select_algorithm(
            order_quantity=30000,
            avg_daily_volume=1_000_000,
            urgency="NORMAL",
        )
        # 30000/1M = 3% -> VWAP
        assert isinstance(algo, VWAPExecutor)
        assert algo.duration_minutes == 120

    def test_large_order_returns_iceberg(self):
        """대량 주문 (>5% ADV) -> Iceberg"""
        algo = self.router.select_algorithm(
            order_quantity=100000,
            avg_daily_volume=1_000_000,
            urgency="NORMAL",
        )
        # 100000/1M = 10% -> Iceberg
        assert isinstance(algo, IcebergExecutor)
        assert algo.visible_quantity == max(100, int(100000 * 0.05))  # 5000

    def test_boundary_1pct(self):
        """경계값: 정확히 1% ADV -> VWAP"""
        algo = self.router.select_algorithm(
            order_quantity=10000,
            avg_daily_volume=1_000_000,
            urgency="NORMAL",
        )
        # 10000/1M = 1% = not < 0.01, goes to >= 0.01 and < 0.05 -> VWAP
        assert isinstance(algo, VWAPExecutor)

    def test_boundary_5pct(self):
        """경계값: 정확히 5% ADV -> Iceberg"""
        algo = self.router.select_algorithm(
            order_quantity=50000,
            avg_daily_volume=1_000_000,
            urgency="NORMAL",
        )
        # 50000/1M = 5% = not < 0.05 -> Iceberg
        assert isinstance(algo, IcebergExecutor)

    def test_zero_adv_returns_iceberg(self):
        """ADV=0 -> participation_rate=1.0 -> Iceberg"""
        algo = self.router.select_algorithm(
            order_quantity=1000,
            avg_daily_volume=0,
            urgency="NORMAL",
        )
        assert isinstance(algo, IcebergExecutor)

    def test_high_urgency_overrides_size(self):
        """HIGH 긴급도는 주문 크기와 무관하게 TWAP"""
        algo = self.router.select_algorithm(
            order_quantity=1_000_000,
            avg_daily_volume=1_000_000,
            urgency="HIGH",
        )
        assert isinstance(algo, TWAPExecutor)

    def test_iceberg_visible_quantity_minimum(self):
        """Iceberg visible_quantity 최소 100"""
        algo = self.router.select_algorithm(
            order_quantity=1000,
            avg_daily_volume=10000,
            urgency="NORMAL",
        )
        # 1000/10000 = 10% -> Iceberg, visible = max(100, 50) = 100
        assert isinstance(algo, IcebergExecutor)
        assert algo.visible_quantity == 100

    def test_router_returns_correct_total_quantity(self):
        """라우터가 반환한 알고리즘의 total_quantity가 정확"""
        for qty in [500, 5000, 50000]:
            algo = self.router.select_algorithm(
                order_quantity=qty,
                avg_daily_volume=1_000_000,
                urgency="NORMAL",
            )
            assert algo.total_quantity == qty
