"""
Tests for StrategyService

Covers all 16 endpoint workflows:
  - CRUD: create, list, get, update, delete
  - Lifecycle: start, stop, pause
  - Performance: get_performance (with fills + fallback)
  - Backtesting: run_adhoc_backtest, run_strategy_backtest, list/get results
  - Optimization: run, status, cancel
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

import pytest

from app.domain.entities.strategy import (
    Strategy,
    StrategyParameter,
    StrategyPerformance,
    StrategyStatus,
    StrategyType,
)
from shared.core.timezone import KST
from app.domain.entities.strategy_computation import (
    OrderFillData,
    ParameterRangeData,
)
from app.application.services.strategy_service import StrategyService
from shared.core.exceptions import RecordNotFoundError, ValidationError


# -- Mock Repositories ----------------------------------------------------------


class MockStrategyRepository:
    """In-memory IStrategyRepository mock."""

    def __init__(self) -> None:
        self._store: Dict[str, Strategy] = {}

    async def create(self, strategy: Strategy, **kwargs: Any) -> Strategy:
        self._store[str(strategy.id)] = strategy
        return strategy

    async def get_by_id(self, strategy_id: UUID) -> Optional[Strategy]:
        return self._store.get(str(strategy_id))

    async def get_by_name(self, name: str) -> Optional[Strategy]:
        for s in self._store.values():
            if s.name == name:
                return s
        return None

    async def list_by_account(self, account_id: UUID, skip: int = 0, limit: int = 100) -> List[Strategy]:
        return list(self._store.values())[skip : skip + limit]

    async def list_by_type(self, strategy_type: StrategyType, skip: int = 0, limit: int = 100) -> List[Strategy]:
        return [s for s in self._store.values() if s.strategy_type == strategy_type][skip : skip + limit]

    async def list_by_status(self, status: StrategyStatus, skip: int = 0, limit: int = 100) -> List[Strategy]:
        return [s for s in self._store.values() if s.status == status][skip : skip + limit]

    async def list_active_strategies(self, account_id: Optional[UUID] = None, skip: int = 0, limit: int = 100) -> List[Strategy]:
        return [s for s in self._store.values() if s.status == StrategyStatus.ACTIVE]

    async def update(self, strategy: Strategy) -> Strategy:
        self._store[str(strategy.id)] = strategy
        return strategy

    async def delete(self, strategy_id: UUID) -> bool:
        key = str(strategy_id)
        if key in self._store:
            del self._store[key]
            return True
        return False


class MockStrategyQueryRepository:
    """In-memory IStrategyQueryRepository mock."""

    def __init__(self) -> None:
        self.account_map: Dict[str, int] = {}
        self.account_ids_map: Dict[str, List[int]] = {}
        self.fills: Dict[str, List[OrderFillData]] = {}
        self._strategies: List[Strategy] = []

    async def get_account_id_for_user(self, user_id: str) -> Optional[int]:
        return self.account_map.get(user_id)

    async def get_account_ids_for_user(self, user_id: str) -> List[int]:
        return self.account_ids_map.get(user_id, [])

    async def get_order_fills_for_strategy(self, strategy_id: str) -> List[OrderFillData]:
        return self.fills.get(strategy_id, [])

    async def list_strategies_by_account_ids(
        self,
        account_ids: List[int],
        status_filter: Optional[StrategyStatus] = None,
    ) -> List[Strategy]:
        result = list(self._strategies)
        if status_filter is not None:
            result = [s for s in result if s.status == status_filter]
        return result

    async def count_active_strategies_for_account(self, account_id: int) -> int:
        return sum(1 for s in self._strategies if s.status == StrategyStatus.ACTIVE)

    async def get_account_id_for_strategy(self, strategy_id: str) -> Optional[int]:
        return 1  # default test account


class MockBacktestService:
    """Minimal mock for BacktestService."""

    def __init__(self, result: Any = None) -> None:
        self._result = result or _default_backtest_result()

    async def run_backtest(self, **kwargs: Any) -> Any:
        return self._result


class MockCache:
    """Minimal Redis cache mock."""

    def __init__(self) -> None:
        self._store: Dict[str, Any] = {}
        self.client = self  # scan/get support

    async def set(self, key: str, value: Any, ttl: int = 0) -> None:
        self._store[key] = value

    async def get(self, key: str) -> Any:
        return self._store.get(key)

    async def scan(self, cursor: int = 0, match: str = "*", count: int = 100):
        keys = [k for k in self._store.keys() if k.startswith(match.replace("*", ""))]
        return (0, keys)


# -- Helpers --------------------------------------------------------------------


def _make_strategy(
    *,
    name: str = "Test Strategy",
    status: StrategyStatus = StrategyStatus.DRAFT,
    strategy_id: Optional[UUID] = None,
    target_symbols: Optional[List[str]] = None,
) -> Strategy:
    return Strategy(
        id=strategy_id or uuid.uuid4(),
        name=name,
        strategy_type=StrategyType.MOMENTUM,
        status=status,
        target_symbols=target_symbols or ["005930"],
    )


class _BtResult:
    """Fake BacktestResult with required attributes."""

    def __init__(self) -> None:
        self.strategy_id = "test"
        self.start_date = datetime(2024, 1, 1, tzinfo=KST)
        self.end_date = datetime(2024, 12, 31, tzinfo=KST)
        self.initial_capital = Decimal("10000000")
        self.final_capital = Decimal("12500000")
        self.total_trades = 10
        self.winning_trades = 7
        self.losing_trades = 3
        self.win_rate = 70.0
        self.total_pnl = Decimal("2500000")
        self.total_return_percent = 25.0
        self.sharpe_ratio = 1.85
        self.max_drawdown = Decimal("500000")
        self.max_drawdown_percent = 5.0
        self.execution_time_seconds = 1.23
        self.data_points_processed = 252


def _default_backtest_result() -> _BtResult:
    return _BtResult()


def _build_service(
    repo: Optional[MockStrategyRepository] = None,
    query_repo: Optional[MockStrategyQueryRepository] = None,
    bt_service: Optional[MockBacktestService] = None,
    cache: Optional[MockCache] = None,
) -> StrategyService:
    return StrategyService(
        repo=repo or MockStrategyRepository(),
        query_repo=query_repo or MockStrategyQueryRepository(),
        backtest_service=bt_service or MockBacktestService(),
        cache=cache or MockCache(),
    )


# -- CRUD Tests -----------------------------------------------------------------


class TestCreateStrategy:
    @pytest.mark.asyncio
    async def test_create_success(self):
        repo = MockStrategyRepository()
        qr = MockStrategyQueryRepository()
        qr.account_map["user1"] = 42
        svc = _build_service(repo=repo, query_repo=qr)

        result = await svc.create_strategy(
            name="My Strategy",
            strategy_type_str="momentum",
            description="Test",
            symbols=["005930"],
            parameters={"lookback": 20},
            risk_limits={"maxPositionSize": 10000000},
            user_id="user1",
        )
        assert result.name == "My Strategy"
        assert result.strategy_type == StrategyType.MOMENTUM
        assert result.status == StrategyStatus.DRAFT
        assert len(result.parameters) == 1
        assert result.max_position_size == Decimal("10000000")

    @pytest.mark.asyncio
    async def test_create_no_account_raises(self):
        svc = _build_service()
        with pytest.raises(ValidationError, match="계정"):
            await svc.create_strategy(
                name="X", strategy_type_str="custom", description=None,
                symbols=["A"], parameters={}, risk_limits={}, user_id="nouser",
            )

    @pytest.mark.asyncio
    async def test_create_unknown_type_defaults_custom(self):
        qr = MockStrategyQueryRepository()
        qr.account_map["u"] = 1
        svc = _build_service(query_repo=qr)

        result = await svc.create_strategy(
            name="X", strategy_type_str="unknown_type", description=None,
            symbols=["A"], parameters={}, risk_limits={}, user_id="u",
        )
        assert result.strategy_type == StrategyType.CUSTOM


class TestListStrategies:
    @pytest.mark.asyncio
    async def test_list_all(self):
        qr = MockStrategyQueryRepository()
        qr.account_ids_map["u"] = [1]
        s1 = _make_strategy(name="S1")
        s2 = _make_strategy(name="S2", status=StrategyStatus.ACTIVE)
        qr._strategies = [s1, s2]
        svc = _build_service(query_repo=qr)

        result = await svc.list_strategies("u")
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_list_with_status_filter(self):
        qr = MockStrategyQueryRepository()
        qr.account_ids_map["u"] = [1]
        qr._strategies = [
            _make_strategy(name="Active", status=StrategyStatus.ACTIVE),
            _make_strategy(name="Draft", status=StrategyStatus.DRAFT),
        ]
        svc = _build_service(query_repo=qr)

        result = await svc.list_strategies("u", "active")
        assert len(result) == 1
        assert result[0].status == StrategyStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_list_invalid_filter_raises(self):
        svc = _build_service()
        with pytest.raises(ValidationError, match="유효하지 않은 상태 필터"):
            await svc.list_strategies("u", "INVALID")


class TestGetStrategy:
    @pytest.mark.asyncio
    async def test_found(self):
        repo = MockStrategyRepository()
        s = _make_strategy(name="Found Me")
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        result = await svc.get_strategy(str(s.id))
        assert result.name == "Found Me"

    @pytest.mark.asyncio
    async def test_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.get_strategy(str(uuid.uuid4()))


class TestUpdateStrategy:
    @pytest.mark.asyncio
    async def test_update_name(self):
        repo = MockStrategyRepository()
        s = _make_strategy(name="Old")
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        result = await svc.update_strategy(str(s.id), name="New")
        assert result.name == "New"

    @pytest.mark.asyncio
    async def test_update_parameters(self):
        repo = MockStrategyRepository()
        s = _make_strategy()
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        result = await svc.update_strategy(
            str(s.id), parameters={"fast": 5, "slow": 20},
        )
        assert len(result.parameters) == 2

    @pytest.mark.asyncio
    async def test_update_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.update_strategy(str(uuid.uuid4()), name="X")


class TestDeleteStrategy:
    @pytest.mark.asyncio
    async def test_delete_success(self):
        repo = MockStrategyRepository()
        s = _make_strategy(status=StrategyStatus.DRAFT)
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        await svc.delete_strategy(str(s.id))
        assert str(s.id) not in repo._store

    @pytest.mark.asyncio
    async def test_delete_active_raises(self):
        repo = MockStrategyRepository()
        s = _make_strategy(status=StrategyStatus.ACTIVE)
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        with pytest.raises(ValidationError, match="활성 전략"):
            await svc.delete_strategy(str(s.id))

    @pytest.mark.asyncio
    async def test_delete_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.delete_strategy(str(uuid.uuid4()))


# -- Lifecycle Tests ------------------------------------------------------------


class TestStartStrategy:
    @pytest.mark.asyncio
    async def test_start_draft(self):
        repo = MockStrategyRepository()
        s = _make_strategy(status=StrategyStatus.DRAFT)
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        result = await svc.start_strategy(str(s.id))
        assert result.status == StrategyStatus.ACTIVE
        assert result.is_enabled is True
        assert result.activated_at is not None

    @pytest.mark.asyncio
    async def test_start_already_active_raises(self):
        repo = MockStrategyRepository()
        s = _make_strategy(status=StrategyStatus.ACTIVE)
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        with pytest.raises(ValidationError, match="이미 활성"):
            await svc.start_strategy(str(s.id))

    @pytest.mark.asyncio
    async def test_start_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.start_strategy(str(uuid.uuid4()))


class TestStopStrategy:
    @pytest.mark.asyncio
    async def test_stop_active(self):
        repo = MockStrategyRepository()
        s = _make_strategy(status=StrategyStatus.ACTIVE)
        s.is_enabled = True
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        result = await svc.stop_strategy(str(s.id))
        assert result.status == StrategyStatus.STOPPED
        assert result.is_enabled is False

    @pytest.mark.asyncio
    async def test_stop_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.stop_strategy(str(uuid.uuid4()))


class TestPauseStrategy:
    @pytest.mark.asyncio
    async def test_pause_active(self):
        repo = MockStrategyRepository()
        s = _make_strategy(status=StrategyStatus.ACTIVE)
        s.is_enabled = True
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        result = await svc.pause_strategy(str(s.id))
        assert result.status == StrategyStatus.PAUSED
        assert result.is_enabled is False

    @pytest.mark.asyncio
    async def test_pause_not_active_raises(self):
        repo = MockStrategyRepository()
        s = _make_strategy(status=StrategyStatus.DRAFT)
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        with pytest.raises(ValidationError):
            await svc.pause_strategy(str(s.id))

    @pytest.mark.asyncio
    async def test_pause_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.pause_strategy(str(uuid.uuid4()))


# -- Performance Tests ----------------------------------------------------------


class TestGetPerformance:
    @pytest.mark.asyncio
    async def test_with_real_fills(self):
        repo = MockStrategyRepository()
        s = _make_strategy()
        repo._store[str(s.id)] = s

        qr = MockStrategyQueryRepository()
        qr.fills[str(s.id)] = [
            OrderFillData("BUY", "A", Decimal("10"), Decimal("100")),
            OrderFillData("SELL", "A", Decimal("10"), Decimal("120")),
        ]
        svc = _build_service(repo=repo, query_repo=qr)

        metrics = await svc.get_performance(str(s.id))
        assert metrics.total_trades == 1
        assert metrics.total_pnl == Decimal("200")
        assert metrics.winning_trades == 1

    @pytest.mark.asyncio
    async def test_fallback_to_stored_performance(self):
        repo = MockStrategyRepository()
        s = _make_strategy()
        s.performance = StrategyPerformance(
            total_trades=50,
            winning_trades=30,
            losing_trades=20,
            total_pnl=Decimal("5000000"),
            win_rate=Decimal("60"),
            sharpe_ratio=Decimal("1.5"),
            max_drawdown=Decimal("200000"),
            average_win=Decimal("250000"),
            average_loss=Decimal("100000"),
        )
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        metrics = await svc.get_performance(str(s.id))
        assert metrics.total_trades == 50
        assert metrics.win_rate == 60.0

    @pytest.mark.asyncio
    async def test_performance_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.get_performance(str(uuid.uuid4()))


# -- Backtest Tests -------------------------------------------------------------


class TestRunAdhocBacktest:
    @pytest.mark.asyncio
    async def test_success(self):
        svc = _build_service()
        data = await svc.run_adhoc_backtest(
            symbol="005930",
            strategy_type="ma_cross",
            start_date_str="2024-01-01",
            end_date_str="2024-12-31",
            initial_capital=10000000,
            parameters={"short_ma": 20, "long_ma": 50},
        )
        assert data["result"]["total_trades"] == 10
        assert isinstance(data["strategy_id"], str)
        assert data["strategy_id"].startswith("adhoc_")

    @pytest.mark.asyncio
    async def test_invalid_dates_raises(self):
        svc = _build_service()
        with pytest.raises(ValueError, match="시작일"):
            await svc.run_adhoc_backtest(
                symbol="005930",
                strategy_type="ma_cross",
                start_date_str="2024-12-31",
                end_date_str="2024-01-01",
                initial_capital=10000000,
                parameters={},
            )


class TestRunStrategyBacktest:
    @pytest.mark.asyncio
    async def test_success(self):
        repo = MockStrategyRepository()
        s = _make_strategy()
        repo._store[str(s.id)] = s
        svc = _build_service(repo=repo)

        data = await svc.run_strategy_backtest(
            str(s.id),
            start_date=datetime(2024, 1, 1, tzinfo=KST),
            end_date=datetime(2024, 12, 31, tzinfo=KST),
            initial_capital=10000000,
        )
        assert data["result"]["total_trades"] == 10

    @pytest.mark.asyncio
    async def test_not_found_raises(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.run_strategy_backtest(
                str(uuid.uuid4()),
                start_date=datetime(2024, 1, 1, tzinfo=KST),
                end_date=datetime(2024, 12, 31, tzinfo=KST),
                initial_capital=10000000,
            )


class TestListBacktestResults:
    @pytest.mark.asyncio
    async def test_empty_cache(self):
        svc = _build_service()
        result = await svc.list_backtest_results()
        assert result == []

    @pytest.mark.asyncio
    async def test_with_cached_results(self):
        cache = MockCache()
        cache._store["backtest:result:abc"] = {"strategy_id": "abc", "total_trades": 5}
        svc = _build_service(cache=cache)
        results = await svc.list_backtest_results()
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_no_cache(self):
        svc = StrategyService(
            repo=MockStrategyRepository(),
            query_repo=MockStrategyQueryRepository(),
            cache=None,
        )
        assert await svc.list_backtest_results() == []


class TestGetBacktestResult:
    @pytest.mark.asyncio
    async def test_found(self):
        cache = MockCache()
        cache._store["backtest:result:id1"] = {"strategy_id": "abc"}
        await cache.set("backtest:result:id1", {"strategy_id": "abc"})
        svc = _build_service(cache=cache)
        result = await svc.get_backtest_result("id1")
        assert result["strategy_id"] == "abc"

    @pytest.mark.asyncio
    async def test_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            await svc.get_backtest_result("nonexistent")


# -- Optimization Tests ---------------------------------------------------------


class TestRunOptimization:
    @pytest.mark.asyncio
    async def test_success(self):
        svc = _build_service()
        result = await svc.run_optimization(
            strategy_id_int=1,
            parameter_ranges={"fast": ParameterRangeData(5.0, 7.0, 1.0)},
            metric="sharpe_ratio",
            start_date="2024-01-01",
            end_date="2024-12-31",
            initial_capital=10000000,
        )
        assert result["status"] == "completed"
        assert result["total_combinations"] == 3
        assert len(result["results"]) == 3
        assert result["best_result"] is not None

    @pytest.mark.asyncio
    async def test_too_many_combinations_raises(self):
        svc = _build_service()
        with pytest.raises(ValidationError, match="조합이 너무 많습니다"):
            await svc.run_optimization(
                strategy_id_int=1,
                parameter_ranges={
                    "a": ParameterRangeData(0.0, 100.0, 1.0),
                    "b": ParameterRangeData(0.0, 100.0, 1.0),
                },
                metric="sharpe_ratio",
                start_date=None,
                end_date=None,
                initial_capital=10000000,
            )


class TestGetOptimizationStatus:
    def test_found(self):
        svc = _build_service()
        task_id = "test-task-id"
        StrategyService._optimization_tasks[task_id] = {
            "task_id": task_id,
            "status": "completed",
        }
        result = svc.get_optimization_status(task_id)
        assert result["status"] == "completed"
        # Cleanup
        del StrategyService._optimization_tasks[task_id]

    def test_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            svc.get_optimization_status("nonexistent")


class TestCancelOptimization:
    def test_cancel_success(self):
        svc = _build_service()
        task_id = "cancel-me"
        StrategyService._optimization_tasks[task_id] = {
            "task_id": task_id,
            "status": "completed",
        }
        result = svc.cancel_optimization(task_id)
        assert "취소" in result["message"]
        assert StrategyService._optimization_tasks[task_id]["status"] == "failed"
        # Cleanup
        del StrategyService._optimization_tasks[task_id]

    def test_cancel_not_found(self):
        svc = _build_service()
        with pytest.raises(RecordNotFoundError):
            svc.cancel_optimization("nonexistent")
