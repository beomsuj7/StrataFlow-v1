"""Data Export API Router.

Thin presentation layer -- delegates all data retrieval and business
logic to :class:`~app.application.services.export_service.ExportService`,
then converts domain value objects to downloadable file formats
(CSV, Excel, JSON).

Endpoints:
    GET /api/export/orders     -- Export order history
    GET /api/export/trades     -- Export trade (fill) history
    GET /api/export/positions  -- Export current open positions
    GET /api/export/portfolio  -- Export portfolio summary
    GET /api/export/pnl        -- Export P&L report
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_export_service
from app.infrastructure.security import RequireTrade, User, get_current_user
from shared.core.exceptions import ValidationError
from shared.core.logger import get_logger

if TYPE_CHECKING:
    from app.application.services.export_service import ExportService

try:
    import pandas as pd

    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False

try:
    import openpyxl  # noqa: F401

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


logger = get_logger(__name__)

router = APIRouter(
    prefix="/export",
    tags=["export"],
    dependencies=[Depends(RequireTrade())],
)

MAX_COLUMN_WIDTH = 50


# -- Presentation helpers ------------------------------------------------------


def _ensure_pandas() -> None:
    """Raise :class:`ValidationError` if *pandas* is not installed."""
    if not PANDAS_AVAILABLE:
        raise ValidationError(
            "pandas 라이브러리가 설치되어 있지 않습니다. "
            "pip install pandas 로 설치하세요."
        )


def _parse_date(value: Optional[str]) -> Optional[datetime]:
    """Parse an ISO-format date string, returning ``None`` on empty input."""
    return datetime.fromisoformat(value) if value else None


def _order_to_dict(row) -> dict:
    """Convert an :class:`OrderExportRow` to a flat dict."""
    return {
        "order_id": row.order_id,
        "symbol": row.symbol,
        "order_type": row.order_type,
        "side": row.side,
        "quantity": row.quantity,
        "filled_quantity": row.filled_quantity,
        "price": float(row.price) if row.price is not None else None,
        "average_fill_price": (
            float(row.average_fill_price)
            if row.average_fill_price is not None
            else None
        ),
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else "",
        "filled_at": row.filled_at.isoformat() if row.filled_at else "",
    }


def _trade_to_dict(row) -> dict:
    """Convert a :class:`TradeExportRow` to a flat dict."""
    return {
        "trade_id": row.trade_id,
        "order_id": row.order_id,
        "symbol": row.symbol,
        "side": row.side,
        "quantity": row.quantity,
        "price": float(row.price),
        "commission": float(row.commission),
        "executed_at": row.executed_at.isoformat() if row.executed_at else "",
    }


def _position_to_dict(row) -> dict:
    """Convert a :class:`PositionExportRow` to a flat dict."""
    return {
        "symbol": row.symbol,
        "quantity": row.quantity,
        "average_price": float(row.average_price),
        "current_price": float(row.current_price),
        "market_value": float(row.market_value),
        "cost_value": float(row.cost_value),
        "pnl": float(row.pnl),
        "pnl_pct": row.pnl_pct,
        "opened_at": row.opened_at.isoformat() if row.opened_at else "",
        "strategy": row.strategy,
    }


def _portfolio_to_dict(summary) -> dict:
    """Convert a :class:`PortfolioSummary` to a flat dict."""
    return {
        "total_equity": round(float(summary.total_equity), 2),
        "cash": round(float(summary.cash), 2),
        "position_value": round(float(summary.position_value), 2),
        "cost_basis": round(float(summary.cost_basis), 2),
        "pnl": round(float(summary.pnl), 2),
        "pnl_pct": round(summary.pnl_pct, 2),
    }


def _pnl_to_dict(row) -> dict:
    """Convert a :class:`DailyPnlRow` to a flat dict."""
    return {
        "date": row.date,
        "trade_count": row.trade_count,
        "total_trade_value": round(float(row.total_trade_value), 2),
        "total_commission": round(float(row.total_commission), 2),
        "cumulative_value": round(float(row.cumulative_value), 2),
    }


# -- Export format helpers -----------------------------------------------------


def _export_csv(df: "pd.DataFrame", filename: str) -> StreamingResponse:
    """Export *df* as a downloadable CSV file."""
    output = io.StringIO()
    df.to_csv(output, index=False, encoding="utf-8-sig")
    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f"attachment; filename={filename}"
                f"_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            )
        },
    )


def _export_excel(df: "pd.DataFrame", filename: str) -> StreamingResponse:
    """Export *df* as a downloadable Excel file."""
    if not OPENPYXL_AVAILABLE:
        raise ValidationError(
            "openpyxl 라이브러리가 설치되어 있지 않습니다. "
            "pip install openpyxl 로 설치하세요."
        )
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Data", index=False)
        worksheet = writer.sheets["Data"]
        for column in worksheet.columns:
            column_letter = column[0].column_letter
            max_length = 0
            for cell in column:
                try:
                    cell_len = len(str(cell.value))
                    if cell_len > max_length:
                        max_length = cell_len
                except (TypeError, AttributeError):
                    pass
            worksheet.column_dimensions[column_letter].width = min(
                max_length + 2, MAX_COLUMN_WIDTH
            )
    output.seek(0)
    return StreamingResponse(
        output,
        media_type=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": (
                f"attachment; filename={filename}"
                f"_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            )
        },
    )


def _export_json(df: "pd.DataFrame", filename: str) -> StreamingResponse:
    """Export *df* as a downloadable JSON file."""
    output = io.StringIO()
    df.to_json(output, orient="records", date_format="iso")
    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8")),
        media_type="application/json",
        headers={
            "Content-Disposition": (
                f"attachment; filename={filename}"
                f"_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            )
        },
    )


def _export_dataframe(
    df: "pd.DataFrame",
    fmt: str,
    filename: str,
) -> StreamingResponse:
    """Route *df* to the requested export format."""
    if fmt == "excel":
        return _export_excel(df, filename)
    if fmt == "json":
        return _export_json(df, filename)
    return _export_csv(df, filename)


# -- Endpoints -----------------------------------------------------------------


@router.get("/orders")
async def export_orders(
    format: str = Query("csv", pattern="^(csv|excel|json)$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    symbol: Optional[str] = None,
    status: Optional[str] = None,
    service: "ExportService" = Depends(get_export_service),
    current_user: User = Depends(get_current_user),
):
    """Export order history as CSV / Excel / JSON."""
    _ensure_pandas()
    rows = await service.get_order_export_data(
        user_id=current_user.id,
        start_date=_parse_date(start_date),
        end_date=_parse_date(end_date),
        symbol=symbol,
        status=status,
    )
    df = pd.DataFrame([_order_to_dict(r) for r in rows])
    return _export_dataframe(df, format, "orders")


@router.get("/trades")
async def export_trades(
    format: str = Query("csv", pattern="^(csv|excel|json)$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    symbol: Optional[str] = None,
    service: "ExportService" = Depends(get_export_service),
    current_user: User = Depends(get_current_user),
):
    """Export trade (fill) history as CSV / Excel / JSON."""
    _ensure_pandas()
    rows = await service.get_trade_export_data(
        user_id=current_user.id,
        start_date=_parse_date(start_date),
        end_date=_parse_date(end_date),
        symbol=symbol,
    )
    df = pd.DataFrame([_trade_to_dict(r) for r in rows])
    return _export_dataframe(df, format, "trades")


@router.get("/positions")
async def export_positions(
    format: str = Query("csv", pattern="^(csv|excel|json)$"),
    service: "ExportService" = Depends(get_export_service),
    current_user: User = Depends(get_current_user),
):
    """Export current open positions as CSV / Excel / JSON."""
    _ensure_pandas()
    rows = await service.get_position_export_data(user_id=current_user.id)
    df = pd.DataFrame([_position_to_dict(r) for r in rows])
    return _export_dataframe(df, format, "positions")


@router.get("/portfolio")
async def export_portfolio_summary(
    format: str = Query("csv", pattern="^(csv|excel|json)$"),
    service: "ExportService" = Depends(get_export_service),
    current_user: User = Depends(get_current_user),
):
    """Export portfolio summary as CSV / Excel / JSON."""
    _ensure_pandas()
    summary = await service.get_portfolio_summary(user_id=current_user.id)
    df = pd.DataFrame([_portfolio_to_dict(summary)])
    return _export_dataframe(df, format, "portfolio_summary")


@router.get("/pnl")
async def export_pnl_report(
    format: str = Query("csv", pattern="^(csv|excel|json)$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    service: "ExportService" = Depends(get_export_service),
    current_user: User = Depends(get_current_user),
):
    """Export P&L report as CSV / Excel / JSON."""
    _ensure_pandas()
    rows = await service.get_pnl_report_data(
        user_id=current_user.id,
        start_date=_parse_date(start_date),
        end_date=_parse_date(end_date),
    )
    df = pd.DataFrame([_pnl_to_dict(r) for r in rows])
    return _export_dataframe(df, format, "pnl_report")
