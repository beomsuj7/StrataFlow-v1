"""
Portfolio Router -- Thin Presentation Controller

모든 비즈니스 로직은 PortfolioService(Application Layer)에 위임한다.

Endpoints:
  GET  /portfolio               -> Portfolio summary with positions
  GET  /portfolio/trades/markers -> Trade markers for chart overlay
  GET  /portfolio/risk           -> Risk metrics (VaR, Sharpe, etc.)
"""
import asyncio
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from app.api.dependencies import get_portfolio_service, get_db_session
from app.application.services.portfolio_service import PortfolioService
from app.infrastructure.security import RequireRead, get_current_user, User

logger = get_logger(__name__)

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


# ============================================================================
# SCHEMAS
# ============================================================================

class PortfolioPosition(BaseModel):
    """Individual position in portfolio."""
    symbol: str
    symbolName: str = ""
    quantity: int = 0
    avgPrice: float = 0.0
    currentPrice: float = 0.0
    profitLoss: float = 0.0
    profitLossPercent: float = 0.0
    unrealizedPL: float = 0.0
    realizedPL: float = 0.0


class PortfolioResponse(BaseModel):
    """Full portfolio summary."""
    totalValue: float = 0.0
    totalCost: float = 0.0
    totalPL: float = 0.0
    totalPLPercent: float = 0.0
    dayPL: float = 0.0
    dayPLPercent: float = 0.0
    positions: List[PortfolioPosition] = []
    timestamp: int = 0


class TradeMarker(BaseModel):
    """Trade marker for chart overlay."""
    time: int
    price: float
    type: str
    size: int
    profit: Optional[float] = None


class PortfolioRiskMetrics(BaseModel):
    """Portfolio risk analysis metrics."""
    var_95: float = Field(0.0, description="Value at Risk (95% confidence, 1-day)")
    var_99: float = Field(0.0, description="Value at Risk (99% confidence, 1-day)")
    beta: float = Field(0.0, description="Portfolio beta vs KOSPI")
    sharpe_ratio: float = Field(0.0, description="Sharpe ratio (annualized)")
    sortino_ratio: float = Field(0.0, description="Sortino ratio (downside risk)")
    max_drawdown: float = Field(0.0, description="Maximum drawdown percentage")
    volatility: float = Field(0.0, description="Annualized volatility (std dev)")
    concentration_risk: float = Field(0.0, description="HHI concentration index (0-1)")
    correlation_avg: float = Field(0.0, description="Average pairwise correlation")
    position_count: int = Field(0, description="Number of open positions")
    total_exposure: float = Field(0.0, description="Total portfolio value")
    largest_position_pct: float = Field(0.0, description="Largest position as % of portfolio")
    timestamp: int = 0


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.get(
    "",
    response_model=PortfolioResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get Portfolio Summary",
)
async def get_portfolio(
    account: Optional[str] = Query(None, description="Account ID filter"),
    service: PortfolioService = Depends(get_portfolio_service),
    current_user: User = Depends(get_current_user),
) -> PortfolioResponse:
    """Retrieve portfolio summary with position details."""
    summary = await service.get_portfolio_summary(current_user.id, account)

    positions = [
        PortfolioPosition(
            symbol=p.symbol,
            symbolName=p.symbol_name,
            quantity=p.quantity,
            avgPrice=p.avg_price,
            currentPrice=p.current_price,
            profitLoss=p.unrealized_pl,
            profitLossPercent=round(p.profit_loss_percent, 2),
            unrealizedPL=p.unrealized_pl,
            realizedPL=p.realized_pl,
        )
        for p in summary.positions
    ]

    return PortfolioResponse(
        totalValue=summary.total_value,
        totalCost=summary.total_cost,
        totalPL=summary.total_pl,
        totalPLPercent=summary.total_pl_percent,
        dayPL=summary.day_pl,
        dayPLPercent=summary.day_pl_percent,
        positions=positions,
        timestamp=summary.timestamp,
    )


@router.get(
    "/trades/markers",
    response_model=List[TradeMarker],
    dependencies=[Depends(RequireRead())],
    summary="Get Trade Markers",
)
async def get_trade_markers(
    symbol: str = Query(..., description="Stock symbol"),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    limit: Optional[int] = Query(100, ge=1, le=1000, description="Maximum markers"),
    service: PortfolioService = Depends(get_portfolio_service),
    current_user: User = Depends(get_current_user),
) -> List[TradeMarker]:
    """Retrieve trade markers for chart visualization."""
    markers = await service.get_trade_markers(
        current_user.id, symbol, start_date, end_date, limit or 100,
    )
    return [
        TradeMarker(
            time=m.timestamp,
            price=m.price,
            type=m.trade_type,
            size=m.size,
            profit=m.profit,
        )
        for m in markers
    ]


