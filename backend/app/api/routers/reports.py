"""
Reports Router
Endpoints for P&L reports, fee reports, balance history, and investment P&L calendar.
Export functionality moved to export.py router.

Thin controller -- 비즈니스 로직은 ReportService/BalanceHistoryRepository로 위임한다.
"""
import asyncio
from collections import defaultdict
from datetime import datetime, timedelta, date as date_type
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from app.api.dependencies import get_report_service, get_db_session
from app.infrastructure.security import RequireRead, get_current_user, User
from app.api.dependencies import get_report_service, get_redis_cache
from app.infrastructure.cache.cache import RedisCache

logger = get_logger(__name__)

router = APIRouter(prefix="/reports", tags=["Reports"])


# ============================================================================
# SCHEMAS
# ============================================================================


class PnLDataItem(BaseModel):
    """Daily P&L data point"""
    date: str
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    total_pnl: float = 0.0
    trade_count: int = 0


class FeeDataItem(BaseModel):
    """Monthly fee/commission data"""
    month: str
    commission: float = 0.0
    tax: float = 0.0


class BalanceHistoryPoint(BaseModel):
    """Individual balance history record"""
    id: int
    account_id: int
    timestamp: str
    cash_balance: float = 0.0
    available_cash: float = 0.0
    equity: Optional[float] = None
    old_balance: float = 0.0
    new_balance: float = 0.0
    delta: float = 0.0
    reason: str = ""


class EquityCurvePoint(BaseModel):
    """Daily equity curve data point (last snapshot per day)"""
    date: str
    cash_balance: float = 0.0
    equity: float = 0.0
    new_balance: float = 0.0


# ── Investment PnL Calendar Schemas ──────────────────────────────────


class TradeDetailItem(BaseModel):
    """개별 거래 상세 손익 항목 (FIFO 매칭 기준)"""
    symbol: str
    symbol_name: str = ""
    buy_date: str
    sell_date: Optional[str] = None
    avg_buy_price: float = 0.0
    sell_price: Optional[float] = None
    current_price: float = 0.0
    quantity: int = 0
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    commission: float = 0.0
    tax: float = 0.0
    return_pct: float = 0.0
    currency: str = "KRW"
    exchange_rate: float = 1.0
    is_closed: bool = False


class DailyPnLCalendarItem(BaseModel):
    """일자별 손익 캘린더 항목"""
    date: str
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    net_pnl: float = 0.0
    cumulative_pnl: float = 0.0
    cumulative_return_pct: float = 0.0
    trade_count: int = 0
    win_trades: int = 0
    loss_trades: int = 0


class MonthlySummaryItem(BaseModel):
    """월별 손익 요약 항목"""
    month: str
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    total_pnl: float = 0.0
    return_pct: float = 0.0
    trade_count: int = 0
    win_trades: int = 0
    loss_trades: int = 0
    best_stock: str = ""
    best_stock_name: str = ""
    best_stock_pnl: float = 0.0
    worst_stock: str = ""
    worst_stock_name: str = ""
    worst_stock_pnl: float = 0.0


class PortfolioPnLSummary(BaseModel):
    """포트폴리오 전체 손익 요약"""
    total_investment: float = 0.0
    total_evaluation: float = 0.0
    total_realized_pnl: float = 0.0
    total_unrealized_pnl: float = 0.0
    total_pnl: float = 0.0
    total_return_pct: float = 0.0
    total_commission: float = 0.0
    total_tax: float = 0.0
    position_count: int = 0
    holdings: List[TradeDetailItem] = []


class InvestmentPnLCalendar(BaseModel):
    """투자 손익 캘린더 전체 응답"""
    trade_details: List[TradeDetailItem] = []
    daily_calendar: List[DailyPnLCalendarItem] = []
    monthly_summary: List[MonthlySummaryItem] = []
    portfolio_summary: PortfolioPnLSummary = PortfolioPnLSummary()


# NOTE: ExportRequest and POST /export endpoint removed.
# Use export.py router (GET /api/v1/export/*) for all data export.


# ============================================================================
# ENDPOINTS
# ============================================================================


@router.get(
    "/pnl",
    response_model=List[PnLDataItem],
    dependencies=[Depends(RequireRead())],
    summary="Get P&L Report Data",
    description="""
    Get daily profit/loss data for the specified period.
    
    Returns realized and unrealized P&L aggregated by date.
    Used by the frontend Reports page for P&L chart visualization.
    """,
)
async def get_pnl_data(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    account: Optional[str] = Query(None, description="Account ID filter"),
    current_user: User = Depends(get_current_user),
    service=Depends(get_report_service),
    session: AsyncSession = Depends(get_db_session),
    cache: RedisCache = Depends(get_redis_cache),
) -> List[PnLDataItem]:
    """일별 손익 보고서를 조회한다. 로컬 DB → KIS 체결내역 순으로 시도."""
    account_id = int(account) if account else None

    # account 미지정 시 활성 KIS 연동 계좌 자동 선택
    if account_id is None:
        account_id = await _resolve_active_account_id(session, current_user.id)

    # Check Redis cache first (KIS fallback is slow)
    cache_key = f"pnl:{current_user.id}:{start_date}:{end_date}:{account_id}"
    try:
        cached = await cache.get(cache_key)
        if cached:
            return [PnLDataItem(**item) for item in cached]
    except Exception as exc:
        logger.debug("PnL 캐시 조회 실패: %s", exc)

    # 1차: 로컬 DB order_fills 에서 WAC 기반 실현손익 계산
    local_wac_items = await _compute_local_wac_pnl(
        session, current_user.id, account_id, start_date, end_date,
    )
    if local_wac_items:
        try:
            await cache.set(cache_key, [item.model_dump() for item in local_wac_items], ttl=3600)
        except Exception:
            pass
        return local_wac_items

    # 2차: KIS API fallback
    kis_items = await _fetch_kis_pnl(start_date, end_date)
    if kis_items:
        try:
            await cache.set(cache_key, [item.model_dump() for item in kis_items], ttl=3600)
        except Exception:
            pass
        return kis_items

    return []


