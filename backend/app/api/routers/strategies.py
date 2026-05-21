"""
Strategy Management API Router

Thin controller -- delegates all business logic to :class:`StrategyService`.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field

from shared.core.logger import get_logger
from app.api.dependencies import get_strategy_service
from app.api.schemas import (
    StrategyConfigRequest,
    StrategyConfigResponse,
    StrategyPerformanceResponse,
    StrategyUpdateRequest,
    SuccessResponse,
)
from shared.core.timezone import KST
from app.application.services.strategy_service import StrategyService
from app.domain.entities.strategy import Strategy
from app.domain.entities.strategy_computation import ParameterRangeData
from app.api.strategy_schemas import (
    StrategySchemaResponse,
    get_all_schemas,
    get_schema,
)
from app.infrastructure.security import RequireTrade, get_current_user, User

logger = get_logger(__name__)

router = APIRouter(
    prefix="/strategies",
    tags=["Strategies"],
    dependencies=[Depends(RequireTrade())],
)


# -- Backtest Pydantic Schemas --------------------------------------------------


class BacktestRequest(BaseModel):
    """Backtest trigger request (for existing strategy)."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "start_date": "2024-01-01T00:00:00Z",
                "end_date": "2024-12-31T23:59:59Z",
                "initial_capital": 10000000,
                "timeframe": "1d",
            }
        },
    )

    start_date: datetime = Field(..., description="Backtest start date")
    end_date: datetime = Field(..., description="Backtest end date")
    initial_capital: Optional[float] = Field(
        10000000, description="Starting capital (default 10M KRW)"
    )
    timeframe: Optional[str] = Field(
        "1d", description="Data timeframe: 1m, 5m, 15m, 1h, 1d"
    )
    symbols: Optional[List[str]] = Field(
        None, description="Override symbols for backtest (optional)"
    )
    parameters: Optional[Dict[str, Any]] = Field(
        None, description="Override strategy parameters (MA windows, RSI thresholds, risk management, etc.)"
    )


class AdHocBacktestRequest(BaseModel):
    """Ad-hoc backtest request (no pre-existing strategy required)."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "strategy_type": "ma_cross",
                "start_date": "2023-01-01",
                "end_date": "2024-12-31",
                "initial_capital": 10000000,
                "parameters": {
                    "short_ma": 20,
                    "long_ma": 50,
                    "stop_loss_pct": 5,
                    "take_profit_pct": 10,
                    "max_position_pct": 30,
                },
            }
        },
    )

    symbol: str = Field(..., description="Target symbol code (e.g. '005930')")
    strategy_type: str = Field(
        ..., description="Strategy type (e.g. 'ma_cross', 'momentum', 'mean_reversion')"
    )
    start_date: str = Field(..., description="Backtest start date (YYYY-MM-DD)")
    end_date: str = Field(..., description="Backtest end date (YYYY-MM-DD)")
    initial_capital: Optional[float] = Field(
        10000000, description="Starting capital (default 10M KRW)"
    )
    parameters: Optional[Dict[str, Any]] = Field(
        default_factory=dict, description="Strategy-specific parameters"
    )


class BacktestResultData(BaseModel):
    """Nested backtest result metrics + trades."""
    initial_capital: float = 0.0
    final_capital: float = 0.0
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    total_return: float = 0.0
    total_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    trades: List[Dict[str, Any]] = Field(default_factory=list)
    equity_curve: List[Dict[str, Any]] = Field(default_factory=list)


class BacktestResponse(BaseModel):
    """Backtest result wrapper matching frontend expectations."""

    backtest_id: str
    strategy_id: str
    status: str = "completed"
    progress: int = 100
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    result: Optional[BacktestResultData] = None


# -- Optimization Pydantic Schemas ----------------------------------------------


class ParameterRange(BaseModel):
    """Range specification for a single optimization parameter."""

    min: float
    max: float
    step: float


class OptimizeRequest(BaseModel):
    """Strategy parameter optimization request."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "strategy_id": 1,
                "parameters": {
                    "fast_period": {"min": 5, "max": 20, "step": 1},
                    "slow_period": {"min": 20, "max": 60, "step": 5},
                },
                "metric": "sharpe_ratio",
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
                "initial_capital": 10000000,
            }
        },
    )

    strategy_id: int = Field(..., description="Strategy ID to optimize")
    parameters: Dict[str, ParameterRange] = Field(
        ..., description="Parameter ranges to sweep"
    )
    metric: str = Field(
        "sharpe_ratio",
        description="Metric to maximize: sharpe_ratio, total_return, win_rate",
    )
    start_date: Optional[str] = Field(
        None, description="Backtest start date (YYYY-MM-DD)"
    )
    end_date: Optional[str] = Field(
        None, description="Backtest end date (YYYY-MM-DD)"
    )
    initial_capital: Optional[float] = Field(
        10000000, description="Initial capital for backtests"
    )