@router.get(
    "/risk",
    response_model=PortfolioRiskMetrics,
    dependencies=[Depends(RequireRead())],
    summary="Get Portfolio Risk Metrics",
)
async def get_portfolio_risk(
    account: Optional[str] = Query(None, description="Account ID filter"),
    lookback_days: int = Query(30, ge=7, le=365, description="Lookback period"),
    service: PortfolioService = Depends(get_portfolio_service),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PortfolioRiskMetrics:
    """Calculate risk metrics for the current portfolio.

    로컬 DB에 포지션이 없으면 KIS 잔고 + market_data 종가 기반으로 계산한다.
    """
    risk = await service.get_risk_metrics(
        current_user.id, account, lookback_days,
    )

    # 로컬 DB에 데이터가 있으면 바로 반환
    if risk.position_count > 0:
        return _risk_to_response(risk)

    # ── KIS fallback ──
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka
        from shared.core.config import settings
        from shared.database.models import MarketDataModel
        from app.domain.entities.portfolio import PortfolioRiskCalculator

        env_dv = settings.kis_env_dv or "demo"
        result_bal = await asyncio.wait_for(asyncio.to_thread(
            dsf.inquire_balance,
            env_dv=env_dv,
            cano=settings.kis_cano,
            acnt_prdt_cd=settings.kis_account_product_code,
            afhr_flpr_yn="N",
            inqr_dvsn="02",
            unpr_dvsn="01",
            fund_sttl_icld_yn="N",
            fncg_amt_auto_rdpt_yn="N",
            prcs_dvsn="00",
        ), timeout=5.0)
        ka.smart_sleep()

        positions_df = None
        if isinstance(result_bal, tuple):
            positions_df = result_bal[0] if len(result_bal) > 0 else None
        elif result_bal is not None:
            positions_df = result_bal

        if positions_df is None or positions_df.empty:
            return _risk_to_response(risk)

        # KIS 포지션에서 종목코드, 평가금액 추출
        symbols = []
        position_values = []
        for _, row in positions_df.iterrows():
            qty = int(row.get("hldg_qty", 0) or 0)
            if qty <= 0:
                continue
            sym = str(row.get("pdno", "") or row.get("stck_shrn_iscd", ""))
            evlu_amt = float(row.get("evlu_amt", 0) or 0)
            if sym and evlu_amt > 0:
                symbols.append(sym)
                position_values.append(evlu_amt)

        if not symbols:
            return _risk_to_response(risk)

        total_exposure = sum(position_values)

        # market_data에서 일별 종가로 수익률 계산
        cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
        result = await session.execute(
            select(
                cast(MarketDataModel.timestamp, Date).label("dt"),
                func.avg(MarketDataModel.close).label("avg_close"),
            )
            .where(MarketDataModel.symbol.in_(symbols))
            .where(MarketDataModel.timestamp >= cutoff)
            .group_by("dt")
            .order_by("dt")
        )
        rows = result.fetchall()

        daily_returns: List[float] = []
        prev_close: Optional[float] = None
        for row in rows:
            avg_close = float(row.avg_close or 0)
            if avg_close > 0 and prev_close is not None and prev_close > 0:
                ret = (avg_close - prev_close) / prev_close
                daily_returns.append(ret)
            prev_close = avg_close

        risk_result = PortfolioRiskCalculator.calculate_all(
            position_values=position_values,
            daily_returns=daily_returns,
            position_count=len(symbols),
            total_exposure=total_exposure,
            timestamp=int(time.time()),
        )

        logger.info(
            "Risk metrics from KIS fallback: positions=%d, returns=%d days",
            len(symbols), len(daily_returns),
        )
        return _risk_to_response(risk_result)

    except Exception as exc:
        logger.warning("Risk KIS fallback failed (%s): %s", type(exc).__name__, exc)
        return _risk_to_response(risk)


def _risk_to_response(risk) -> PortfolioRiskMetrics:
    # VaR: 계산기는 KRW 금액을 반환하지만 프론트엔드는 %를 기대함
    total = risk.total_exposure if risk.total_exposure > 0 else 1
    var_95_pct = round((risk.var_95 / total) * 100, 2)
    var_99_pct = round((risk.var_99 / total) * 100, 2)
    return PortfolioRiskMetrics(
        var_95=var_95_pct,
        var_99=var_99_pct,
        beta=risk.beta,
        sharpe_ratio=risk.sharpe_ratio,
        sortino_ratio=risk.sortino_ratio,
        max_drawdown=risk.max_drawdown,
        volatility=risk.volatility,
        concentration_risk=risk.concentration_risk,
        correlation_avg=risk.correlation_avg,
        position_count=risk.position_count,
        total_exposure=risk.total_exposure,
        largest_position_pct=risk.largest_position_pct,
        timestamp=risk.timestamp,
    )