async def _compute_local_wac_pnl(
    session: AsyncSession,
    user_id: int,
    account_id: Optional[int],
    start_date: Optional[str],
    end_date: Optional[str],
) -> List[PnLDataItem]:
    """로컬 DB의 order_fills 에서 WAC(가중평균단가) 기반 실현손익을 계산한다."""
    from sqlalchemy import text as sa_text, select, and_, cast, Date
    from shared.database.models.trading import OrderModel, OrderFillModel, AccountModel

    try:
        # 사용자 소유 계정의 모든 체결 데이터 조회 (시간순)
        conditions = [AccountModel.user_id == user_id]
        if account_id is not None:
            conditions.append(AccountModel.id == account_id)

        stmt = (
            select(
                OrderFillModel.filled_at,
                OrderFillModel.fill_price,
                OrderFillModel.fill_quantity,
                OrderModel.symbol,
                OrderModel.order_side,
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(and_(*conditions))
            .order_by(OrderFillModel.filled_at.asc())
        )

        result = await session.execute(stmt)
        rows = result.all()

        if not rows:
            return []

        # WAC 기반 실현손익 계산
        all_trades = []
        for row in rows:
            filled_at = row.filled_at
            if filled_at is None:
                continue
            trade_date = filled_at.strftime("%Y-%m-%d")
            side_raw = str(row.order_side or "")
            # Normalize side: BUY → 02/매수, SELL → 01/매도
            if side_raw.upper() in ("SELL", "01", "매도"):
                side = "01"
            else:
                side = "02"

            qty = int(row.fill_quantity or 0)
            price = Decimal(str(row.fill_price or 0))

            if qty > 0 and price > 0:
                all_trades.append({
                    "date": trade_date,
                    "side": side,
                    "stock": str(row.symbol or ""),
                    "qty": qty,
                    "price": price,
                })

        if not all_trades:
            return []

        daily_pnl = _compute_realized_pnl_from_trades(all_trades)

        # 날짜 범위 필터
        sd_str = start_date or "1900-01-01"
        ed_str = end_date or "9999-12-31"

        items = [
            PnLDataItem(
                date=dt,
                realized_pnl=float(d["pnl"]),
                unrealized_pnl=0.0,
                total_pnl=float(d["pnl"]),
                trade_count=d["count"],
            )
            for dt, d in sorted(daily_pnl.items())
            if sd_str <= dt <= ed_str
        ]

        if items:
            logger.info("Local WAC PnL: %d days, total_pnl=%.0f", len(items), sum(i.total_pnl for i in items))
        return items

    except Exception as exc:
        logger.warning("Local WAC PnL computation failed: %s", exc)
        return []


async def _fetch_kis_pnl(
    start_date: Optional[str],
    end_date: Optional[str],
) -> List[PnLDataItem]:
    """KIS API에서 PnL 데이터를 가져온다 (로컬 DB 폴백).

    실전: inquire_period_trade_profit → rlzt_pfls(실현손익) 직접 사용
    모의: inquire_daily_ccld → WAC(가중평균단가) 기반 실현손익 계산
    """
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings
    from shared.core.timezone import KST

    env_dv = settings.kis_env_dv or "demo"
    now = datetime.now(KST)
    sd_str = start_date or (now - timedelta(days=30)).strftime("%Y-%m-%d")
    ed_str = end_date or now.strftime("%Y-%m-%d")

    # Parse date range
    sd_date = datetime.strptime(sd_str, "%Y-%m-%d").date() if "-" in sd_str else datetime.strptime(sd_str, "%Y%m%d").date()
    ed_date = datetime.strptime(ed_str, "%Y-%m-%d").date() if "-" in ed_str else datetime.strptime(ed_str, "%Y%m%d").date()
    today = now.date()
    if ed_date > today:
        ed_date = today

    # ── 1차: 실전 모드 — inquire_period_trade_profit (rlzt_pfls 직접 제공) ──
    if env_dv == "real":
        try:
            items = await _fetch_pnl_via_period_profit(dsf, ka, settings, sd_date, ed_date, now)
            if items:
                return items
        except Exception as exc:
            logger.warning("inquire_period_trade_profit failed, falling back: %s", exc)

    # ── 2차: 체결내역 기반 실현손익 계산 (WAC 방식) ──
    #   모의투자는 inquire_period_trade_profit 미지원이므로, 체결내역에서
    #   가중평균단가를 추적하여 매도 시 실현손익을 직접 계산한다.
    all_trades: list = []
    try:
        # 비용기준(WAC) 추적을 위해 가능한 한 과거부터 체결내역 조회
        # 모의투자는 3개월 이내만 지원 (pd_dv=inner만 사용)
        max_lookback = 85  # 89일 한도에 여유 4일
        fetch_start = max(sd_date - timedelta(days=max_lookback), today - timedelta(days=max_lookback))
        if fetch_start > sd_date:
            fetch_start = sd_date
        # 모의투자 3개월 이내 제한
        earliest_allowed = today - timedelta(days=max_lookback)
        if env_dv == "demo" and fetch_start < earliest_allowed:
            fetch_start = earliest_allowed
        chunks = _make_quarterly_chunks(fetch_start, ed_date)

        for i, (chunk_sd, chunk_ed) in enumerate(chunks):
            if i > 0:
                await asyncio.sleep(3.0)

            # 모의투자는 항상 inner, 실전은 날짜 기반 판단
            three_months_ago = today - timedelta(days=max_lookback)
            if env_dv == "demo":
                chunk_pd_dv = "inner"
            else:
                chunk_pd_dv = "before" if chunk_sd < three_months_ago else "inner"

            for attempt in range(3):
                if attempt > 0:
                    backoff = 3.0 * (2 ** attempt)
                    logger.info("KIS chunk %s~%s retry %d, backoff %.0fs", chunk_sd, chunk_ed, attempt, backoff)
                    await asyncio.sleep(backoff)
                try:
                    logger.info("KIS chunk %s~%s pd_dv=%s attempt=%d", chunk_sd, chunk_ed, chunk_pd_dv, attempt + 1)
                    df1, df2 = await asyncio.wait_for(asyncio.to_thread(
                        dsf.inquire_daily_ccld,
                        env_dv=env_dv,
                        pd_dv=chunk_pd_dv,
                        cano=settings.kis_cano,
                        acnt_prdt_cd=settings.kis_account_product_code,
                        inqr_strt_dt=chunk_sd.strftime("%Y%m%d"),
                        inqr_end_dt=chunk_ed.strftime("%Y%m%d"),
                        sll_buy_dvsn_cd="00",
                        ccld_dvsn="01",
                        inqr_dvsn="01",  # 정순(oldest first) — WAC 추적에 필요
                        inqr_dvsn_3="00",
                    ), timeout=120.0)
                    ka.smart_sleep()

                    if df1 is not None and not df1.empty:
                        for _, row in df1.iterrows():
                            trade_date = str(row.get("ord_dt", "") or row.get("ordy_date", ""))
                            if len(trade_date) == 8:
                                trade_date = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:8]}"

                            side_code = str(row.get("sll_buy_dvsn_cd", "") or row.get("sll_buy_dvsn_nm", ""))
                            qty = int(row.get("tot_ccld_qty", 0) or row.get("ccld_qty", 0) or 0)
                            price = Decimal(str(row.get("avg_prvs", 0) or row.get("ccld_prvs", 0) or 0))
                            stock_code = str(row.get("pdno", "") or "")

                            if trade_date and qty > 0 and price > 0:
                                all_trades.append({
                                    "date": trade_date,
                                    "side": side_code,
                                    "stock": stock_code,
                                    "qty": qty,
                                    "price": price,
                                })
                    break  # success — exit retry loop
                except asyncio.TimeoutError:
                    logger.warning("KIS chunk %s~%s timed out (attempt %d)", chunk_sd, chunk_ed, attempt + 1)
                    if attempt == 2:
                        break
                except Exception as exc:
                    exc_msg = str(exc)
                    is_rate_limit = "초당" in exc_msg or "거래건수" in exc_msg or "500" in exc_msg
                    if is_rate_limit and attempt < 2:
                        logger.warning("KIS rate limit on chunk %s~%s, will retry", chunk_sd, chunk_ed)
                        continue
                    logger.warning("KIS chunk %s~%s failed: %s", chunk_sd, chunk_ed, exc)
                    break
    except Exception as exc:
        logger.warning("KIS trade fetch failed (%s): %s", type(exc).__name__, exc)

    logger.info("KIS PnL: collected %d trades total", len(all_trades))
    if all_trades:
        sells = [t for t in all_trades if t["side"] in ("01", "매도")]
        buys = [t for t in all_trades if t["side"] in ("02", "매수")]
        logger.info("KIS PnL: %d buys, %d sells", len(buys), len(sells))
        # Sort chronologically for proper WAC calculation
        all_trades.sort(key=lambda t: t["date"])

        # 가중평균단가(WAC) 기반 실현손익 계산
        daily_pnl = _compute_realized_pnl_from_trades(all_trades)

        # Filter to requested date range
        sd_str_fmt = sd_date.strftime("%Y-%m-%d")
        ed_str_fmt = ed_date.strftime("%Y-%m-%d")
        all_results = [
            PnLDataItem(
                date=dt,
                realized_pnl=float(d["pnl"]),
                unrealized_pnl=0.0,
                total_pnl=float(d["pnl"]),
                trade_count=d["count"],
            )
            for dt, d in sorted(daily_pnl.items())
            if sd_str_fmt <= dt <= ed_str_fmt
        ]

        # Also append today's unrealized PnL from balance
        all_results = await _merge_unrealized_pnl(all_results, dsf, ka, settings, env_dv, now)
        if all_results:
            return sorted(all_results, key=lambda x: x.date)

    # ── Fallback: 보유종목 미실현손익으로 오늘 PnL 생성 ──
    try:
        await asyncio.sleep(2.0)  # KIS rate limit 대기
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
        ), timeout=30.0)
        ka.smart_sleep()

        positions_df = None
        if isinstance(result_bal, tuple):
            positions_df = result_bal[0] if len(result_bal) > 0 else None
        elif result_bal is not None:
            positions_df = result_bal

        total_unrealized = 0.0
        position_count = 0

        if positions_df is not None and not positions_df.empty:
            for _, row in positions_df.iterrows():
                evlu_pfls = float(row.get("evlu_pfls_amt", 0) or 0)
                total_unrealized += evlu_pfls
                if int(row.get("hldg_qty", 0) or 0) > 0:
                    position_count += 1

        if total_unrealized != 0.0 or position_count > 0:
            today_str = now.strftime("%Y-%m-%d")
            logger.info(
                "KIS balance fallback: unrealized_pnl=%.0f, positions=%d",
                total_unrealized, position_count,
            )
            return [PnLDataItem(
                date=today_str,
                realized_pnl=0.0,
                unrealized_pnl=total_unrealized,
                total_pnl=total_unrealized,
                trade_count=0,
            )]

    except Exception as exc:
        logger.warning("KIS balance fallback failed (%s): %s", type(exc).__name__, exc)

    return []


