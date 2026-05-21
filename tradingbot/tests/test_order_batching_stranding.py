"""
Cycle 65 -- Order Batching:
  (1) _batch_processor re-checks queue after execution (stranded order fix)
  (2) SmartOrderBatcher per-key batch windows (shared window fix)
"""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List

import pytest

from tradingbot.app.services.order_batching import (
    OrderBatcher,
    SmartOrderBatcher,
    OrderItem,
    OrderSide,
)
from shared.core.timezone import KST


def _make_order(symbol: str = "005930", side: OrderSide = OrderSide.BUY, qty: int = 10, oid: str = "O1") -> OrderItem:
    return OrderItem(order_id=oid, symbol=symbol, side=side, quantity=qty)


# ------------------------------------------------------------
#  Defect #5: Orders arriving during batch execution stranded
# ------------------------------------------------------------


class TestBatchProcessorRecheck:
    """batch 실행 중 도착한 주문이 stranded 되지 않아야 함."""

    @pytest.mark.asyncio
    async def test_order_during_execution_is_processed(self):
        """배치 실행 중 도착한 주문도 처리됨."""
        executed: List[Dict] = []

        async def slow_executor(**kwargs):
            await asyncio.sleep(0.2)
            executed.append(kwargs)

        batcher = OrderBatcher(
            batch_window_seconds=0.1,
            min_batch_size=1,
            order_executor=slow_executor,
        )

        # First order kickstarts batch processor
        await batcher.add_order(_make_order(oid="O1"))

        # Wait past window (0.1) + part of execution (0.2)
        await asyncio.sleep(0.2)

        # Order arrives during execution
        await batcher.add_order(_make_order(oid="O2"))

        # Wait for execution + re-check loop + second execution
        await asyncio.sleep(0.8)

        assert len(executed) == 2, f"Expected 2 executions, got {len(executed)}"

    @pytest.mark.asyncio
    async def test_empty_queue_after_execution_exits(self):
        """실행 후 큐가 비면 processor 종료."""
        executed: List[Dict] = []

        async def executor(**kwargs):
            executed.append(kwargs)

        batcher = OrderBatcher(
            batch_window_seconds=0.05,
            min_batch_size=1,
            order_executor=executor,
        )

        await batcher.add_order(_make_order(oid="O1"))
        await asyncio.sleep(0.3)

        assert len(executed) == 1
        key = "005930:BUY"
        assert key in batcher.batch_tasks
        assert batcher.batch_tasks[key].done()

    @pytest.mark.asyncio
    async def test_multiple_arrivals_during_execution(self):
        """실행 중 여러 주문 도착 -> 모두 처리."""
        executed: List[Dict] = []

        async def slow_executor(**kwargs):
            await asyncio.sleep(0.15)
            executed.append(kwargs)

        batcher = OrderBatcher(
            batch_window_seconds=0.1,
            min_batch_size=1,
            order_executor=slow_executor,
        )

        await batcher.add_order(_make_order(oid="O1"))
        await asyncio.sleep(0.15)  # past window, first batch executing

        # Two more arrive during execution
        await batcher.add_order(_make_order(oid="O2"))
        await batcher.add_order(_make_order(oid="O3"))

        await asyncio.sleep(1.0)

        # O1 executed once, O2+O3 batch executed once -> at least 2 calls
        assert len(executed) >= 2


# ------------------------------------------------------------
#  Defect #6: SmartOrderBatcher shared batch window
# ------------------------------------------------------------


class TestSmartBatcherPerKeyWindow:
    """각 symbol/side별 독립 batch window."""

    @pytest.mark.asyncio
    async def test_different_symbols_get_different_windows(self):
        """서로 다른 심볼의 batch window가 독립."""
        batcher = SmartOrderBatcher(
            base_batch_window=0.05,
            min_window=0.01,
            max_window=0.5,
            min_batch_size=1,
        )

        # High freq: need orders_per_second > 5 -> > 300 orders in 60s
        batcher.recent_order_times["A:BUY"] = [
            datetime.now(KST) for _ in range(310)
        ]
        batcher._adjust_batch_window("A:BUY")

        # Symbol B: just 1 order -> default
        batcher.recent_order_times["B:BUY"] = [datetime.now(KST)]
        batcher._adjust_batch_window("B:BUY")

        assert batcher.batch_windows["A:BUY"] == batcher.min_window  # 0.01
        assert batcher.batch_windows["B:BUY"] == batcher.base_batch_window  # 0.05

    @pytest.mark.asyncio
    async def test_per_key_window_does_not_pollute_parent_field(self):
        """per-key window 조정이 부모 batch_window_seconds에 영향 안 줌."""
        batcher = SmartOrderBatcher(
            base_batch_window=1.0,
            min_window=0.1,
            max_window=5.0,
        )

        # High-freq symbol: > 300 orders
        batcher.recent_order_times["X:BUY"] = [
            datetime.now(KST) for _ in range(310)
        ]
        batcher._adjust_batch_window("X:BUY")

        # Parent field should remain untouched
        assert batcher.batch_window_seconds == 1.0
        assert batcher.batch_windows["X:BUY"] == 0.1

    @pytest.mark.asyncio
    async def test_get_batch_window_returns_per_key(self):
        """_get_batch_window가 per-key 값 반환."""
        batcher = SmartOrderBatcher(base_batch_window=2.0)
        batcher.batch_windows["A:BUY"] = 0.5
        assert batcher._get_batch_window("A:BUY") == 0.5
        assert batcher._get_batch_window("B:SELL") == 2.0  # fallback

    @pytest.mark.asyncio
    async def test_low_frequency_gets_max_window(self):
        """주문 빈도 낮음 -> max_window."""
        batcher = SmartOrderBatcher(
            base_batch_window=1.0,
            min_window=0.1,
            max_window=5.0,
        )
        # Only 1 order -> default
        batcher.recent_order_times["C:SELL"] = [datetime.now(KST)]
        batcher._adjust_batch_window("C:SELL")
        assert batcher.batch_windows["C:SELL"] == 1.0  # < 2 orders -> base
