"""
Strategy Application Service

Orchestrates strategy CRUD, lifecycle control, performance computation,
backtesting, and parameter optimization.

Application layer -- coordinates domain entities, repositories,
and infrastructure services.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx

from shared.core.config import settings
from shared.core.exceptions import RecordNotFoundError, ValidationError
from shared.core.logger import get_logger

from app.domain.entities.strategy import (
    Strategy,
    StrategyParameter,
    StrategyPerformance,
    StrategyStatus,
    StrategyType,
)
from shared.core.timezone import KST
from app.domain.entities.strategy_computation import (
    BASE_CAPITAL,
    BACKTEST_CACHE_TTL,
    ParameterRangeData,
    PerformanceMetrics,
    compute_performance_metrics,
    generate_param_combinations,
    match_trades_fifo,
    validate_date_range,
)
from app.domain.repositories.strategy_repository import IStrategyRepository
from app.domain.repositories.strategy_query_repository import IStrategyQueryRepository

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class StrategyService:
    """Application service encapsulating all strategy business workflows.

    Args:
        repo: Core strategy CRUD repository.
        query_repo: Supplementary query repository (accounts, fills, listing).
        backtest_service: Backtest execution service (may be ``None``).
        cache: Redis cache instance (may be ``None``).
    """

    # Class-level in-memory task store (shared across instances).
    _optimization_tasks: Dict[str, Dict[str, Any]] = {}

    def __init__(
        self,
        repo: IStrategyRepository,
        query_repo: IStrategyQueryRepository,
        backtest_service: Any = None,
        cache: Any = None,
    ) -> None:
        self._repo = repo
        self._query_repo = query_repo
        self._backtest_service = backtest_service
        self._cache = cache

    # -- helpers -------------------------------------------------------------

    async def _get_or_raise(self, strategy_id: str) -> Strategy:
        """Retrieve a strategy by UUID or raise :class:`RecordNotFoundError`."""
        from uuid import UUID as _UUID

        strategy = await self._repo.get_by_id(_UUID(strategy_id))
        if strategy is None:
            raise RecordNotFoundError("Strategy", strategy_id)
        return strategy

    # -- CRUD ---------------------------------------------------------------

    async def create_strategy(
        self,
        *,
        name: str,
        strategy_type_str: str,
        description: Optional[str],
        symbols: List[str],
        parameters: Dict[str, Any],
        risk_limits: Dict[str, Any],
        user_id: str,
    ) -> Strategy:
        """Create a new strategy associated with the user's account.

        Args:
            name: Strategy name.
            strategy_type_str: Strategy type as a string (e.g. ``"momentum"``).
            description: Optional description.
            symbols: Target stock symbols.
            parameters: Key-value parameter map.
            risk_limits: Risk management limits (``maxPositionSize``, ``maxDailyLoss``).
            user_id: Authenticated user identifier.

        Returns:
            Created :class:`Strategy` domain entity.

        Raises:
            ValidationError: If the user has no account or parameters are invalid.
        """
        account_id = await self._query_repo.get_account_id_for_user(user_id)
        if account_id is None:
            raise ValidationError("계정을 먼저 생성해야 합니다")

        # Resolve strategy type
        upper = strategy_type_str.upper()
        strategy_type = (
            StrategyType[upper] if hasattr(StrategyType, upper) else StrategyType.CUSTOM
        )

        # Prevent duplicate: same account + same strategy type
        existing = await self._query_repo.list_strategies_by_account_ids(
            [account_id], status_filter=None,
        )
        for s in existing:
            if s.strategy_type == strategy_type and s.status != StrategyStatus.STOPPED:
                raise ValidationError(
                    f"이 계좌에 동일한 전략 타입({strategy_type_str})이 이미 존재합니다. "
                    "기존 전략을 삭제하거나 중지한 후 새 전략을 생성하세요."
                )

        # Build parameter list
        param_list = [
            StrategyParameter(name=k, value=v, data_type=type(v).__name__)
            for k, v in parameters.items()
        ]

        max_position = risk_limits.get("maxPositionSize")
        max_loss = risk_limits.get("maxDailyLoss")

        strategy = Strategy(
            name=name,
            strategy_type=strategy_type,
            description=description,
            target_symbols=symbols,
            parameters=param_list,
            max_position_size=Decimal(str(max_position)) if max_position else None,
            max_daily_loss=Decimal(str(max_loss)) if max_loss else None,
            status=StrategyStatus.DRAFT,
        )

        # The concrete StrategyRepository.create() accepts extra ``account_id``
        created = await self._repo.create(strategy, account_id=account_id)  # type: ignore[call-arg]
        logger.info("Strategy created", strategy_id=str(created.id), name=name)
        return created

    async def list_strategies(
        self,
        user_id: str,
        status_filter: Optional[str] = None,
    ) -> List[Strategy]:
        """List strategies owned by *user_id*.

        Args:
            user_id: Authenticated user identifier.
            status_filter: Optional status string (e.g. ``"active"``).

        Returns:
            List of :class:`Strategy` domain entities.

        Raises:
            ValidationError: If the status filter string is invalid.
        """
        account_ids = await self._query_repo.get_account_ids_for_user(user_id)

        parsed_status: Optional[StrategyStatus] = None
        if status_filter:
            try:
                parsed_status = StrategyStatus(status_filter.upper())
            except ValueError:
                raise ValidationError(f"유효하지 않은 상태 필터: {status_filter}")

        return await self._query_repo.list_strategies_by_account_ids(
            account_ids, status_filter=parsed_status,
        )

    async def get_strategy(self, strategy_id: str) -> Strategy:
        """Retrieve a single strategy by UUID.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
        """
        return await self._get_or_raise(strategy_id)

    async def update_strategy(
        self,
        strategy_id: str,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        symbols: Optional[List[str]] = None,
        parameters: Optional[Dict[str, Any]] = None,
        risk_limits: Optional[Dict[str, Any]] = None,
    ) -> Strategy:
        """Partially update a strategy.

        Only non-``None`` fields are applied.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
        """
        existing = await self._get_or_raise(strategy_id)

        if name is not None:
            existing.name = name
        if description is not None:
            existing.description = description
        if symbols is not None:
            existing.target_symbols = symbols

        existing.updated_at = _now_kst()

        if parameters is not None:
            existing.parameters = [
                StrategyParameter(name=k, value=v, data_type=type(v).__name__)
                for k, v in parameters.items()
            ]

        if risk_limits is not None:
            mp = risk_limits.get("maxPositionSize")
            ml = risk_limits.get("maxDailyLoss")
            if mp is not None:
                existing.max_position_size = Decimal(str(mp))
            if ml is not None:
                existing.max_daily_loss = Decimal(str(ml))

        updated = await self._repo.update(existing)
        logger.info("Strategy updated", strategy_id=strategy_id)
        return updated

    async def delete_strategy(self, strategy_id: str) -> None:
        """Delete a strategy.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
            ValidationError: If the strategy is currently ACTIVE.
        """
        existing = await self._get_or_raise(strategy_id)

        if existing.status == StrategyStatus.ACTIVE:
            raise ValidationError("활성 전략은 삭제할 수 없습니다. 먼저 중지하세요.")

        from uuid import UUID as _UUID

        deleted = await self._repo.delete(_UUID(strategy_id))
        if not deleted:
            raise RecordNotFoundError("Strategy", strategy_id)

        logger.info("Strategy deleted", strategy_id=strategy_id)

    # -- Lifecycle control --------------------------------------------------

    async def start_strategy(self, strategy_id: str) -> Strategy:
        """Activate a strategy for live trading.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
            ValidationError: If the strategy is already active or the
                account already has an active strategy.
        """
        strategy = await self._get_or_raise(strategy_id)

        if strategy.status == StrategyStatus.ACTIVE:
            raise ValidationError("전략이 이미 활성 상태입니다")

        # 1-account-1-active-strategy constraint
        account_id = await self._query_repo.get_account_id_for_strategy(strategy_id)
        if account_id is not None:
            active_count = await self._query_repo.count_active_strategies_for_account(account_id)
            if active_count > 0:
                raise ValidationError(
                    "이 계좌에 이미 활성 전략이 있습니다. "
                    "기존 전략을 중지한 후 새 전략을 시작하세요."
                )

        strategy.status = StrategyStatus.ACTIVE
        strategy.is_enabled = True
        strategy.activated_at = _now_kst()
        strategy.updated_at = _now_kst()

        updated = await self._repo.update(strategy)

        # Notify tradingbot to start
        await self._notify_bot_start(updated)

        logger.info("Strategy started", strategy_id=strategy_id)
        return updated

    async def stop_strategy(self, strategy_id: str) -> Strategy:
        """Stop a strategy.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
        """
        strategy = await self._get_or_raise(strategy_id)
        was_active = strategy.status == StrategyStatus.ACTIVE
        strategy.stop()
        updated = await self._repo.update(strategy)

        # Notify tradingbot to stop
        if was_active:
            await self._notify_bot_stop()

        logger.info("Strategy stopped", strategy_id=strategy_id)
        return updated

    async def pause_strategy(self, strategy_id: str) -> Strategy:
        """Pause an active strategy.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
            ValidationError: If the strategy is not ACTIVE.
        """
        strategy = await self._get_or_raise(strategy_id)
        try:
            strategy.pause()
        except ValueError as exc:
            raise ValidationError(str(exc))
        updated = await self._repo.update(strategy)
        logger.info("Strategy paused", strategy_id=strategy_id)
        return updated

    # -- Bot Communication --------------------------------------------------

    @staticmethod
    def _bot_url() -> str:
        """Return the tradingbot internal base URL."""
        host = getattr(settings, "tradingbot_host", "trading-bot")
        port = getattr(settings, "tradingbot_port", 8001)
        return f"http://{host}:{port}"

    async def _notify_bot_start(self, strategy: Strategy) -> None:
        """Send start command to the tradingbot service (best-effort).

        Symbol resolution order:
        1. Strategy's own target_symbols (if non-empty)
        2. Owner's default watchlist (관심 종목)
        3. Fallback: empty list (bot engine will auto-load from stocks table)
        """
        symbols = strategy.target_symbols or []

        # Resolve watchlist symbols when strategy has none
        if not symbols:
            try:
                account_id = await self._query_repo.get_account_id_for_strategy(
                    str(strategy.id)
                )
                if account_id is not None:
                    symbols = await self._query_repo.get_watchlist_symbols_for_account(
                        account_id
                    )
                    if symbols:
                        logger.info(
                            "Resolved %d watchlist symbols for strategy %s",
                            len(symbols), strategy.name,
                        )
            except Exception as exc:
                logger.warning("Failed to resolve watchlist symbols: %s", exc)

        url = f"{self._bot_url()}/control/start"
        payload = {
            "strategy": strategy.strategy_type.value,
            "symbols": symbols,
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 409:
                    logger.warning("Bot already running, skipping start")
                elif resp.status_code >= 400:
                    logger.error("Bot start failed: %s %s", resp.status_code, resp.text)
                else:
                    logger.info("Bot started successfully for strategy %s", strategy.name)
        except Exception as exc:
            logger.error("Failed to contact tradingbot: %s", exc)

    async def _notify_bot_stop(self) -> None:
        """Send stop command to the tradingbot service (best-effort)."""
        url = f"{self._bot_url()}/control/stop"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url)
                if resp.status_code >= 400:
                    logger.error("Bot stop failed: %s %s", resp.status_code, resp.text)
                else:
                    logger.info("Bot stopped successfully")
        except Exception as exc:
            logger.error("Failed to contact tradingbot: %s", exc)

    # -- Performance --------------------------------------------------------

    async def get_performance(self, strategy_id: str) -> PerformanceMetrics:
        """Compute live performance metrics from order fills.

        Falls back to the stored :class:`StrategyPerformance` metadata
        when no real trades are found.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
        """
        strategy = await self._get_or_raise(strategy_id)

        fills = await self._query_repo.get_order_fills_for_strategy(strategy_id)
        matches = match_trades_fifo(fills)
        metrics = compute_performance_metrics(matches)

        # When no real trades found, fall back to stored metadata
        if metrics.total_trades == 0:
            perf = strategy.performance
            return PerformanceMetrics(
                total_trades=perf.total_trades,
                winning_trades=perf.winning_trades,
                losing_trades=perf.losing_trades,
                total_pnl=perf.total_pnl,
                win_rate=float(perf.win_rate),
                average_win=perf.average_win,
                average_loss=perf.average_loss,
                sharpe_ratio=float(perf.sharpe_ratio) if perf.sharpe_ratio else 0.0,
                max_drawdown=perf.max_drawdown,
                pnl_percent=(
                    (float(perf.total_pnl) / float(BASE_CAPITAL)) * 100
                    if perf.total_pnl
                    else 0.0
                ),
            )

        return metrics

    # -- Backtesting --------------------------------------------------------

    async def run_adhoc_backtest(
        self,
        *,
        symbol: str,
        strategy_type: str,
        start_date_str: str,
        end_date_str: str,
        initial_capital: float,
        parameters: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Run a backtest with inline configuration (no saved strategy).

        Returns:
            Dict of backtest results suitable for presentation conversion.

        Raises:
            ValidationError: If the date range is invalid.
        """
        from app.application.services.backtest import BacktestService, StrategyConfig

        start_dt = datetime.fromisoformat(start_date_str)
        end_dt = datetime.fromisoformat(end_date_str)
        validate_date_range(start_dt, end_dt)

        adhoc_id = f"adhoc_{uuid.uuid4().hex[:8]}"
        params = dict(parameters)

        risk_mgmt: Dict[str, Any] = {}
        for key in ("stop_loss_pct", "take_profit_pct", "max_position_pct"):
            if key in params:
                risk_mgmt[key] = params.pop(key)

        strategy_config = StrategyConfig(
            strategy_id=adhoc_id,
            name=f"Ad-hoc {strategy_type}",
            strategy_type=strategy_type.upper(),
            parameters=params,
            entry_rules={},
            exit_rules={},
            risk_management=risk_mgmt,
            symbols=[symbol],
        )

        result = await self._backtest_service.run_backtest(
            strategy_id=adhoc_id,
            start_date=start_dt,
            end_date=end_dt,
            symbols=[symbol],
            initial_capital=Decimal(str(initial_capital or 10_000_000)),
            timeframe="1d",
            strategy_config_override=strategy_config,
        )

        response_data = self._result_to_dict(result, adhoc_id)

        # Cache result (best-effort)
        await self._cache_backtest_result(adhoc_id, response_data)

        return response_data

    async def run_strategy_backtest(
        self,
        strategy_id: str,
        *,
        start_date: datetime,
        end_date: datetime,
        initial_capital: float,
        timeframe: str = "1d",
        symbols_override: Optional[List[str]] = None,
        parameters_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run a backtest for a saved strategy.

        Raises:
            RecordNotFoundError: If the strategy does not exist.
            ValidationError: If the date range is invalid.
        """
        strategy = await self._get_or_raise(strategy_id)
        validate_date_range(start_date, end_date)

        symbols = symbols_override or strategy.target_symbols or ["005930"]

        # Build strategy config override if parameters were provided
        strategy_config_override = None
        if parameters_override:
            from app.application.services.backtest import StrategyConfig as BtStrategyConfig
            # Extract strategy_type_override if present
            type_override = parameters_override.pop("strategy_type_override", None)
            # Extract risk management from nested key or top-level
            risk_mgmt = parameters_override.pop("risk_management", {})
            # Convert strategy.parameters (List[StrategyParameter]) to dict
            base_params: Dict[str, Any] = {}
            if hasattr(strategy.parameters, '__iter__'):
                for p in strategy.parameters:
                    if hasattr(p, 'name') and hasattr(p, 'value'):
                        base_params[p.name] = p.value
                    elif isinstance(p, dict):
                        base_params.update(p)
            elif isinstance(strategy.parameters, dict):
                base_params = dict(strategy.parameters)
            merged_params = {**base_params, **parameters_override}
            # Build risk management from strategy fields + override
            base_risk: Dict[str, Any] = {}
            if strategy.max_daily_loss is not None:
                base_risk["stop_loss_pct"] = float(strategy.max_daily_loss)
            if strategy.max_drawdown_limit is not None:
                base_risk["take_profit_pct"] = float(strategy.max_drawdown_limit)
            base_risk.update(risk_mgmt)
            # Determine strategy type: override > saved strategy
            effective_type = type_override or (
                strategy.strategy_type.value if hasattr(strategy.strategy_type, 'value')
                else (strategy.strategy_type or "MOMENTUM")
            )
            strategy_config_override = BtStrategyConfig(
                strategy_id=strategy_id,
                name=strategy.name,
                strategy_type=effective_type,
                parameters=merged_params,
                entry_rules={},
                exit_rules={},
                risk_management=base_risk,
                symbols=symbols,
            )

        result = await self._backtest_service.run_backtest(
            strategy_id=strategy_id,
            start_date=start_date,
            end_date=end_date,
            symbols=symbols,
            initial_capital=Decimal(str(initial_capital)),
            timeframe=timeframe,
            strategy_config_override=strategy_config_override,
        )

        response_data = self._result_to_dict(result, strategy_id)

        # Cache result + latest reference (best-effort)
        backtest_id = f"{strategy_id}_{int(datetime.now(KST).timestamp())}"
        await self._cache_backtest_result(backtest_id, response_data)
        await self._cache_set_safe(
            f"backtest:latest:{strategy_id}", backtest_id, BACKTEST_CACHE_TTL,
        )

        return response_data

    async def list_backtest_results(
        self,
        limit: int = 10,
        strategy_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Scan Redis for cached backtest results.

        Returns:
            List of backtest result dicts (up to *limit*).
        """
        if self._cache is None or getattr(self._cache, "client", None) is None:
            return []

        results: List[Dict[str, Any]] = []
        cursor = 0
        pattern = "backtest:result:*"

        try:
            while True:
                cursor, keys = await self._cache.client.scan(
                    cursor=cursor, match=pattern, count=100,
                )
                for key in keys:
                    if len(results) >= limit:
                        break
                    raw = await self._cache.client.get(key)
                    if raw:
                        data = json.loads(raw) if isinstance(raw, str) else raw
                        if (
                            strategy_filter
                            and strategy_filter.lower()
                            not in data.get("strategy_id", "").lower()
                        ):
                            continue
                        results.append(data)
                if cursor == 0 or len(results) >= limit:
                    break
        except Exception as exc:
            logger.warning("Failed to list backtest results", error=str(exc))

        return results[:limit]

    async def get_backtest_result(self, backtest_id: str) -> Dict[str, Any]:
        """Retrieve a single cached backtest result.

        Raises:
            RecordNotFoundError: If the result is not found in cache.
        """
        if self._cache is None:
            raise RecordNotFoundError("BacktestResult", backtest_id)

        cached = await self._cache.get(f"backtest:result:{backtest_id}")
        if cached is None:
            raise RecordNotFoundError("BacktestResult", backtest_id)

        return cached

    # -- Optimisation -------------------------------------------------------

    async def run_optimization(
        self,
        *,
        strategy_id_int: int,
        parameter_ranges: Dict[str, ParameterRangeData],
        metric: str,
        start_date: Optional[str],
        end_date: Optional[str],
        initial_capital: float,
    ) -> Dict[str, Any]:
        """Run grid-search parameter optimisation.

        Raises:
            ValidationError: If no valid combinations or too many.
        """
        strategy_id_str = str(strategy_id_int)

        # Try to load strategy for target symbols
        try:
            strategy = await self._repo.get_by_id(
                uuid.UUID(int=strategy_id_int),
            )
        except (ValueError, Exception):
            strategy = None

        # Domain validation + combination generation
        try:
            combinations = generate_param_combinations(parameter_ranges)
        except ValueError as exc:
            raise ValidationError(str(exc))

        total = len(combinations)
        task_id = str(uuid.uuid4())
        started_at = datetime.now(KST).isoformat()

        start_dt = (
            datetime.fromisoformat(start_date)
            if start_date
            else datetime(2024, 1, 1, tzinfo=KST)
        )
        end_dt = (
            datetime.fromisoformat(end_date)
            if end_date
            else datetime(2024, 12, 31, tzinfo=KST)
        )
        capital = Decimal(str(initial_capital or 10_000_000))
        target_symbols = strategy.target_symbols if strategy else ["005930"]

        results: List[Dict[str, Any]] = []
        for combo in combinations:
            try:
                bt_result = await self._backtest_service.run_backtest(
                    strategy_id=strategy_id_str,
                    start_date=start_dt,
                    end_date=end_dt,
                    symbols=target_symbols,
                    initial_capital=capital,
                    timeframe="1d",
                )
                metrics = {
                    "sharpe_ratio": bt_result.sharpe_ratio,
                    "total_return": bt_result.total_return_percent,
                    "max_drawdown": bt_result.max_drawdown_percent,
                    "win_rate": bt_result.win_rate,
                    "profit_factor": (
                        bt_result.profit_factor
                        if hasattr(bt_result, "profit_factor")
                        else 0.0
                    ),
                    "total_trades": bt_result.total_trades,
                }
            except Exception as bt_err:
                logger.warning("Backtest failed for combo %s: %s", combo, bt_err)
                metrics = {
                    "sharpe_ratio": 0.0,
                    "total_return": 0.0,
                    "max_drawdown": 0.0,
                    "win_rate": 0.0,
                    "profit_factor": 0.0,
                    "total_trades": 0,
                }

            results.append({"parameters": combo, "metrics": metrics})

        # Sort by target metric
        if metric == "max_drawdown":
            results.sort(key=lambda r: r["metrics"].get(metric, 0.0))
        else:
            results.sort(key=lambda r: r["metrics"].get(metric, 0.0), reverse=True)

        best_result = results[0] if results else None

        task_status = {
            "task_id": task_id,
            "status": "completed",
            "progress": 100.0,
            "total_combinations": total,
            "completed_combinations": total,
            "started_at": started_at,
            "completed_at": datetime.now(KST).isoformat(),
            "results": results[:50],
            "best_result": best_result,
        }
        StrategyService._optimization_tasks[task_id] = task_status

        logger.info(
            "Optimization completed",
            strategy_id=strategy_id_str,
            total_combinations=total,
        )

        return {
            "task_id": task_id,
            "status": "completed",
            "total_combinations": total,
            "results": results[:50],
            "best_result": best_result,
            "message": f"최적화 완료. {total}개 조합 평가.",
        }

    def get_optimization_status(self, task_id: str) -> Dict[str, Any]:
        """Poll optimization task status.

        Raises:
            RecordNotFoundError: If the task does not exist.
        """
        task = StrategyService._optimization_tasks.get(task_id)
        if task is None:
            raise RecordNotFoundError("OptimizationTask", task_id)
        return task

    def cancel_optimization(self, task_id: str) -> Dict[str, str]:
        """Cancel an optimization task.

        Raises:
            RecordNotFoundError: If the task does not exist.
        """
        task = StrategyService._optimization_tasks.get(task_id)
        if task is None:
            raise RecordNotFoundError("OptimizationTask", task_id)
        task["status"] = "failed"
        task["error"] = "사용자에 의해 취소됨"
        return {"message": f"최적화 작업 {task_id}이(가) 취소되었습니다"}

    # -- Private helpers ----------------------------------------------------

    @staticmethod
    def _result_to_dict(result: Any, strategy_id: str) -> Dict[str, Any]:
        """Convert a :class:`BacktestResult` to a dict matching frontend BacktestResponse."""
        from datetime import datetime as _dt

        # Match buy/sell trades into pairs for frontend format
        paired_trades: List[Dict[str, Any]] = []
        open_positions: Dict[str, Dict[str, Any]] = {}
        for t in getattr(result, "trades", []):
            ts_str = t.timestamp.isoformat() if hasattr(t.timestamp, "isoformat") else str(t.timestamp)
            if t.side == "BUY":
                open_positions[t.symbol] = {
                    "entry_date": ts_str,
                    "symbol": t.symbol,
                    "side": "LONG",
                    "entry_price": float(t.price),
                    "quantity": t.quantity,
                }
            elif t.side == "SELL" and t.symbol in open_positions:
                entry = open_positions.pop(t.symbol)
                pnl_val = float(t.pnl) if t.pnl else 0.0
                entry_price = entry["entry_price"]
                pnl_pct = (pnl_val / (entry_price * entry["quantity"]) * 100) if entry_price and entry["quantity"] else 0.0
                paired_trades.append({
                    "entry_date": entry["entry_date"],
                    "exit_date": ts_str,
                    "symbol": t.symbol,
                    "side": entry["side"],
                    "entry_price": entry_price,
                    "exit_price": float(t.price),
                    "quantity": entry["quantity"],
                    "pnl": pnl_val,
                    "pnl_pct": round(pnl_pct, 2),
                    "duration_days": 0,
                })

        # Compute additional metrics
        winning_pnls = [t["pnl"] for t in paired_trades if t["pnl"] > 0]
        losing_pnls = [t["pnl"] for t in paired_trades if t["pnl"] < 0]
        avg_win = (sum(winning_pnls) / len(winning_pnls)) if winning_pnls else 0.0
        avg_loss = (sum(losing_pnls) / len(losing_pnls)) if losing_pnls else 0.0
        largest_win = max(winning_pnls) if winning_pnls else 0.0
        largest_loss = min(losing_pnls) if losing_pnls else 0.0
        total_wins = sum(winning_pnls) if winning_pnls else 0.0
        total_losses = abs(sum(losing_pnls)) if losing_pnls else 0.0
        profit_factor = (total_wins / total_losses) if total_losses > 0 else 0.0

        # Format equity curve
        equity_curve = []
        for pt in getattr(result, "equity_curve", []):
            equity_curve.append({
                "date": pt.get("timestamp", ""),
                "equity": pt.get("equity", 0.0),
                "drawdown": pt.get("drawdown", 0.0),
            })

        now_str = _dt.now().isoformat()
        backtest_id = f"{strategy_id}_{int(_dt.now().timestamp())}"

        return {
            "backtest_id": backtest_id,
            "strategy_id": strategy_id,
            "status": "completed",
            "progress": 100,
            "started_at": now_str,
            "completed_at": now_str,
            "result": {
                "initial_capital": float(result.initial_capital),
                "final_capital": float(result.final_capital),
                "start_date": result.start_date.isoformat() if hasattr(result.start_date, "isoformat") else str(result.start_date),
                "end_date": result.end_date.isoformat() if hasattr(result.end_date, "isoformat") else str(result.end_date),
                "total_return": float(result.total_pnl),
                "total_return_pct": result.total_return_percent,
                "sharpe_ratio": result.sharpe_ratio,
                "max_drawdown": float(result.max_drawdown),
                "max_drawdown_pct": result.max_drawdown_percent,
                "win_rate": result.win_rate / 100.0 if result.win_rate > 1 else result.win_rate,
                "profit_factor": round(profit_factor, 2),
                "total_trades": result.total_trades,
                "winning_trades": result.winning_trades,
                "losing_trades": result.losing_trades,
                "avg_win": round(avg_win, 2),
                "avg_loss": round(avg_loss, 2),
                "largest_win": round(largest_win, 2),
                "largest_loss": round(largest_loss, 2),
                "trades": paired_trades,
                "equity_curve": equity_curve,
            },
        }

    async def _cache_backtest_result(
        self, key_suffix: str, data: Dict[str, Any],
    ) -> None:
        """Best-effort cache write for a backtest result + ES indexing."""
        await self._cache_set_safe(
            f"backtest:result:{key_suffix}", data, BACKTEST_CACHE_TTL,
        )
        # Index into Elasticsearch (best-effort)
        await self._index_backtest_to_es(key_suffix, data)

    async def _cache_set_safe(
        self, key: str, value: Any, ttl: int,
    ) -> None:
        """Set a cache value, silently swallowing errors."""
        if self._cache is None:
            return
        try:
            await self._cache.set(key, value, ttl=ttl)
        except Exception as exc:
            logger.warning("Failed to cache %s: %s", key, exc)

    async def _index_backtest_to_es(
        self, backtest_id: str, data: Dict[str, Any],
    ) -> None:
        """Best-effort index backtest result to Elasticsearch."""
        try:
            from app.infrastructure.external.connections import ElasticsearchConnectionManager

            es_manager = ElasticsearchConnectionManager()
            es_client = await es_manager.connect_async()
            if not es_client:
                return

            result = data.get("result") or {}
            doc = {
                "backtest_id": backtest_id,
                "strategy_id": data.get("strategy_id"),
                "strategy_name": data.get("strategy_name", ""),
                "strategy_type": data.get("strategy_type", ""),
                "symbols": data.get("symbols", []),
                "start_date": result.get("start_date"),
                "end_date": result.get("end_date"),
                "completed_at": data.get("completed_at"),
                "initial_capital": result.get("initial_capital", 0),
                "final_capital": result.get("final_capital", 0),
                "total_return_pct": result.get("total_return_pct", 0),
                "sharpe_ratio": result.get("sharpe_ratio", 0),
                "max_drawdown_pct": result.get("max_drawdown_pct", 0),
                "win_rate": result.get("win_rate", 0),
                "total_trades": result.get("total_trades", 0),
                "winning_trades": result.get("winning_trades", 0),
                "losing_trades": result.get("losing_trades", 0),
                "status": data.get("status", "completed"),
            }

            await es_client.index(
                index="backtest_results",
                id=backtest_id,
                body=doc,
            )
            logger.debug("Indexed backtest result %s to ES", backtest_id)
        except Exception as exc:
            logger.debug("ES backtest indexing skipped: %s", exc)