def _compute_realized_pnl_from_trades(
    trades: List[dict],
) -> Dict[str, dict]:
    """체결내역에서 가중평균단가(WAC) 기반 실현손익을 계산한다.

    매수 시: WAC = (기존보유수량×기존WAC + 매수수량×매수단가) / 총보유수량
    매도 시: 실현손익 = (매도단가 - WAC) × 매도수량

    Args:
        trades: 시간순 정렬된 거래 목록 (date, side, stock, qty, price)
    Returns:
        { "2026-04-15": {"pnl": Decimal, "count": int}, ... }
    """
    positions: Dict[str, dict] = defaultdict(lambda: {"qty": 0, "avg_cost": Decimal("0")})
    daily: Dict[str, dict] = defaultdict(lambda: {"pnl": Decimal("0"), "count": 0})

    for trade in trades:
        stock = trade["stock"]
        qty = trade["qty"]
        price = trade["price"]
        dt = trade["date"]
        side = trade["side"]
        pos = positions[stock]

        if side in ("02", "매수"):  # Buy
            total_cost = pos["avg_cost"] * pos["qty"] + price * qty
            pos["qty"] += qty
            if pos["qty"] > 0:
                pos["avg_cost"] = total_cost / pos["qty"]
        elif side in ("01", "매도"):  # Sell
            if pos["qty"] > 0 and pos["avg_cost"] > 0:
                realized = (price - pos["avg_cost"]) * qty
                daily[dt]["pnl"] += realized
            pos["qty"] = max(0, pos["qty"] - qty)

        daily[dt]["count"] += 1

    return dict(daily)


async def _fetch_pnl_via_period_profit(dsf, ka, settings, sd_date, ed_date, now) -> List[PnLDataItem]:
    """실전 전용: inquire_period_trade_profit에서 rlzt_pfls(실현손익)를 가져온다."""
    chunks = _make_quarterly_chunks(sd_date, ed_date)
    daily: Dict[str, dict] = defaultdict(lambda: {"pnl": Decimal("0"), "count": 0})

    for i, (chunk_sd, chunk_ed) in enumerate(chunks):
        if i > 0:
            await asyncio.sleep(2.0)

        df1, _df2 = await asyncio.wait_for(asyncio.to_thread(
            dsf.inquire_period_trade_profit,
            cano=settings.kis_cano,
            acnt_prdt_cd=settings.kis_account_product_code,
            sort_dvsn="02",
            inqr_strt_dt=chunk_sd.strftime("%Y%m%d"),
            inqr_end_dt=chunk_ed.strftime("%Y%m%d"),
            cblc_dvsn="00",
        ), timeout=60.0)
        ka.smart_sleep()

        if df1 is not None and not df1.empty:
            for _, row in df1.iterrows():
                trad_dt = str(row.get("trad_dt", ""))
                if len(trad_dt) == 8:
                    trad_dt = f"{trad_dt[:4]}-{trad_dt[4:6]}-{trad_dt[6:8]}"
                rlzt_pfls = Decimal(str(row.get("rlzt_pfls", 0) or 0))
                daily[trad_dt]["pnl"] += rlzt_pfls
                daily[trad_dt]["count"] += 1

    if not daily:
        return []

    return [
        PnLDataItem(
            date=dt,
            realized_pnl=float(d["pnl"]),
            unrealized_pnl=0.0,
            total_pnl=float(d["pnl"]),
            trade_count=d["count"],
        )
        for dt, d in sorted(daily.items())
        if dt and len(dt) >= 8
    ]