class OptimizationResultMetrics(BaseModel):
    """Metrics from a single optimization run."""

    sharpe_ratio: float = 0.0
    total_return: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    total_trades: int = 0


class OptimizationResult(BaseModel):
    """Result of one parameter combination."""

    parameters: Dict[str, float] = {}
    metrics: OptimizationResultMetrics = OptimizationResultMetrics()
    equity_curve: Optional[List[Dict[str, Any]]] = None


class OptimizeResponse(BaseModel):
    """Strategy optimization response."""

    task_id: str
    status: str = "completed"
    total_combinations: int = 0
    results: Optional[List[OptimizationResult]] = None
    best_result: Optional[OptimizationResult] = None
    message: Optional[str] = None


class OptimizationTaskStatus(BaseModel):
    """Optimization task polling status."""

    task_id: str
    status: str = "completed"
    progress: float = 100.0
    total_combinations: int = 0
    completed_combinations: int = 0
    started_at: str = ""
    completed_at: Optional[str] = None
    results: Optional[List[OptimizationResult]] = None
    best_result: Optional[OptimizationResult] = None
    error: Optional[str] = None


# -- Presentation helpers -------------------------------------------------------


def _entity_to_response(entity: Strategy) -> StrategyConfigResponse:
    """Convert a domain Strategy to an API response schema."""
    return StrategyConfigResponse(
        id=str(entity.id),
        name=entity.name,
        type=entity.strategy_type.value.lower(),
        description=entity.description,
        status=entity.status.value.lower(),
        symbols=entity.target_symbols,
        parameters={p.name: p.value for p in entity.parameters},
        riskLimits={
            "maxPositionSize": float(entity.max_position_size) if entity.max_position_size else None,
            "maxDailyLoss": float(entity.max_daily_loss) if entity.max_daily_loss else None,
        },
        createdAt=entity.created_at.isoformat(),
        updatedAt=entity.updated_at.isoformat(),
    )


# -- Strategy Schema Endpoints ---------------------------------------------------


@router.get(
    "/schemas",
    response_model=List[StrategySchemaResponse],
    summary="Get all strategy parameter schemas",
    description="Return configurable parameter definitions for all strategy types",
)
async def list_strategy_schemas():
    """List parameter schemas for all registered strategy types."""
    return get_all_schemas()


@router.get(
    "/schemas/{strategy_type}",
    response_model=StrategySchemaResponse,
    summary="Get strategy parameter schema",
    description="Return configurable parameter definitions for a specific strategy type",
)
async def get_strategy_schema(strategy_type: str):
    """Get parameter schema for a specific strategy type."""
    schema = get_schema(strategy_type)
    if schema is None:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=404,
            detail=f"Unknown strategy type: {strategy_type}",
        )
    return schema


# -- Strategy CRUD Endpoints ----------------------------------------------------


@router.post(
    "",
    response_model=StrategyConfigResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create strategy",
    description="Create a new trading strategy configuration",
)
async def create_strategy(
    request: StrategyConfigRequest,
    service: StrategyService = Depends(get_strategy_service),
    current_user: User = Depends(get_current_user),
):
    """Create a new trading strategy."""
    created = await service.create_strategy(
        name=request.name,
        strategy_type_str=request.type,
        description=request.description,
        symbols=request.symbols,
        parameters=request.parameters,
        risk_limits=request.riskLimits,
        user_id=current_user.id,
    )
    return _entity_to_response(created)


@router.get(
    "",
    response_model=List[StrategyConfigResponse],
    summary="List strategies",
    description="Get list of all trading strategies",
)
async def list_strategies(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    service: StrategyService = Depends(get_strategy_service),
    current_user: User = Depends(get_current_user),
):
    """List strategies owned by the current user."""
    entities = await service.list_strategies(current_user.id, status_filter)
    return [_entity_to_response(s) for s in entities]


