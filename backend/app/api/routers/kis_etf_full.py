"""
KIS ETF/ETN API — Full Endpoints
All 5 functions from etfetn_functions.py
"""
from __future__ import annotations

import asyncio
from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead

logger = get_logger(__name__)

router = APIRouter(prefix="/kis/etf", tags=["KIS ETF/ETN"])


async def _call(func, **kw):
    from shared.clients.kis.functions import kis_auth as ka
    df = await asyncio.to_thread(func, **kw)
    ka.smart_sleep()
    if df is not None and not getattr(df, "empty", True):
        return df.to_dict(orient="records")
    return []


async def _call_one(func, **kw):
    rows = await _call(func, **kw)
    return rows[0] if rows else {}


async def _call_tuple(func, **kw):
    from shared.clients.kis.functions import kis_auth as ka
    result = await asyncio.to_thread(func, **kw)
    ka.smart_sleep()
    if isinstance(result, tuple):
        parts = []
        for df in result:
            if df is not None and not df.empty:
                parts.append(df.to_dict(orient="records"))
            else:
                parts.append([])
        return {"output1": parts[0] if len(parts) > 0 else [], "output2": parts[1] if len(parts) > 1 else []}
    return {"output1": [], "output2": []}


# ======================================================================
# 1. inquire_component_stock_price — ETF 구성종목시세 [국내주식-073]
# ======================================================================
@router.get("/{symbol}/component-stocks", summary="ETF 구성종목시세", dependencies=[Depends(RequireRead())])
async def etf_component_stocks(
    symbol: str,
    market: str = Query("J"),
    scr_code: str = Query("11216"),
):
    from shared.clients.kis.functions import etfetn_functions as ef
    return await _call_tuple(ef.inquire_component_stock_price, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_cond_scr_div_code=scr_code)


# ======================================================================
# 2. inquire_price — ETF/ETN 현재가 [국내주식-068]
# ======================================================================
@router.get("/{symbol}/price", summary="ETF/ETN 현재가", dependencies=[Depends(RequireRead())])
async def etf_price(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import etfetn_functions as ef
    return await _call_one(ef.inquire_price, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 3. nav_comparison_daily_trend — NAV 비교추이(일) [국내주식-071]
# ======================================================================
@router.get("/{symbol}/nav-daily", summary="NAV 비교추이(일별)", dependencies=[Depends(RequireRead())])
async def etf_nav_daily(
    symbol: str,
    start: str = Query(..., description="조회시작일 YYYYMMDD"),
    end: str = Query(..., description="조회종료일 YYYYMMDD"),
    market: str = Query("J"),
):
    from shared.clients.kis.functions import etfetn_functions as ef
    return await _call(ef.nav_comparison_daily_trend, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_input_date_1=start, fid_input_date_2=end)


# ======================================================================
# 4. nav_comparison_time_trend — NAV 비교추이(분) [국내주식-070]
# ======================================================================
@router.get("/{symbol}/nav-time", summary="NAV 비교추이(분별)", dependencies=[Depends(RequireRead())])
async def etf_nav_time(
    symbol: str,
    interval: str = Query("60", description="60/180/300/600/1800/3600/7200"),
    market: str = Query("E"),
):
    from shared.clients.kis.functions import etfetn_functions as ef
    return await _call(ef.nav_comparison_time_trend, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_hour_cls_code=interval)


# ======================================================================
# 5. nav_comparison_trend — NAV 비교추이(종목) [국내주식-069]
# ======================================================================
@router.get("/{symbol}/nav-trend", summary="NAV 비교추이(종목)", dependencies=[Depends(RequireRead())])
async def etf_nav_trend(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import etfetn_functions as ef
    return await _call_tuple(ef.nav_comparison_trend, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)