async def _merge_unrealized_pnl(
    results: List[PnLDataItem], dsf, ka, settings, env_dv: str, now,
) -> List[PnLDataItem]:
    """오늘의 미실현손익을 inquire_balance에서 가져와 결과에 병합한다."""
    try:
        await asyncio.sleep(2.0)  # KIS rate limit 대기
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
        ), timeout=30.0)
        ka.smart_sleep()
        positions_df = result_bal[0] if isinstance(result_bal, tuple) and len(result_bal) > 0 else result_bal
        total_unrealized = 0.0
        if positions_df is not None and not positions_df.empty:
            for _, row in positions_df.iterrows():
                total_unrealized += float(row.get("evlu_pfls_amt", 0) or 0)
        if total_unrealized != 0.0:
            today_str = now.strftime("%Y-%m-%d")
            existing_today = next((r for r in results if r.date == today_str), None)
            if existing_today:
                existing_today.unrealized_pnl = total_unrealized
                existing_today.total_pnl = existing_today.realized_pnl + total_unrealized
            else:
                results.append(PnLDataItem(
                    date=today_str,
                    realized_pnl=0.0,
                    unrealized_pnl=total_unrealized,
                    total_pnl=total_unrealized,
                    trade_count=0,
                ))
    except Exception:
        pass  # KIS unrealized P&L lookup is best-effort -- return what we have
    return results


def _make_quarterly_chunks(
    start: date_type,
    end: date_type,
) -> list[tuple[date_type, date_type]]:
    """날짜 범위를 3개월(분기) 단위 청크로 분할한다."""
    chunks = []
    current = start
    while current <= end:
        # Jump ~3 months forward
        m = current.month + 2  # +2 because we include current month
        y = current.year
        if m > 12:
            m -= 12
            y += 1
        # Last day of the 3rd month
        if m == 12:
            quarter_end = date_type(y, 12, 31)
        else:
            quarter_end = date_type(y, m + 1, 1) - timedelta(days=1)
        chunk_end = min(quarter_end, end)
        chunks.append((current, chunk_end))
        current = chunk_end + timedelta(days=1)
    return chunks


async def _fetch_kis_fees(
    start_date: Optional[str],
    end_date: Optional[str],
) -> List[FeeDataItem]:
    """KIS API에서 수수료 데이터를 가져온다 (로컬 DB 폴백).

    inquire_daily_ccld 체결내역에서 수수료/세금을 추출하여 월별 합산한다.
    """
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings
    from shared.core.timezone import KST

    env_dv = settings.kis_env_dv or "demo"
    now = datetime.now(KST)
    sd_str = start_date or (now - timedelta(days=365)).strftime("%Y-%m-%d")
    ed_str = end_date or now.strftime("%Y-%m-%d")

    sd_date = datetime.strptime(sd_str, "%Y-%m-%d").date() if "-" in sd_str else datetime.strptime(sd_str, "%Y%m%d").date()
    ed_date = datetime.strptime(ed_str, "%Y-%m-%d").date() if "-" in ed_str else datetime.strptime(ed_str, "%Y%m%d").date()
    # Don't query future dates
    today = now.date()
    if ed_date > today:
        ed_date = today

    monthly_fees: Dict[str, dict] = defaultdict(lambda: {"commission": Decimal("0"), "tax": Decimal("0")})

    try:
        chunks = _make_quarterly_chunks(sd_date, ed_date)
        for i, (chunk_sd, chunk_ed) in enumerate(chunks):
            if i > 0:
                await asyncio.sleep(3.0)
            try:
                df1, df2 = await asyncio.wait_for(asyncio.to_thread(
                    dsf.inquire_daily_ccld,
                    env_dv=env_dv,
                    pd_dv="inner",
                    cano=settings.kis_cano,
                    acnt_prdt_cd=settings.kis_account_product_code,
                    inqr_strt_dt=chunk_sd.strftime("%Y%m%d"),
                    inqr_end_dt=chunk_ed.strftime("%Y%m%d"),
                    sll_buy_dvsn_cd="00",
                    ccld_dvsn="01",
                    inqr_dvsn="00",
                    inqr_dvsn_3="00",
                ), timeout=120.0)
                ka.smart_sleep()

                if df1 is not None and not df1.empty:
                    for _, row in df1.iterrows():
                        trade_date = str(row.get("ord_dt", "") or row.get("ordy_date", ""))
                        if len(trade_date) == 8:
                            month_key = f"{trade_date[:4]}-{trade_date[4:6]}"
                        elif len(trade_date) >= 7:
                            month_key = trade_date[:7]
                        else:
                            continue

                        # 수수료 (tot_fee, fee, cmsn_amt 등)
                        fee = Decimal(str(row.get("tot_fee", 0) or row.get("fee", 0) or row.get("cmsn_amt", 0) or 0))
                        # 세금 (tax, tot_tax, tax_amt 등)
                        tax = Decimal(str(row.get("tax", 0) or row.get("tot_tax", 0) or row.get("tax_amt", 0) or 0))

                        monthly_fees[month_key]["commission"] += abs(fee)
                        monthly_fees[month_key]["tax"] += abs(tax)

            except asyncio.TimeoutError:
                logger.warning("KIS fee chunk %s~%s timed out", chunk_sd, chunk_ed)
                continue
            except Exception as exc:
                logger.warning("KIS fee chunk %s~%s failed: %s", chunk_sd, chunk_ed, exc)
                continue

    except Exception as exc:
        logger.warning("KIS fee fallback failed (%s): %s", type(exc).__name__, exc)
        return []

    if not monthly_fees:
        return []

    return [
        FeeDataItem(
            month=month,
            commission=float(monthly_fees[month]["commission"]),
            tax=float(monthly_fees[month]["tax"]),
        )
        for month in sorted(monthly_fees.keys())
    ]