@router.get(
    "/{strategy_id}",
    response_model=StrategyConfigResponse,
    summary="Get strategy",
    description="Get a specific strategy by ID",
)
async def get_strategy(
    strategy_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Get strategy by ID."""
    entity = await service.get_strategy(strategy_id)
    return _entity_to_response(entity)


@router.put(
    "/{strategy_id}",
    response_model=StrategyConfigResponse,
    summary="Update strategy",
    description="Update an existing strategy configuration (partial updates supported)",
)
async def update_strategy(
    strategy_id: str,
    request: StrategyUpdateRequest,
    service: StrategyService = Depends(get_strategy_service),
):
    """Partial-update a strategy."""
    updated = await service.update_strategy(
        strategy_id,
        name=request.name,
        description=request.description,
        symbols=request.symbols,
        parameters=request.parameters,
        risk_limits=request.riskLimits,
    )
    return _entity_to_response(updated)


@router.delete(
    "/{strategy_id}",
    response_model=SuccessResponse,
    summary="Delete strategy",
    description="Delete a trading strategy",
)
async def delete_strategy(
    strategy_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Delete a strategy."""
    await service.delete_strategy(strategy_id)
    return SuccessResponse(
        success=True,
        message=f"전략 {strategy_id}이(가) 삭제되었습니다",
    )


# -- Strategy Control Endpoints -------------------------------------------------


@router.post(
    "/{strategy_id}/start",
    response_model=SuccessResponse,
    summary="Start strategy",
    description="Start a trading strategy",
)
async def start_strategy(
    strategy_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Start a strategy."""
    await service.start_strategy(strategy_id)
    return SuccessResponse(
        success=True,
        message=f"전략 {strategy_id}이(가) 시작되었습니다",
    )


@router.post(
    "/{strategy_id}/stop",
    response_model=SuccessResponse,
    summary="Stop strategy",
    description="Stop a running strategy",
)
async def stop_strategy(
    strategy_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Stop a strategy."""
    await service.stop_strategy(strategy_id)
    return SuccessResponse(
        success=True,
        message=f"전략 {strategy_id}이(가) 중지되었습니다",
    )


@router.post(
    "/{strategy_id}/pause",
    response_model=SuccessResponse,
    summary="Pause strategy",
    description="Pause a running strategy",
)
async def pause_strategy(
    strategy_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Pause a strategy."""
    await service.pause_strategy(strategy_id)
    return SuccessResponse(
        success=True,
        message=f"전략 {strategy_id}이(가) 일시정지되었습니다",
    )


# -- Strategy Performance Endpoint ----------------------------------------------


@router.get(
    "/{strategy_id}/performance",
    response_model=StrategyPerformanceResponse,
    summary="Get strategy performance",
    description="Get performance metrics for a strategy",
)
async def get_strategy_performance(
    strategy_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Get strategy performance."""
    from datetime import timezone

    metrics = await service.get_performance(strategy_id)
    return StrategyPerformanceResponse(
        strategyId=strategy_id,
        totalTrades=metrics.total_trades,
        winRate=round(metrics.win_rate, 2),
        profitLoss=round(float(metrics.total_pnl), 2),
        profitLossPercent=round(metrics.pnl_percent, 2),
        sharpeRatio=round(metrics.sharpe_ratio, 2),
        maxDrawdown=round(float(metrics.max_drawdown), 2),
        avgWin=round(float(metrics.average_win), 2),
        avgLoss=round(float(metrics.average_loss), 2),
        updatedAt=datetime.now(KST).isoformat(),
    )


# -- Backtest Endpoints ---------------------------------------------------------


@router.post(
    "/backtest",
    response_model=BacktestResponse,
    status_code=status.HTTP_200_OK,
    summary="Run ad-hoc backtest",
    description="Run a backtest with inline strategy configuration "
    "(no pre-existing strategy required)",
)
async def run_adhoc_backtest(
    request: AdHocBacktestRequest = Body(...),
    service: StrategyService = Depends(get_strategy_service),
):
    """Run ad-hoc backtest without a saved strategy."""
    data = await service.run_adhoc_backtest(
        symbol=request.symbol,
        strategy_type=request.strategy_type,
        start_date_str=request.start_date,
        end_date_str=request.end_date,
        initial_capital=request.initial_capital or 10_000_000,
        parameters=request.parameters or {},
    )
    return BacktestResponse(**data)


@router.post(
    "/{strategy_id}/backtest",
    response_model=BacktestResponse,
    status_code=status.HTTP_200_OK,
    summary="Run strategy backtest",
    description="Trigger backtest simulation for a strategy against historical market data",
)
async def run_strategy_backtest(
    strategy_id: str,
    request: BacktestRequest = Body(...),
    service: StrategyService = Depends(get_strategy_service),
):
    """Run backtest for a saved strategy."""
    data = await service.run_strategy_backtest(
        strategy_id,
        start_date=request.start_date,
        end_date=request.end_date,
        initial_capital=request.initial_capital or 10_000_000,
        timeframe=request.timeframe or "1d",
        symbols_override=request.symbols,
        parameters_override=request.parameters,
    )
    return BacktestResponse(**data)


@router.get(
    "/backtest/results",
    response_model=List[BacktestResponse],
    status_code=status.HTTP_200_OK,
    summary="List recent backtest results",
    description="Retrieve recent cached backtest results with optional filtering",
)
async def list_backtest_results(
    limit: int = Query(10, ge=1, le=100, description="Max results to return"),
    strategy: Optional[str] = Query(None, description="Filter by strategy name"),
    service: StrategyService = Depends(get_strategy_service),
):
    """List cached backtest results from Redis."""
    items = await service.list_backtest_results(limit=limit, strategy_filter=strategy)
    return [BacktestResponse(**item) for item in items]


@router.get(
    "/backtest/{backtest_id}",
    response_model=BacktestResponse,
    status_code=status.HTTP_200_OK,
    summary="Get backtest results",
    description="Retrieve cached backtest results by ID",
)
async def get_backtest_results(
    backtest_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Retrieve cached backtest result by ID."""
    data = await service.get_backtest_result(backtest_id)
    return BacktestResponse(**data)


# -- Optimization Endpoints -----------------------------------------------------


@router.post(
    "/optimize",
    response_model=OptimizeResponse,
    status_code=status.HTTP_200_OK,
    summary="Optimize strategy parameters",
    description="Run grid search optimization over parameter ranges using backtest simulation",
)
async def optimize_strategy(
    request: OptimizeRequest,
    service: StrategyService = Depends(get_strategy_service),
):
    """Optimize strategy parameters via grid search."""
    # Convert Pydantic ParameterRange -> domain ParameterRangeData
    param_ranges: Dict[str, ParameterRangeData] = {
        name: ParameterRangeData(
            min_value=pr.min, max_value=pr.max, step=pr.step,
        )
        for name, pr in request.parameters.items()
    }

    result = await service.run_optimization(
        strategy_id_int=request.strategy_id,
        parameter_ranges=param_ranges,
        metric=request.metric,
        start_date=request.start_date,
        end_date=request.end_date,
        initial_capital=request.initial_capital or 10_000_000,
    )

    # Convert dicts -> Pydantic schemas
    pydantic_results = None
    if result.get("results"):
        pydantic_results = [
            OptimizationResult(
                parameters=r["parameters"],
                metrics=OptimizationResultMetrics(**r["metrics"]),
            )
            for r in result["results"]
        ]

    pydantic_best = None
    if result.get("best_result"):
        br = result["best_result"]
        pydantic_best = OptimizationResult(
            parameters=br["parameters"],
            metrics=OptimizationResultMetrics(**br["metrics"]),
        )

    return OptimizeResponse(
        task_id=result["task_id"],
        status=result["status"],
        total_combinations=result["total_combinations"],
        results=pydantic_results,
        best_result=pydantic_best,
        message=result.get("message"),
    )


@router.get(
    "/optimize/{task_id}/status",
    response_model=OptimizationTaskStatus,
    summary="Get optimization task status",
    description="Poll the status and results of an optimization task",
)
async def get_optimization_status(
    task_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Get the status of an optimization task."""
    task = service.get_optimization_status(task_id)

    pydantic_results = None
    if task.get("results"):
        pydantic_results = [
            OptimizationResult(
                parameters=r["parameters"],
                metrics=OptimizationResultMetrics(**r["metrics"]),
            )
            for r in task["results"]
        ]

    pydantic_best = None
    if task.get("best_result"):
        br = task["best_result"]
        pydantic_best = OptimizationResult(
            parameters=br["parameters"],
            metrics=OptimizationResultMetrics(**br["metrics"]),
        )

    return OptimizationTaskStatus(
        task_id=task["task_id"],
        status=task["status"],
        progress=task.get("progress", 100.0),
        total_combinations=task.get("total_combinations", 0),
        completed_combinations=task.get("completed_combinations", 0),
        started_at=task.get("started_at", ""),
        completed_at=task.get("completed_at"),
        results=pydantic_results,
        best_result=pydantic_best,
        error=task.get("error"),
    )


@router.delete(
    "/optimize/{task_id}",
    status_code=status.HTTP_200_OK,
    summary="Cancel optimization task",
    description="Cancel a running optimization task",
)
async def cancel_optimization(
    task_id: str,
    service: StrategyService = Depends(get_strategy_service),
):
    """Cancel an optimization task."""
    return service.cancel_optimization(task_id)
