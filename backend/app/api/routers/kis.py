"""
KIS Trading Data API Router
===============================

Exposes KIS OpenAPI data through the backend REST API.
All endpoints require READ authentication scope.

Groups:
- /kis/quote — 실시간 시세, 호가, 체결
- /kis/ranking — 등락률, 거래량, 시총 순위
- /kis/investor — 투자자 매매동향
- /kis/financial — 재무제표, 성장/수익/안정성 비율
- /kis/corporate — 기업 이벤트 (배당, 증자, 분할 등)
- /kis/account — 잔고, 주문가능, 손익
- /kis/overseas — 해외주식
- /kis/ws-types — WebSocket 구독 유형 조회
- /kis/bond — 채권
- /kis/futures — 선물/옵션
- /kis/elw — ELW
- /kis/etf — ETF/ETN
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from shared.core.config import settings
from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead, RequireTrade

logger = get_logger(__name__)

router = APIRouter(prefix="/kis", tags=["KIS API"])

# KIS environment: real / demo / "" (local)
_KIS_ENV_DV = settings.kis_env_dv

# Timeout for KIS API calls (seconds).
# KIS VTS (virtual trading) can take 3-5s; real production is faster.
_KIS_TIMEOUT = 8.0
# Balance queries paginate with 1.2s sleep per page (VTS rate limit).
# With 20+ holdings, pagination can take 20-30s.
_KIS_BALANCE_TIMEOUT = 30.0

# Simple circuit breaker with auto-reset after cooldown
_kis_circuit_open = False
_kis_circuit_opened_at: float = 0.0
_KIS_CIRCUIT_COOLDOWN = 30.0  # seconds before retry
_kis_consecutive_failures: int = 0
_KIS_CIRCUIT_THRESHOLD = 3  # trip after N consecutive failures


def _is_kis_circuit_open() -> bool:
    """Check if circuit is open; auto-reset after cooldown."""
    global _kis_circuit_open, _kis_circuit_opened_at
    if not _kis_circuit_open:
        return False
    import time
    if (time.time() - _kis_circuit_opened_at) >= _KIS_CIRCUIT_COOLDOWN:
        _kis_circuit_open = False
        _kis_circuit_opened_at = 0.0
        logger.info("KIS circuit breaker reset after %.0fs cooldown", _KIS_CIRCUIT_COOLDOWN)
        return False
    return True


def _record_kis_failure():
    """Record a failure; trip circuit only after consecutive threshold."""
    global _kis_circuit_open, _kis_circuit_opened_at, _kis_consecutive_failures
    import time
    _kis_consecutive_failures += 1
    if _kis_consecutive_failures >= _KIS_CIRCUIT_THRESHOLD:
        _kis_circuit_open = True
        _kis_circuit_opened_at = time.time()
        logger.warning("KIS circuit breaker OPEN after %d consecutive failures", _kis_consecutive_failures)


def _record_kis_success():
    """Reset failure counter on success."""
    global _kis_consecutive_failures
    _kis_consecutive_failures = 0


def _trip_kis_circuit():
    """Open the circuit breaker immediately (for critical errors)."""
    global _kis_circuit_open, _kis_circuit_opened_at, _kis_consecutive_failures
    import time
    _kis_circuit_open = True
    _kis_circuit_opened_at = time.time()
    _kis_consecutive_failures = _KIS_CIRCUIT_THRESHOLD


_kis_auth_done = False
_kis_auth_time: float = 0.0
# Re-authenticate proactively before token expires.
# KIS tokens are valid for 24h; refresh at 20h to avoid edge-case expiry.
_KIS_TOKEN_REFRESH_INTERVAL = 20 * 3600


def _ensure_kis_auth():
    """Lazy-initialize legacy KIS auth; re-authenticate when token expires."""
    global _kis_auth_done, _kis_auth_time
    import time as _t

    if settings.kis_mode == "local":
        _kis_auth_done = True
        return

    from shared.clients.kis.functions import kis_auth as ka

    now = _t.time()

    if _kis_auth_done:
        # Proactive renewal: re-auth before token expires
        if (now - _kis_auth_time) < _KIS_TOKEN_REFRESH_INTERVAL:
            return
        logger.info("KIS token approaching expiry (%.0fh), re-authenticating...",
                     (now - _kis_auth_time) / 3600)
        _kis_auth_done = False

    # First-time init: check if valid token already exists in env
    env = ka.getTREnv()
    if env.my_url and env.my_token:
        # Verify via file-based expiry check
        if ka.read_token() is not None:
            _kis_auth_done = True
            _kis_auth_time = now
            return
        # Token in env but expired — fall through to re-auth

    try:
        svr = settings.kis_svr
        ka.auth(svr=svr)
        _kis_auth_done = True
        _kis_auth_time = now
        logger.info("KIS auth initialized (svr=%s)", svr)
    except Exception as exc:
        logger.warning("KIS auth failed: %s", exc)


def _force_kis_reauth():
    """Force re-authentication on next call (e.g., after token expiry error)."""
    global _kis_auth_done, _kis_auth_time
    _kis_auth_done = False
    _kis_auth_time = 0.0
    logger.info("KIS auth invalidated — will re-authenticate on next request")


# ======================================================================
# Quote / Price
# ======================================================================

@router.get(
    "/quote/{symbol}",
    summary="KIS 종목 현재가",
    dependencies=[Depends(RequireRead())],
)
async def kis_quote(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_price,
                env_dv=_KIS_ENV_DV,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            _record_kis_failure()
            logger.warning("KIS quote failed for %s: %s", symbol, exc)

    # LS Fallback — t1102 현재가
    try:
        from shared.clients.ls.client import get_ls_client
        ls = await get_ls_client()
        price = await ls.get_stock_price(symbol)
        if price is not None:
            return {"stck_prpr": str(int(price)), "source": "ls"}
    except Exception as exc:
        logger.warning("LS quote fallback failed for %s: %s", symbol, exc)

    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No data for {symbol}")


@router.get(
    "/asking-price/{symbol}",
    summary="KIS 호가 (예상체결)",
    dependencies=[Depends(RequireRead())],
)
async def kis_asking_price(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.inquire_asking_price_exp_ccn, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            _record_kis_failure()
            logger.warning("KIS asking price failed for %s: %s", symbol, exc)

    # LS Fallback — t1101 호가
    try:
        from shared.clients.ls.client import get_ls_client
        ls = await get_ls_client()
        orderbook = await ls.get_orderbook(symbol)
        if orderbook:
            return {**orderbook, "source": "ls"}
    except Exception as exc:
        logger.warning("LS orderbook fallback failed for %s: %s", symbol, exc)

    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No asking price for {symbol}")


@router.get(
    "/conclusion/{symbol}",
    summary="KIS 체결 데이터",
    dependencies=[Depends(RequireRead())],
)
async def kis_conclusion(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.inquire_ccnl, "real", "J", symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            _record_kis_failure()
            logger.warning("KIS conclusion failed for %s: %s", symbol, exc)

    # LS Fallback — t1301 체결
    try:
        from shared.clients.ls.client import get_ls_client
        ls = await get_ls_client()
        executions = await ls.get_executions(symbol)
        if executions:
            return executions
    except Exception as exc:
        logger.warning("LS executions fallback failed for %s: %s", symbol, exc)

    return []


@router.get(
    "/daily-price/{symbol}",
    summary="KIS 일별 시세",
    dependencies=[Depends(RequireRead())],
)
async def kis_daily_price(
    symbol: str,
    period: str = Query("D", description="D=일, W=주, M=월"),
    start_date: str = Query("", description="시작일 YYYYMMDD (빈값=전체)"),
    end_date: str = Query("", description="종료일 YYYYMMDD (빈값=오늘)"),
):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from datetime import datetime, timedelta

    if not end_date:
        end_date = datetime.now().strftime("%Y%m%d")
    if not start_date:
        start_date = "19500101"

    all_records = []
    current_end = end_date

    if not _is_kis_circuit_open():
        for _ in range(100):
            try:
                _, df = await asyncio.wait_for(asyncio.to_thread(
                    dsf.inquire_daily_itemchartprice,
                    env_dv=_KIS_ENV_DV,
                    fid_cond_mrkt_div_code="J",
                    fid_input_iscd=symbol,
                    fid_input_date_1=start_date,
                    fid_input_date_2=current_end,
                    fid_period_div_code=period,
                    fid_org_adj_prc="0",
                ), timeout=_KIS_TIMEOUT)
            except (Exception, asyncio.TimeoutError) as exc:
                _record_kis_failure()
                logger.warning("KIS daily price failed for %s: %s", symbol, exc)
                break
            ka.smart_sleep()

            if df is None or df.empty:
                break

            records = df.to_dict(orient="records")
            all_records.extend(records)

            date_col = next((c for c in df.columns if "date" in c.lower() or c == "stck_bsop_date"), None)
            if date_col is None:
                break
            earliest = df[date_col].min()
            if not earliest or earliest <= start_date:
                break
            try:
                dt = datetime.strptime(str(earliest), "%Y%m%d")
                current_end = (dt - timedelta(days=1)).strftime("%Y%m%d")
            except ValueError:
                break
            if current_end < start_date:
                break

    return all_records


@router.get(
    "/time-chart/{symbol}",
    summary="KIS 분봉 차트",
    dependencies=[Depends(RequireRead())],
)
async def kis_time_chart(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_time_itemchartprice,
                env_dv=_KIS_ENV_DV,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
                fid_input_hour_1="",
                fid_pw_data_incu_yn="Y",
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS time chart failed for %s: %s", symbol, exc)
    return []


@router.get(
    "/vi-status/{symbol}",
    summary="KIS VI 상태 조회",
    dependencies=[Depends(RequireRead())],
)
async def kis_vi_status(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.inquire_vi_status, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS VI status failed for %s: %s", symbol, exc)
    return {}


@router.get(
    "/overtime/{symbol}",
    summary="KIS 시간외 가격",
    dependencies=[Depends(RequireRead())],
)
async def kis_overtime_price(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.inquire_daily_overtime_price, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS overtime price failed for %s: %s", symbol, exc)
    return []


# ======================================================================
# Ranking
# ======================================================================

@router.get(
    "/ranking/fluctuation",
    summary="KIS 등락률 순위",
    dependencies=[Depends(RequireRead())],
)
async def kis_fluctuation_rank():
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.fluctuation,
                fid_cond_mrkt_div_code="J", fid_cond_scr_div_code="20170",
                fid_rank_sort_cls_code="0", fid_div_cls_code="0",
                fid_input_iscd="0000", fid_trgt_exls_cls_code="0",
                fid_trgt_cls_code="0", fid_vol_cnt="",
                fid_input_price_1="", fid_input_price_2="",
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            _record_kis_failure()
            logger.warning("KIS fluctuation rank failed: %s", exc)

    # LS Fallback — t1441
    try:
        from shared.clients.ls.client import get_ls_client
        ls = await get_ls_client()
        return await ls.get_fluctuation_rank()
    except Exception as exc:
        logger.warning("LS fluctuation rank fallback failed: %s", exc)
    return []


@router.get(
    "/ranking/volume",
    summary="KIS 거래량 순위",
    dependencies=[Depends(RequireRead())],
)
async def kis_volume_rank():
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.volume_rank), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            _record_kis_failure()
            logger.warning("KIS volume rank failed: %s", exc)

    # LS Fallback — t1452
    try:
        from shared.clients.ls.client import get_ls_client
        ls = await get_ls_client()
        return await ls.get_volume_rank()
    except Exception as exc:
        logger.warning("LS volume rank fallback failed: %s", exc)
    return []


@router.get(
    "/ranking/market-cap",
    summary="KIS 시가총액 순위",
    dependencies=[Depends(RequireRead())],
)
async def kis_market_cap_rank():
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.market_cap), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            _record_kis_failure()
            logger.warning("KIS market cap rank failed: %s", exc)

    # LS Fallback — t1444
    try:
        from shared.clients.ls.client import get_ls_client
        ls = await get_ls_client()
        return await ls.get_market_cap_rank()
    except Exception as exc:
        logger.warning("LS market cap rank fallback failed: %s", exc)
    return []


@router.get(
    "/ranking/disparity",
    summary="KIS 이격도 순위",
    dependencies=[Depends(RequireRead())],
)
async def kis_disparity_rank():
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.disparity,
                fid_input_price_2="", fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="20178", fid_div_cls_code="0",
                fid_rank_sort_cls_code="0", fid_hour_cls_code="20",
                fid_input_iscd="0000", fid_trgt_cls_code="0",
                fid_trgt_exls_cls_code="0", fid_input_price_1="",
                fid_vol_cnt="",
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS disparity rank failed: %s", exc)
    return []


@router.get(
    "/ranking/near-new-highlow",
    summary="KIS 신고/신저가 근접",
    dependencies=[Depends(RequireRead())],
)
async def kis_near_new_highlow():
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.near_new_highlow), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS near new highlow failed: %s", exc)
    return []


# ======================================================================
# Investor / Institutional
# ======================================================================

@router.get(
    "/investor/{symbol}",
    summary="KIS 종목별 투자자 매매동향",
    dependencies=[Depends(RequireRead())],
)
async def kis_investor(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_investor,
                env_dv=_KIS_ENV_DV,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS investor failed for %s: %s", symbol, exc)
    return []


@router.get(
    "/investor/foreign-institution",
    summary="KIS 외국계 전체 매매동향",
    dependencies=[Depends(RequireRead())],
)
async def kis_foreign_institution():
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.foreign_institution_total), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            _record_kis_failure()
            logger.warning("KIS foreign institution failed: %s", exc)

    # LS Fallback — t1775
    try:
        from shared.clients.ls.client import get_ls_client
        ls = await get_ls_client()
        return await ls.get_foreign_trading_rank()
    except Exception as exc:
        logger.warning("LS foreign trading fallback failed: %s", exc)
    return []


@router.get(
    "/member/{symbol}",
    summary="KIS 종목별 회원사 매매동향",
    dependencies=[Depends(RequireRead())],
)
async def kis_member(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_member,
                env_dv=_KIS_ENV_DV,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS member failed for %s: %s", symbol, exc)
    return []


# ======================================================================
# News / Opinion
# ======================================================================

@router.get(
    "/news/{symbol}",
    summary="KIS 종목 뉴스",
    dependencies=[Depends(RequireRead())],
)
async def kis_news(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.news_title, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS news failed for %s: %s", symbol, exc)
    return []


@router.get(
    "/opinion/{symbol}",
    summary="KIS 투자의견",
    dependencies=[Depends(RequireRead())],
)
async def kis_opinion(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.invest_opinion, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS opinion failed for %s: %s", symbol, exc)
    return []


# ======================================================================
# Financial
# ======================================================================

@router.get(
    "/financial/{symbol}/balance-sheet",
    summary="KIS 대차대조표",
    dependencies=[Depends(RequireRead())],
)
async def kis_balance_sheet(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.finance_balance_sheet, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS balance sheet failed for %s: %s", symbol, exc)
    return []


@router.get(
    "/financial/{symbol}/income-statement",
    summary="KIS 손익계산서",
    dependencies=[Depends(RequireRead())],
)
async def kis_income_statement(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.finance_income_statement, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS income statement failed for %s: %s", symbol, exc)
    return []


@router.get(
    "/financial/{symbol}/ratios",
    summary="KIS 재무비율 (성장/수익/안정성)",
    dependencies=[Depends(RequireRead())],
)
async def kis_financial_ratios(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            growth = await asyncio.wait_for(asyncio.to_thread(dsf.finance_growth_ratio, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            profit = await asyncio.wait_for(asyncio.to_thread(dsf.finance_profit_ratio, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            stability = await asyncio.wait_for(asyncio.to_thread(dsf.finance_stability_ratio, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()

            return {
                "growth": growth.to_dict(orient="records") if growth is not None and not growth.empty else [],
                "profit": profit.to_dict(orient="records") if profit is not None and not profit.empty else [],
                "stability": stability.to_dict(orient="records") if stability is not None and not stability.empty else [],
            }
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS financial ratios failed for %s: %s", symbol, exc)
    return {}


@router.get(
    "/financial/{symbol}/estimate",
    summary="KIS 추정실적",
    dependencies=[Depends(RequireRead())],
)
async def kis_estimate(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.estimate_perform, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS estimate failed for %s: %s", symbol, exc)
    return []


# ======================================================================
# Corporate Action (KSD Info)
# ======================================================================

@router.get(
    "/corporate/{symbol}/dividend",
    summary="KIS 배당 정보",
    dependencies=[Depends(RequireRead())],
)
async def kis_dividend(symbol: str):
    from shared.clients.kis.corporate_actions import KISCorporateActionCollector
    return await KISCorporateActionCollector.fetch_dividend(symbol)


@router.get(
    "/corporate/{symbol}/all",
    summary="KIS 기업이벤트 전체 (배당/증자/분할/주총 등)",
    dependencies=[Depends(RequireRead())],
)
async def kis_corporate_all(symbol: str):
    from shared.clients.kis.corporate_actions import KISCorporateActionCollector
    return await KISCorporateActionCollector.fetch_all(symbol)


# ======================================================================
# Credit / Short Sale
# ======================================================================

@router.get(
    "/credit/{symbol}",
    summary="KIS 신용잔고",
    dependencies=[Depends(RequireRead())],
)
async def kis_credit_balance(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.credit_balance, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS credit balance failed for %s: %s", symbol, exc)
    return []


@router.get(
    "/short-sale/{symbol}",
    summary="KIS 공매도 데이터",
    dependencies=[Depends(RequireRead())],
)
async def kis_short_sale(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.daily_short_sale, pdno=symbol), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS short sale failed for %s: %s", symbol, exc)
    return []


# ======================================================================
# Account (requires TRADE scope)
# ======================================================================

def _is_empty_due_to_error(df) -> bool:
    """Detect if a DataFrame is empty due to an API error (e.g., expired token).

    A legitimate empty result has columns but 0 rows.
    An error result (token expiry, etc.) has no columns at all.
    """
    import pandas as pd
    if df is None:
        return True
    if isinstance(df, pd.DataFrame) and df.empty and len(df.columns) == 0:
        return True
    return False


@router.get(
    "/account/balance",
    summary="KIS 잔고 조회",
    dependencies=[Depends(RequireTrade())],
)
async def kis_balance():
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings

    _ensure_kis_auth()

    for attempt in range(2):
        if _is_kis_circuit_open():
            break
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_balance,
                env_dv=_KIS_ENV_DV,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                afhr_flpr_yn="N",
                inqr_dvsn="02",
                unpr_dvsn="01",
                fund_sttl_icld_yn="N",
                fncg_amt_auto_rdpt_yn="N",
                prcs_dvsn="00",
            ), timeout=_KIS_BALANCE_TIMEOUT)
            if isinstance(df, tuple):
                df = df[0] if len(df) > 0 else None
            ka.smart_sleep()
            if df is not None and not df.empty:
                _record_kis_success()
                return df.to_dict(orient="records")
            # Empty result with no columns likely means token expiry
            if attempt == 0 and _is_empty_due_to_error(df):
                logger.info("KIS balance returned empty (possible token expiry), re-authenticating...")
                _force_kis_reauth()
                _ensure_kis_auth()
                continue
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            if attempt == 0 and "EGW" in str(exc):
                logger.info("KIS token expiry detected, re-authenticating...")
                _force_kis_reauth()
                _ensure_kis_auth()
                continue
            logger.warning("KIS balance failed: %s", exc)
    return []


@router.get(
    "/account/balance-full",
    summary="KIS 잔고 조회(호환) — 종목 잔고 + 계좌 요약",
    dependencies=[Depends(RequireTrade())],
)
async def kis_balance_full():
    """output1(종목 잔고) + output2(총평가·총손익 요약)를 함께 반환."""
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings

    _ensure_kis_auth()

    for attempt in range(2):
        if _is_kis_circuit_open():
            break
        try:
            result = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_balance,
                env_dv=_KIS_ENV_DV,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                afhr_flpr_yn="N",
                inqr_dvsn="02",
                unpr_dvsn="01",
                fund_sttl_icld_yn="N",
                fncg_amt_auto_rdpt_yn="N",
                prcs_dvsn="00",
            ), timeout=_KIS_BALANCE_TIMEOUT)
            ka.smart_sleep()

            positions: list = []
            summary: dict = {}
            if isinstance(result, tuple):
                if len(result) > 0 and result[0] is not None and not result[0].empty:
                    positions = result[0].to_dict(orient="records")
                if len(result) > 1 and result[1] is not None and not result[1].empty:
                    records = result[1].to_dict(orient="records")
                    summary = records[0] if records else {}
                # Detect token expiry: both DataFrames empty with no columns
                if (not positions and not summary and attempt == 0
                        and _is_empty_due_to_error(result[0] if isinstance(result, tuple) and len(result) > 0 else result)):
                    logger.info("KIS balance-full returned empty (possible token expiry), re-authenticating...")
                    _force_kis_reauth()
                    _ensure_kis_auth()
                    continue
            elif result is not None and not result.empty:
                positions = result.to_dict(orient="records")

            if positions or summary:
                _record_kis_success()
            return {"positions": positions, "summary": summary}
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            if attempt == 0 and "EGW" in str(exc):
                _force_kis_reauth()
                _ensure_kis_auth()
                continue
            logger.warning("KIS balance-full failed: %s", exc)
    return {"positions": [], "summary": {}}


@router.get(
    "/account/summary",
    summary="KIS 계좌 요약 (예수금, 총평가, 총손익)",
    dependencies=[Depends(RequireTrade())],
)
async def kis_account_summary():
    """inquire_balance의 summary row (예수금, 총평가금액, 총손익 등)."""
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings

    _ensure_kis_auth()

    for attempt in range(2):
        if _is_kis_circuit_open():
            break
        try:
            result = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_balance,
                env_dv=_KIS_ENV_DV,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                afhr_flpr_yn="N",
                inqr_dvsn="02",
                unpr_dvsn="01",
                fund_sttl_icld_yn="N",
                fncg_amt_auto_rdpt_yn="N",
                prcs_dvsn="00",
            ), timeout=_KIS_BALANCE_TIMEOUT)
            ka.smart_sleep()
            if isinstance(result, tuple) and len(result) > 1:
                summary_df = result[1]
                if summary_df is not None and not summary_df.empty:
                    _record_kis_success()
                    return summary_df.to_dict(orient="records")
                # Detect token expiry
                if attempt == 0 and _is_empty_due_to_error(summary_df):
                    logger.info("KIS summary returned empty (possible token expiry), re-authenticating...")
                    _force_kis_reauth()
                    _ensure_kis_auth()
                    continue
            _record_kis_success()
            return []
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            if attempt == 0 and "EGW" in str(exc):
                _force_kis_reauth()
                _ensure_kis_auth()
                continue
            logger.warning("KIS account summary failed: %s", exc)
    return []


@router.get(
    "/account/ccnl",
    summary="KIS 당일 체결내역",
    dependencies=[Depends(RequireTrade())],
)
async def kis_ccnl():
    """당일 주문 체결 내역 조회 (inquire_daily_ccld, 당일)."""
    import asyncio
    from datetime import datetime
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings

    _ensure_kis_auth()

    today = datetime.now().strftime("%Y%m%d")

    if not _is_kis_circuit_open():
        try:
            df1, df2 = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_daily_ccld,
                env_dv=_KIS_ENV_DV,
                pd_dv="inner",
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                inqr_strt_dt=today,
                inqr_end_dt=today,
                sll_buy_dvsn_cd="00",
                ccld_dvsn="00",
                inqr_dvsn="00",
                inqr_dvsn_3="00",
            ), timeout=_KIS_BALANCE_TIMEOUT)
            ka.smart_sleep()
            if df1 is not None and not df1.empty:
                _record_kis_success()
                return df1.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS ccnl failed: %s", exc)
    return []


@router.get(
    "/account/daily-ccld",
    summary="KIS 일별 주문체결 조회",
    dependencies=[Depends(RequireTrade())],
)
async def kis_daily_ccld():
    """최근 30일 주문 체결 내역 조회."""
    import asyncio
    from datetime import datetime, timedelta
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings

    _ensure_kis_auth()

    today = datetime.now()
    start = (today - timedelta(days=30)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")

    if not _is_kis_circuit_open():
        try:
            df1, df2 = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_daily_ccld,
                env_dv=_KIS_ENV_DV,
                pd_dv="inner",
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                inqr_strt_dt=start,
                inqr_end_dt=end,
                sll_buy_dvsn_cd="00",
                ccld_dvsn="00",
                inqr_dvsn="00",
                inqr_dvsn_3="00",
            ), timeout=_KIS_BALANCE_TIMEOUT)  # longer timeout for paginated query
            ka.smart_sleep()
            if df1 is not None and not df1.empty:
                _record_kis_success()
                return df1.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS daily-ccld failed: %s", exc)
    return []


@router.get(
    "/account/orderable/{symbol}",
    summary="KIS 매수가능수량",
    dependencies=[Depends(RequireTrade())],
)
async def kis_orderable(symbol: str, price: int = Query(0)):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_psbl_order,
                env_dv=_KIS_ENV_DV,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                pdno=symbol,
                ord_unpr=str(price),
                ord_dvsn="01",
                cma_evlu_amt_icld_yn="N",
                ovrs_icld_yn="N",
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS orderable failed for %s: %s", symbol, exc)
    return {}


@router.get(
    "/account/sellable/{symbol}",
    summary="KIS 매도가능수량",
    dependencies=[Depends(RequireTrade())],
)
async def kis_sellable(symbol: str):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    from shared.core.config import settings

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_psbl_sell,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                pdno=symbol,
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS sellable failed for %s: %s", symbol, exc)
    return {}


@router.get(
    "/account/period-profit",
    summary="KIS 기간손익",
    dependencies=[Depends(RequireTrade())],
)
async def kis_period_profit(
    start_date: str = Query("", description="YYYYMMDD"),
    end_date: str = Query("", description="YYYYMMDD"),
):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(dsf.inquire_period_profit, stdt=start_date, eddt=end_date), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS period profit failed: %s", exc)
    return []


# ======================================================================
# Index
# ======================================================================

@router.get(
    "/index/{index_code}",
    summary="KIS 지수 현재가",
    dependencies=[Depends(RequireRead())],
)
async def kis_index_price(index_code: str = "0001"):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_index_price,
                fid_cond_mrkt_div_code="U",
                fid_input_iscd=index_code,
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS index price failed for %s: %s", index_code, exc)
    return {}


@router.get(
    "/index/{index_code}/daily",
    summary="KIS 지수 일별 시세",
    dependencies=[Depends(RequireRead())],
)
async def kis_index_daily_price(index_code: str = "0001"):
    import asyncio
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    _ensure_kis_auth()

    if not _is_kis_circuit_open():
        try:
            df = await asyncio.wait_for(asyncio.to_thread(
                dsf.inquire_index_daily_price,
                fid_cond_mrkt_div_code="U",
                fid_input_iscd=index_code,
                fid_input_date_1="",
                fid_input_date_2="",
                fid_period_div_code="D",
            ), timeout=_KIS_TIMEOUT)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except (Exception, asyncio.TimeoutError) as exc:
            _record_kis_failure()
            logger.warning("KIS index daily price failed for %s: %s", index_code, exc)
    return []


# ======================================================================
# Overseas Stock
# ======================================================================

@router.get(
    "/overseas/quote/{exchange}/{symbol}",
    summary="KIS 해외주식 현재가",
    dependencies=[Depends(RequireRead())],
)
async def kis_overseas_quote(exchange: str, symbol: str):
    from shared.clients.kis.endpoints.overseas import OverseasStockEndpoints
    result = await OverseasStockEndpoints.get_price(exchange, symbol)
    if result:
        return result
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No data for {exchange}:{symbol}")


@router.get(
    "/overseas/daily/{exchange}/{symbol}",
    summary="KIS 해외주식 일별 시세",
    dependencies=[Depends(RequireRead())],
)
async def kis_overseas_daily(exchange: str, symbol: str):
    from shared.clients.kis.endpoints.overseas import OverseasStockEndpoints
    return await OverseasStockEndpoints.get_daily_price(exchange, symbol)


@router.get(
    "/overseas/balance",
    summary="KIS 해외주식 잔고",
    dependencies=[Depends(RequireTrade())],
)
async def kis_overseas_balance():
    from shared.clients.kis.endpoints.overseas import OverseasStockEndpoints
    return await OverseasStockEndpoints.get_balance()


# ======================================================================
# Bond
# ======================================================================

@router.get(
    "/bond/{bond_code}",
    summary="KIS 채권 현재가",
    dependencies=[Depends(RequireRead())],
)
async def kis_bond_price(bond_code: str):
    from shared.clients.kis.endpoints.bond import BondEndpoints
    result = await BondEndpoints.get_price(bond_code)
    if result:
        return result
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No data for bond {bond_code}")


@router.get(
    "/bond/{bond_code}/daily",
    summary="KIS 채권 일별 시세",
    dependencies=[Depends(RequireRead())],
)
async def kis_bond_daily(bond_code: str):
    from shared.clients.kis.endpoints.bond import BondEndpoints
    return await BondEndpoints.get_daily_price(bond_code)


@router.get(
    "/bond/search",
    summary="KIS 채권 검색",
    dependencies=[Depends(RequireRead())],
)
async def kis_bond_search(keyword: str = Query("")):
    from shared.clients.kis.endpoints.bond import BondEndpoints
    return await BondEndpoints.search(keyword)


# ======================================================================
# Futures / Options
# ======================================================================

@router.get(
    "/futures/{symbol}",
    summary="KIS 선물/옵션 현재가",
    dependencies=[Depends(RequireRead())],
)
async def kis_futures_price(symbol: str):
    from shared.clients.kis.endpoints.futures_options import DomesticFuturesEndpoints
    result = await DomesticFuturesEndpoints.get_price(symbol)
    if result:
        return result
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No data for {symbol}")


@router.get(
    "/futures/{symbol}/daily",
    summary="KIS 선물/옵션 일별 시세",
    dependencies=[Depends(RequireRead())],
)
async def kis_futures_daily(symbol: str):
    from shared.clients.kis.endpoints.futures_options import DomesticFuturesEndpoints
    return await DomesticFuturesEndpoints.get_daily_price(symbol)


# ======================================================================
# ELW
# ======================================================================

@router.get(
    "/elw/{symbol}",
    summary="KIS ELW 현재가",
    dependencies=[Depends(RequireRead())],
)
async def kis_elw_price(symbol: str):
    from shared.clients.kis.endpoints.elw_etf import ELWEndpoints
    result = await ELWEndpoints.get_price(symbol)
    if result:
        return result
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No data for ELW {symbol}")


@router.get(
    "/elw/{symbol}/greeks",
    summary="KIS ELW 그리스 지표",
    dependencies=[Depends(RequireRead())],
)
async def kis_elw_greeks(symbol: str):
    from shared.clients.kis.endpoints.elw_etf import ELWEndpoints
    result = await ELWEndpoints.get_greeks(symbol)
    if result:
        return result
    return {}


# ======================================================================
# ETF / ETN
# ======================================================================

@router.get(
    "/etf/{symbol}",
    summary="KIS ETF/ETN 현재가",
    dependencies=[Depends(RequireRead())],
)
async def kis_etf_price(symbol: str):
    from shared.clients.kis.endpoints.elw_etf import ETFETNEndpoints
    result = await ETFETNEndpoints.get_price(symbol)
    if result:
        return result
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No data for ETF {symbol}")


@router.get(
    "/etf/{symbol}/nav",
    summary="KIS ETF/ETN NAV",
    dependencies=[Depends(RequireRead())],
)
async def kis_etf_nav(symbol: str):
    from shared.clients.kis.endpoints.elw_etf import ETFETNEndpoints
    result = await ETFETNEndpoints.get_nav(symbol)
    if result:
        return result
    return {}


@router.get(
    "/etf/{symbol}/components",
    summary="KIS ETF 구성종목",
    dependencies=[Depends(RequireRead())],
)
async def kis_etf_components(symbol: str):
    from shared.clients.kis.endpoints.elw_etf import ETFETNEndpoints
    return await ETFETNEndpoints.get_component_stocks(symbol)


# ─── WebSocket Types ────────────────────────────────────────────────────
@router.get(
    "/ws-types",
    summary="KIS WebSocket 구독 유형 전체 목록",
    dependencies=[Depends(RequireRead())],
)
async def kis_ws_types(category: str | None = None):
    """
    사용 가능한 KIS WebSocket 실시간 구독 유형을 반환합니다.

    - **category** (optional): 특정 카테고리만 필터 (domestic_stock, overseas_stock, domestic_futureoption, overseas_futureoption, elw, etf, bond)
    """
    from shared.clients.kis.ws_registry import WS_REGISTRY, get_all_ws_types

    if category:
        entries = WS_REGISTRY.get(category)
        if entries is None:
            return {"error": f"Unknown category: {category}", "available": list(WS_REGISTRY.keys())}
        return {
            "category": category,
            "count": len(entries),
            "types": [
                {"name": name, "description": info["description"], "tr_id": info["tr_id"]}
                for name, info in entries.items()
            ],
        }
    all_types = get_all_ws_types()
    return {"total": len(all_types), "categories": list(WS_REGISTRY.keys()), "types": all_types}