@router.get(
    "/fees",
    response_model=List[FeeDataItem],
    dependencies=[Depends(RequireRead())],
    summary="Get Fee Report Data",
    description="""
    Get monthly commission and tax data.
    
    Aggregates trading fees by month for financial reporting.
    """,
)
async def get_fee_data(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    account: Optional[str] = Query(None, description="Account ID filter"),
    current_user: User = Depends(get_current_user),
    service=Depends(get_report_service),
    cache: RedisCache = Depends(get_redis_cache),
) -> List[FeeDataItem]:
    """월별 수수료 보고서를 조회한다. 로컬 DB 데이터가 없으면 KIS 체결내역에서 수수료를 추출한다."""
    account_id = int(account) if account else None

    # Check Redis cache first
    cache_key = f"fees:{current_user.id}:{start_date}:{end_date}:{account}"
    try:
        cached = await cache.get(cache_key)
        if cached:
            return [FeeDataItem(**item) for item in cached]
    except Exception:
        pass  # Cache miss/error -- fall through to DB fetch

    items = await service.get_fee_report(
        user_id=current_user.id,
        account_id=account_id,
        start_date=start_date,
        end_date=end_date,
    )

    # If local DB has no meaningful data, try KIS API fallback
    has_local_data = any(item.commission > Decimal("0") or item.tax > Decimal("0") for item in items)
    if not has_local_data:
        kis_items = await _fetch_kis_fees(start_date, end_date)
        if kis_items:
            try:
                await cache.set(cache_key, [item.model_dump() for item in kis_items], ttl=3600)
            except Exception:
                pass  # Cache write is best-effort
            return kis_items

    result = [
        FeeDataItem(
            month=item.month,
            commission=float(item.commission),
            tax=float(item.tax),
        )
        for item in items
    ]
    try:
        await cache.set(cache_key, [item.model_dump() for item in result], ttl=3600)
    except Exception:
        pass  # Cache write is best-effort -- result already returned to caller
    return result


@router.get(
    "/balance-history",
    response_model=List[BalanceHistoryPoint],
    dependencies=[Depends(RequireRead())],
    summary="Get Balance History",
    description="""
    Get raw balance change history for an account.
    
    Returns individual balance change records (deposits, withdrawals,
    trade settlements, etc.) within the specified lookback period.
    
    **Requires READ scope.**
    """,
)
async def get_balance_history(
    days: int = Query(90, ge=1, le=365, description="Lookback period in days"),
    account: Optional[str] = Query(None, description="Account ID filter"),
    limit: int = Query(1000, ge=1, le=5000, description="Max records"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> List[BalanceHistoryPoint]:
    """잔고 변동 이력을 조회한다."""
    from shared.database.repositories.balance_history_repo import BalanceHistoryRepository

    account_id = int(account) if account else None
    repo = BalanceHistoryRepository(session)
    records = await repo.get_balance_history(
        account_id=account_id,
        days_back=days,
        limit=limit,
    )

    logger.info(f"Balance history: {len(records)} records (last {days}d)")

    return [BalanceHistoryPoint(**r) for r in records]


@router.get(
    "/equity-curve",
    response_model=List[EquityCurvePoint],
    dependencies=[Depends(RequireRead())],
    summary="Get Daily Equity Curve",
    description="""
    Get daily equity curve data from balance history.
    
    Returns the last balance snapshot per day, providing a clean
    daily equity curve for chart visualization. Uses actual balance
    history data (not synthetic P&L-based computation).
    
    **Requires READ scope.**
    """,
)
async def get_equity_curve(
    days: int = Query(90, ge=1, le=365, description="Lookback period in days"),
    account: Optional[str] = Query(None, description="Account ID filter"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> List[EquityCurvePoint]:
    """일별 에쿼티 커브 데이터를 조회한다. 로컬 DB가 비면 KIS 잔고 폴백."""
    from shared.database.repositories.balance_history_repo import BalanceHistoryRepository

    account_id = int(account) if account else None
    repo = BalanceHistoryRepository(session)
    points = await repo.get_daily_equity_curve(
        account_id=account_id,
        days_back=days,
    )

    if points:
        logger.info(f"Equity curve: {len(points)} daily points (last {days}d)")
        return [EquityCurvePoint(**p) for p in points]

    # KIS 잔고 fallback — 로컬 이력이 없으면 현재 잔고로 1포인트
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka
        from shared.core.config import settings
        from shared.core.timezone import KST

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
        ), timeout=30.0)
        ka.smart_sleep()

        summary_df = None
        if isinstance(result_bal, tuple) and len(result_bal) > 1:
            summary_df = result_bal[1]

        if summary_df is not None and not summary_df.empty:
            row = summary_df.iloc[0]
            cash = float(row.get("dnca_tot_amt", 0) or row.get("prvs_rcdl_excc_amt", 0) or 0)
            equity = float(row.get("tot_evlu_amt", 0) or 0)
            today_str = datetime.now(KST).strftime("%Y-%m-%d")
            logger.info("Equity curve KIS fallback: cash=%.0f, equity=%.0f", cash, equity)
            return [EquityCurvePoint(
                date=today_str,
                cash_balance=cash,
                equity=equity,
                new_balance=equity,
            )]
    except Exception as exc:
        logger.warning("Equity curve KIS fallback failed (%s): %s", type(exc).__name__, exc)

    return []


# ============================================================================
# INVESTMENT PNL CALENDAR — FIFO 기반 종합 손익 캘린더
# ============================================================================


@router.get(
    "/investment-pnl-calendar",
    response_model=InvestmentPnLCalendar,
    dependencies=[Depends(RequireRead())],
    summary="투자 손익 캘린더",
    description="""
    보유 종목의 거래 내역을 기반으로 투자 손익 캘린더를 생성한다.

    FIFO(선입선출) 방식으로 매수/매도를 매칭하여 거래별 상세 손익,
    일자별 손익 캘린더, 월별 요약, 포트폴리오 요약을 반환한다.

    해외주식인 경우 환율을 반영하여 원화 기준으로 환산한다.
    """,
)
async def get_investment_pnl_calendar(
    start_date: Optional[str] = Query(None, description="시작일 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="종료일 (YYYY-MM-DD)"),
    account: Optional[str] = Query(None, description="계좌 ID"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    cache: RedisCache = Depends(get_redis_cache),
) -> InvestmentPnLCalendar:
    """투자 손익 캘린더 데이터를 반환한다."""
    account_id = int(account) if account else None

    # account 미지정 시 사용자의 활성 KIS 연동 계좌를 자동 선택
    if account_id is None:
        account_id = await _resolve_active_account_id(session, current_user.id)

    # 캐시 확인
    cache_key = f"inv-pnl-cal:{current_user.id}:{start_date}:{end_date}:{account_id}"
    try:
        cached = await cache.get(cache_key)
        if cached:
            return InvestmentPnLCalendar(**cached)
    except Exception:
        pass

    # 1) 체결 데이터 수집 (로컬 DB → KIS 폴백)
    trades = await _collect_fills_for_calendar(session, current_user.id, account_id)

    # 2) 현재 보유 포지션의 현재가 조회
    current_prices = await _fetch_current_prices(session, current_user.id, account_id)

    # 3) 종목명 매핑
    symbol_names = await _fetch_symbol_names(session, trades, current_prices)

    # 4) FIFO 기반 거래별 손익 계산
    result = _compute_fifo_pnl_calendar(
        trades, current_prices, symbol_names,
        start_date=start_date, end_date=end_date,
    )

    # 캐시 저장 (10분)
    try:
        await cache.set(cache_key, result.model_dump(), ttl=600)
    except Exception:
        pass

    return result


async def _resolve_active_account_id(
    session: AsyncSession,
    user_id: int,
) -> Optional[int]:
    """사용자의 활성 KIS 연동 계좌 ID를 조회한다.

    KIS 계좌번호(cano)와 매칭되는 계좌를 우선 반환하고,
    없으면 첫 번째 활성 계좌를 반환한다.
    """
    from sqlalchemy import select, and_
    from shared.database.models.trading import AccountModel

    try:
        # KIS 연동 계좌번호 확인
        try:
            from shared.core.config import settings
            kis_cano = settings.kis_cano
        except Exception:
            kis_cano = None

        # 1차: KIS 계좌번호 매칭
        if kis_cano:
            stmt = select(AccountModel.id).where(and_(
                AccountModel.user_id == user_id,
                AccountModel.is_active == True,
                AccountModel.account_number.contains(kis_cano),
            )).limit(1)
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            if row:
                return row

        # 2차: 첫 번째 활성 계좌
        stmt = select(AccountModel.id).where(and_(
            AccountModel.user_id == user_id,
            AccountModel.is_active == True,
        )).order_by(AccountModel.created_at.asc()).limit(1)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()
    except Exception as exc:
        logger.warning("활성 계좌 조회 실패: %s", exc)
        return None


async def _collect_fills_for_calendar(
    session: AsyncSession,
    user_id: int,
    account_id: Optional[int],
) -> List[dict]:
    """로컬 DB에서 체결 내역을 수집한다."""
    from sqlalchemy import select, and_
    from shared.database.models.trading import OrderModel, OrderFillModel, AccountModel

    try:
        conditions = [AccountModel.user_id == user_id]
        if account_id is not None:
            conditions.append(AccountModel.id == account_id)

        stmt = (
            select(
                OrderFillModel.filled_at,
                OrderFillModel.fill_price,
                OrderFillModel.fill_quantity,
                OrderFillModel.commission,
                OrderModel.symbol,
                OrderModel.order_side,
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(and_(*conditions))
            .order_by(OrderFillModel.filled_at.asc())
        )

        result = await session.execute(stmt)
        rows = result.all()

        trades = []
        for row in rows:
            if row.filled_at is None:
                continue
            side_raw = str(row.order_side or "")
            if side_raw.upper() in ("SELL", "01", "매도"):
                side = "SELL"
            else:
                side = "BUY"

            qty = int(row.fill_quantity or 0)
            price = Decimal(str(row.fill_price or 0))
            commission = Decimal(str(row.commission or 0))

            if qty > 0 and price > 0:
                trades.append({
                    "date": row.filled_at.strftime("%Y-%m-%d"),
                    "datetime": row.filled_at,
                    "side": side,
                    "symbol": str(row.symbol or ""),
                    "qty": qty,
                    "price": price,
                    "commission": commission,
                })
        return trades
    except Exception as exc:
        logger.warning("체결 내역 수집 실패: %s", exc)

    # KIS API 폴백
    return await _collect_fills_from_kis()


async def _collect_fills_from_kis() -> List[dict]:
    """KIS API에서 체결 내역을 수집한다 (로컬 DB 폴백)."""
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka
        from shared.core.config import settings
        from shared.core.timezone import KST

        env_dv = settings.kis_env_dv or "demo"
        now = datetime.now(KST)
        today = now.date()
        max_lookback = 85
        fetch_start = today - timedelta(days=max_lookback)

        chunks = _make_quarterly_chunks(fetch_start, today)
        all_trades = []

        for i, (chunk_sd, chunk_ed) in enumerate(chunks):
            if i > 0:
                await asyncio.sleep(3.0)

            chunk_pd_dv = "inner" if env_dv == "demo" else (
                "before" if chunk_sd < today - timedelta(days=max_lookback) else "inner"
            )

            try:
                df1, _df2 = await asyncio.wait_for(asyncio.to_thread(
                    dsf.inquire_daily_ccld,
                    env_dv=env_dv,
                    pd_dv=chunk_pd_dv,
                    cano=settings.kis_cano,
                    acnt_prdt_cd=settings.kis_account_product_code,
                    inqr_strt_dt=chunk_sd.strftime("%Y%m%d"),
                    inqr_end_dt=chunk_ed.strftime("%Y%m%d"),
                    sll_buy_dvsn_cd="00",
                    ccld_dvsn="01",
                    inqr_dvsn="01",
                    inqr_dvsn_3="00",
                ), timeout=120.0)
                ka.smart_sleep()

                if df1 is not None and not df1.empty:
                    for _, row in df1.iterrows():
                        trade_date = str(row.get("ord_dt", "") or row.get("ordy_date", ""))
                        if len(trade_date) == 8:
                            trade_date = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:8]}"

                        side_code = str(row.get("sll_buy_dvsn_cd", "") or "")
                        side = "SELL" if side_code in ("01", "매도") else "BUY"
                        qty = int(row.get("tot_ccld_qty", 0) or row.get("ccld_qty", 0) or 0)
                        price = Decimal(str(row.get("avg_prvs", 0) or row.get("ccld_prvs", 0) or 0))
                        commission = Decimal(str(row.get("tot_fee", 0) or row.get("fee", 0) or 0))
                        stock_code = str(row.get("pdno", "") or "")

                        if trade_date and qty > 0 and price > 0:
                            all_trades.append({
                                "date": trade_date,
                                "datetime": None,
                                "side": side,
                                "symbol": stock_code,
                                "qty": qty,
                                "price": price,
                                "commission": abs(commission),
                            })
            except Exception as exc:
                logger.warning("KIS 체결 조회 실패 (%s~%s): %s", chunk_sd, chunk_ed, exc)
                continue

        return sorted(all_trades, key=lambda t: t["date"])
    except Exception as exc:
        logger.warning("KIS 체결 내역 수집 실패: %s", exc)
        return []


async def _fetch_current_prices(
    session: AsyncSession,
    user_id: int,
    account_id: Optional[int],
) -> Dict[str, dict]:
    """현재 보유 포지션의 현재가 정보를 조회한다."""
    from sqlalchemy import select, and_
    from shared.database.models.trading import PositionModel, AccountModel

    prices: Dict[str, dict] = {}
    try:
        conditions = [
            AccountModel.user_id == user_id,
            PositionModel.quantity > 0,
        ]
        if account_id is not None:
            conditions.append(AccountModel.id == account_id)

        stmt = (
            select(
                PositionModel.symbol,
                PositionModel.quantity,
                PositionModel.average_price,
                PositionModel.current_price,
            )
            .join(AccountModel, PositionModel.account_id == AccountModel.id)
            .where(and_(*conditions))
        )
        result = await session.execute(stmt)
        for row in result.all():
            prices[row.symbol] = {
                "quantity": int(row.quantity or 0),
                "avg_price": Decimal(str(row.average_price or 0)),
                "current_price": Decimal(str(row.current_price or 0)),
            }
    except Exception as exc:
        logger.warning("현재가 조회 실패: %s", exc)

    # KIS 잔고 폴백으로 현재가 보강
    if not prices:
        prices = await _fetch_current_prices_kis()

    return prices


async def _fetch_current_prices_kis() -> Dict[str, dict]:
    """KIS API에서 보유 잔고 현재가를 조회한다."""
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka
        from shared.core.config import settings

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
        ), timeout=30.0)
        ka.smart_sleep()

        positions_df = result_bal[0] if isinstance(result_bal, tuple) and len(result_bal) > 0 else result_bal
        prices: Dict[str, dict] = {}
        if positions_df is not None and not positions_df.empty:
            for _, row in positions_df.iterrows():
                symbol = str(row.get("pdno", "") or "")
                if not symbol:
                    continue
                prices[symbol] = {
                    "quantity": int(row.get("hldg_qty", 0) or 0),
                    "avg_price": Decimal(str(row.get("pchs_avg_pric", 0) or 0)),
                    "current_price": Decimal(str(row.get("prpr", 0) or 0)),
                }
        return prices
    except Exception as exc:
        logger.warning("KIS 현재가 조회 실패: %s", exc)
        return {}


async def _fetch_symbol_names(
    session: AsyncSession,
    trades: List[dict],
    current_prices: Dict[str, dict],
) -> Dict[str, str]:
    """종목코드 → 종목명 매핑을 조회한다."""
    symbols = set()
    for t in trades:
        symbols.add(t["symbol"])
    for s in current_prices:
        symbols.add(s)

    if not symbols:
        return {}

    name_map: Dict[str, str] = {}
    try:
        from sqlalchemy import select, or_
        from shared.database.models.stock import StockModel
        stmt = select(StockModel.symbol, StockModel.name).where(
            StockModel.symbol.in_(list(symbols))
        )
        result = await session.execute(stmt)
        for row in result.all():
            name_map[row.symbol] = row.name or row.symbol
    except Exception:
        pass

    return name_map


def _compute_fifo_pnl_calendar(
    trades: List[dict],
    current_prices: Dict[str, dict],
    symbol_names: Dict[str, str],
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> InvestmentPnLCalendar:
    """FIFO 방식으로 거래별 손익을 계산하고 캘린더 데이터를 생성한다.

    매수 시: FIFO 큐에 (수량, 단가, 매수일) 추가
    매도 시: FIFO 큐 선두부터 차례로 매칭하여 실현손익 계산
    미보유: (현재가 - 평균매수가) × 보유수량 으로 미실현손익 계산

    해외주식 환율: 향후 exchange_rate 필드로 확장 가능.
    """
    from collections import deque
    from decimal import ROUND_HALF_UP

    KOSDAQ_TAX_RATE = Decimal("0.0023")  # 증권거래세 0.23%
    DEFAULT_COMMISSION_RATE = Decimal("0.00015")  # 수수료 0.015%

    # ── FIFO 큐: symbol → deque of (qty, price, date, commission_per_share) ──
    fifo_queues: Dict[str, deque] = defaultdict(deque)
    trade_details: List[TradeDetailItem] = []
    daily_pnl_map: Dict[str, dict] = defaultdict(lambda: {
        "realized": Decimal("0"), "unrealized": Decimal("0"),
        "trade_count": 0, "win": 0, "loss": 0,
    })

    sd = start_date or "1900-01-01"
    ed = end_date or "9999-12-31"

    # ── 체결 내역 처리 ──
    for trade in sorted(trades, key=lambda t: t["date"]):
        symbol = trade["symbol"]
        qty = trade["qty"]
        price = trade["price"]
        date_str = trade["date"]
        commission = trade.get("commission", Decimal("0"))
        if commission == Decimal("0"):
            commission = (price * qty * DEFAULT_COMMISSION_RATE).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )

        if trade["side"] == "BUY":
            fifo_queues[symbol].append({
                "qty": qty,
                "price": price,
                "date": date_str,
                "commission": commission,
            })
        elif trade["side"] == "SELL":
            remaining = qty
            sell_commission = commission
            sell_tax = (price * qty * KOSDAQ_TAX_RATE).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )

            while remaining > 0 and fifo_queues[symbol]:
                lot = fifo_queues[symbol][0]
                match_qty = min(remaining, lot["qty"])

                buy_cost = lot["price"] * match_qty
                sell_proceeds = price * match_qty
                buy_commission_portion = (
                    lot["commission"] * match_qty / lot["qty"]
                ).quantize(Decimal("1"), rounding=ROUND_HALF_UP) if lot["qty"] > 0 else Decimal("0")
                sell_commission_portion = (
                    sell_commission * match_qty / qty
                ).quantize(Decimal("1"), rounding=ROUND_HALF_UP) if qty > 0 else Decimal("0")
                tax_portion = (
                    sell_tax * match_qty / qty
                ).quantize(Decimal("1"), rounding=ROUND_HALF_UP) if qty > 0 else Decimal("0")

                realized = sell_proceeds - buy_cost - buy_commission_portion - sell_commission_portion - tax_portion
                return_pct = (
                    float((realized / buy_cost * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                    if buy_cost > 0 else 0.0
                )

                if sd <= date_str <= ed:
                    trade_details.append(TradeDetailItem(
                        symbol=symbol,
                        symbol_name=symbol_names.get(symbol, ""),
                        buy_date=lot["date"],
                        sell_date=date_str,
                        avg_buy_price=float(lot["price"]),
                        sell_price=float(price),
                        current_price=float(current_prices.get(symbol, {}).get("current_price", price)),
                        quantity=match_qty,
                        realized_pnl=float(realized),
                        unrealized_pnl=0.0,
                        commission=float(buy_commission_portion + sell_commission_portion),
                        tax=float(tax_portion),
                        return_pct=return_pct,
                        is_closed=True,
                    ))

                    daily_pnl_map[date_str]["realized"] += realized
                    daily_pnl_map[date_str]["trade_count"] += 1
                    if realized > 0:
                        daily_pnl_map[date_str]["win"] += 1
                    elif realized < 0:
                        daily_pnl_map[date_str]["loss"] += 1

                lot["qty"] -= match_qty
                if lot["qty"] <= 0:
                    fifo_queues[symbol].popleft()

                remaining -= match_qty

    # ── 미실현 손익 계산 (잔여 FIFO 큐 + current_prices) ──
    total_investment = Decimal("0")
    total_evaluation = Decimal("0")
    total_unrealized = Decimal("0")
    total_realized = Decimal("0")
    total_commission = Decimal("0")
    total_tax = Decimal("0")
    holdings: List[TradeDetailItem] = []

    for symbol, queue in fifo_queues.items():
        if not queue:
            continue
        cp_info = current_prices.get(symbol, {})
        cp = Decimal(str(cp_info.get("current_price", 0)))

        for lot in queue:
            if lot["qty"] <= 0:
                continue
            buy_cost = lot["price"] * lot["qty"]
            eval_value = cp * lot["qty"] if cp > 0 else buy_cost

            est_sell_commission = (eval_value * DEFAULT_COMMISSION_RATE).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
            est_sell_tax = (eval_value * KOSDAQ_TAX_RATE).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )

            unrealized = eval_value - buy_cost - lot["commission"] - est_sell_commission - est_sell_tax
            return_pct = (
                float((unrealized / buy_cost * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                if buy_cost > 0 else 0.0
            )

            holdings.append(TradeDetailItem(
                symbol=symbol,
                symbol_name=symbol_names.get(symbol, ""),
                buy_date=lot["date"],
                sell_date=None,
                avg_buy_price=float(lot["price"]),
                sell_price=None,
                current_price=float(cp),
                quantity=lot["qty"],
                realized_pnl=0.0,
                unrealized_pnl=float(unrealized),
                commission=float(lot["commission"] + est_sell_commission),
                tax=float(est_sell_tax),
                return_pct=return_pct,
                is_closed=False,
            ))

            total_investment += buy_cost
            total_evaluation += eval_value
            total_unrealized += unrealized

    # ── 총 실현손익 합산 ──
    for detail in trade_details:
        total_realized += Decimal(str(detail.realized_pnl))
        total_commission += Decimal(str(detail.commission))
        total_tax += Decimal(str(detail.tax))

    for h in holdings:
        total_commission += Decimal(str(h.commission))
        total_tax += Decimal(str(h.tax))

    # ── 일자별 캘린더 생성 (누적 계산) ──
    daily_calendar: List[DailyPnLCalendarItem] = []
    cumulative_pnl = Decimal("0")
    cumulative_investment = Decimal("0")

    for dt in sorted(daily_pnl_map.keys()):
        d = daily_pnl_map[dt]
        net_pnl = d["realized"] + d["unrealized"]
        cumulative_pnl += net_pnl

        # 투자원금 추정 (매수 체결 기준)
        day_buys = sum(
            Decimal(str(t["price"])) * t["qty"]
            for t in trades if t["date"] == dt and t["side"] == "BUY"
        )
        cumulative_investment += day_buys
        cum_return = (
            float((cumulative_pnl / cumulative_investment * 100).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )) if cumulative_investment > 0 else 0.0
        )

        daily_calendar.append(DailyPnLCalendarItem(
            date=dt,
            realized_pnl=float(d["realized"]),
            unrealized_pnl=float(d["unrealized"]),
            net_pnl=float(net_pnl),
            cumulative_pnl=float(cumulative_pnl),
            cumulative_return_pct=cum_return,
            trade_count=d["trade_count"],
            win_trades=d["win"],
            loss_trades=d["loss"],
        ))

    # ── 월별 요약 생성 ──
    monthly_map: Dict[str, dict] = defaultdict(lambda: {
        "realized": Decimal("0"), "unrealized": Decimal("0"),
        "trade_count": 0, "win": 0, "loss": 0,
        "stock_pnl": defaultdict(lambda: Decimal("0")),
    })

    for detail in trade_details:
        month = detail.sell_date[:7] if detail.sell_date else ""
        if not month:
            continue
        m = monthly_map[month]
        m["realized"] += Decimal(str(detail.realized_pnl))
        m["trade_count"] += 1
        if detail.realized_pnl > 0:
            m["win"] += 1
        elif detail.realized_pnl < 0:
            m["loss"] += 1
        m["stock_pnl"][detail.symbol] += Decimal(str(detail.realized_pnl))

    monthly_summary: List[MonthlySummaryItem] = []
    for month in sorted(monthly_map.keys()):
        m = monthly_map[month]
        stock_pnl = m["stock_pnl"]

        best_symbol = max(stock_pnl, key=stock_pnl.get, default="") if stock_pnl else ""
        worst_symbol = min(stock_pnl, key=stock_pnl.get, default="") if stock_pnl else ""

        total_month = m["realized"] + m["unrealized"]
        monthly_summary.append(MonthlySummaryItem(
            month=month,
            realized_pnl=float(m["realized"]),
            unrealized_pnl=float(m["unrealized"]),
            total_pnl=float(total_month),
            return_pct=0.0,
            trade_count=m["trade_count"],
            win_trades=m["win"],
            loss_trades=m["loss"],
            best_stock=best_symbol,
            best_stock_name=symbol_names.get(best_symbol, ""),
            best_stock_pnl=float(stock_pnl.get(best_symbol, 0)),
            worst_stock=worst_symbol,
            worst_stock_name=symbol_names.get(worst_symbol, ""),
            worst_stock_pnl=float(stock_pnl.get(worst_symbol, 0)),
        ))

    # ── 포트폴리오 요약 ──
    total_pnl = total_realized + total_unrealized
    total_return = (
        float((total_pnl / total_investment * 100).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )) if total_investment > 0 else 0.0
    )

    portfolio_summary = PortfolioPnLSummary(
        total_investment=float(total_investment),
        total_evaluation=float(total_evaluation),
        total_realized_pnl=float(total_realized),
        total_unrealized_pnl=float(total_unrealized),
        total_pnl=float(total_pnl),
        total_return_pct=total_return,
        total_commission=float(total_commission),
        total_tax=float(total_tax),
        position_count=len(holdings),
        holdings=holdings,
    )

    return InvestmentPnLCalendar(
        trade_details=trade_details,
        daily_calendar=daily_calendar,
        monthly_summary=monthly_summary,
        portfolio_summary=portfolio_summary,
    )
