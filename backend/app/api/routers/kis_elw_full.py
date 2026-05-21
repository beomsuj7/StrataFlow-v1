"""
KIS ELW API — Full Endpoints
All 21 functions from elw_functions.py
"""
from __future__ import annotations

import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead

logger = get_logger(__name__)

router = APIRouter(prefix="/kis/elw", tags=["KIS ELW"])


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
    """Handle functions returning Tuple[DataFrame, DataFrame]"""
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
# 1. compare_stocks — ELW 비교대상종목조회 [국내주식-183]
# ======================================================================
@router.get("/{symbol}/compare-stocks", summary="ELW 비교대상종목조회", dependencies=[Depends(RequireRead())])
async def elw_compare_stocks(
    symbol: str,
    scr_code: str = Query("11517"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.compare_stocks, fid_cond_scr_div_code=scr_code, fid_input_iscd=symbol)


# ======================================================================
# 2. cond_search — ELW 조건검색 [국내주식-166]
# ======================================================================
@router.get("/cond-search", summary="ELW 조건검색", dependencies=[Depends(RequireRead())])
async def elw_cond_search(
    market: str = Query("W"),
    scr_code: str = Query("20281"),
    sort: str = Query("0"),
    cnt1: str = Query(""),
    sort2: Optional[str] = Query(""),
    cnt2: Optional[str] = Query(""),
    sort3: Optional[str] = Query(""),
    cnt3: Optional[str] = Query(""),
    target_cls: Optional[str] = Query(""),
    symbol: Optional[str] = Query(""),
    udrl_symbol: Optional[str] = Query(""),
    mrkt_cls: Optional[str] = Query(""),
    date1: Optional[str] = Query(""),
    date2: Optional[str] = Query(""),
    symbol2: Optional[str] = Query(""),
    etc_cls: Optional[str] = Query(""),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.cond_search,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_rank_sort_cls_code=sort, fid_input_cnt_1=cnt1,
        fid_rank_sort_cls_code_2=sort2, fid_input_cnt_2=cnt2,
        fid_rank_sort_cls_code_3=sort3, fid_input_cnt_3=cnt3,
        fid_trgt_cls_code=target_cls, fid_input_iscd=symbol,
        fid_unas_input_iscd=udrl_symbol, fid_mrkt_cls_code=mrkt_cls,
        fid_input_date_1=date1, fid_input_date_2=date2,
        fid_input_iscd_2=symbol2, fid_etc_cls_code=etc_cls,
    )


# ======================================================================
# 3. expiration_stocks — ELW 만기종목 [국내주식-184]
# ======================================================================
@router.get("/expiration-stocks", summary="ELW 만기예정/만기종목", dependencies=[Depends(RequireRead())])
async def elw_expiration_stocks(
    market: str = Query("W"),
    scr_code: str = Query("11547"),
    date1: str = Query(""),
    date2: str = Query(""),
    div_cls: str = Query("2"),
    etc_cls: str = Query(""),
    udrl_symbol: str = Query("000000"),
    issuer: str = Query("00000"),
    settle_cls: str = Query("0"),
    option1: str = Query(""),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.expiration_stocks,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_input_date_1=date1, fid_input_date_2=date2,
        fid_div_cls_code=div_cls, fid_etc_cls_code=etc_cls,
        fid_unas_input_iscd=udrl_symbol, fid_input_iscd_2=issuer,
        fid_blng_cls_code=settle_cls, fid_input_option_1=option1,
    )


# ======================================================================
# 4. indicator — ELW 지표순위 [국내주식-169]
# ======================================================================
@router.get("/indicator-rank", summary="ELW 지표순위", dependencies=[Depends(RequireRead())])
async def elw_indicator(
    market: str = Query("W"),
    scr_code: str = Query("20285"),
    udrl_symbol: str = Query("000000"),
    issuer: str = Query("00000"),
    call_put: str = Query("0"),
    price1: str = Query("0"),
    price2: str = Query("100000"),
    vol1: str = Query("0"),
    vol2: str = Query("1000000"),
    sort: str = Query("0"),
    settle_cls: str = Query("0"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.indicator,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_unas_input_iscd=udrl_symbol, fid_input_iscd=issuer,
        fid_div_cls_code=call_put, fid_input_price_1=price1,
        fid_input_price_2=price2, fid_input_vol_1=vol1,
        fid_input_vol_2=vol2, fid_rank_sort_cls_code=sort,
        fid_blng_cls_code=settle_cls,
    )


# ======================================================================
# 5. indicator_trend_ccnl — ELW 투자지표추이(체결) [국내주식-172]
# ======================================================================
@router.get("/{symbol}/indicator-trend/ccnl", summary="ELW 투자지표추이(체결)", dependencies=[Depends(RequireRead())])
async def elw_indicator_trend_ccnl(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.indicator_trend_ccnl, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 6. indicator_trend_daily — ELW 투자지표추이(일별) [국내주식-173]
# ======================================================================
@router.get("/{symbol}/indicator-trend/daily", summary="ELW 투자지표추이(일별)", dependencies=[Depends(RequireRead())])
async def elw_indicator_trend_daily(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.indicator_trend_daily, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 7. indicator_trend_minute — ELW 투자지표추이(분별) [국내주식-174]
# ======================================================================
@router.get("/{symbol}/indicator-trend/minute", summary="ELW 투자지표추이(분별)", dependencies=[Depends(RequireRead())])
async def elw_indicator_trend_minute(
    symbol: str,
    market: str = Query("W"),
    interval: str = Query("60", description="60/180/300/600/1800/3600"),
    include_past: str = Query("N"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.indicator_trend_minute,
        fid_cond_mrkt_div_code=market, fid_input_iscd=symbol,
        fid_hour_cls_code=interval, fid_pw_data_incu_yn=include_past,
    )


# ======================================================================
# 8. lp_trade_trend — ELW LP매매추이 [국내주식-182]
# ======================================================================
@router.get("/{symbol}/lp-trade-trend", summary="ELW LP매매추이", dependencies=[Depends(RequireRead())])
async def elw_lp_trade_trend(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call_tuple(ef.lp_trade_trend, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 9. newly_listed — ELW 신규상장종목 [국내주식-181]
# ======================================================================
@router.get("/newly-listed", summary="ELW 신규상장종목", dependencies=[Depends(RequireRead())])
async def elw_newly_listed(
    market: str = Query("W"),
    scr_code: str = Query("11548"),
    call_put: str = Query("02"),
    udrl_symbol: str = Query("000000"),
    issuer: str = Query("00000"),
    date: str = Query(""),
    settle_cls: str = Query("0"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.newly_listed,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_div_cls_code=call_put, fid_unas_input_iscd=udrl_symbol,
        fid_input_iscd_2=issuer, fid_input_date_1=date,
        fid_blng_cls_code=settle_cls,
    )


# ======================================================================
# 10. quick_change — ELW 당일급변종목 [국내주식-171]
# ======================================================================
@router.get("/quick-change", summary="ELW 당일급변종목", dependencies=[Depends(RequireRead())])
async def elw_quick_change(
    market: str = Query("W"),
    scr_code: str = Query("20287"),
    udrl_symbol: str = Query("000000"),
    issuer: str = Query("00000"),
    mrkt_cls: str = Query("A"),
    price1: str = Query("0"),
    price2: str = Query("100000"),
    vol1: str = Query("0"),
    vol2: str = Query("1000000"),
    hour_cls: str = Query("0"),
    hour1: str = Query(""),
    hour2: str = Query(""),
    sort: str = Query("0"),
    settle_cls: str = Query("0"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.quick_change,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_unas_input_iscd=udrl_symbol, fid_input_iscd=issuer,
        fid_mrkt_cls_code=mrkt_cls, fid_input_price_1=price1,
        fid_input_price_2=price2, fid_input_vol_1=vol1,
        fid_input_vol_2=vol2, fid_hour_cls_code=hour_cls,
        fid_input_hour_1=hour1, fid_input_hour_2=hour2,
        fid_rank_sort_cls_code=sort, fid_blng_cls_code=settle_cls,
    )


# ======================================================================
# 11. sensitivity — ELW 민감도 순위 [국내주식-170]
# ======================================================================
@router.get("/sensitivity-rank", summary="ELW 민감도순위", dependencies=[Depends(RequireRead())])
async def elw_sensitivity(
    market: str = Query("W"),
    scr_code: str = Query("20285"),
    udrl_symbol: str = Query("000000"),
    issuer: str = Query("00000"),
    call_put: str = Query("0"),
    price1: str = Query("0"),
    price2: str = Query("100000"),
    vol1: str = Query("0"),
    vol2: str = Query("1000000"),
    sort: str = Query("0"),
    remain_days: str = Query(""),
    date: str = Query(""),
    settle_cls: str = Query("0"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.sensitivity,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_unas_input_iscd=udrl_symbol, fid_input_iscd=issuer,
        fid_div_cls_code=call_put, fid_input_price_1=price1,
        fid_input_price_2=price2, fid_input_vol_1=vol1,
        fid_input_vol_2=vol2, fid_rank_sort_cls_code=sort,
        fid_input_rmnn_dynu_1=remain_days, fid_input_date_1=date,
        fid_blng_cls_code=settle_cls,
    )


# ======================================================================
# 12. sensitivity_trend_ccnl — ELW 민감도 추이(체결) [국내주식-175]
# ======================================================================
@router.get("/{symbol}/sensitivity-trend/ccnl", summary="ELW 민감도추이(체결)", dependencies=[Depends(RequireRead())])
async def elw_sensitivity_trend_ccnl(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.sensitivity_trend_ccnl, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 13. sensitivity_trend_daily — ELW 민감도 추이(일별) [국내주식-176]
# ======================================================================
@router.get("/{symbol}/sensitivity-trend/daily", summary="ELW 민감도추이(일별)", dependencies=[Depends(RequireRead())])
async def elw_sensitivity_trend_daily(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.sensitivity_trend_daily, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 14. udrl_asset_list — ELW 기초자산 목록조회 [국내주식-185]
# ======================================================================
@router.get("/udrl-asset-list", summary="ELW 기초자산 목록조회", dependencies=[Depends(RequireRead())])
async def elw_udrl_asset_list(
    scr_code: str = Query("11541"),
    sort: str = Query("0"),
    issuer: str = Query("00000"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.udrl_asset_list, fid_cond_scr_div_code=scr_code, fid_rank_sort_cls_code=sort, fid_input_iscd=issuer)


# ======================================================================
# 15. udrl_asset_price — ELW 기초자산별 종목시세 [국내주식-186]
# ======================================================================
@router.get("/udrl-asset-price", summary="ELW 기초자산별 종목시세", dependencies=[Depends(RequireRead())])
async def elw_udrl_asset_price(
    udrl_symbol: str = Query(..., description="기초자산 종목코드 (예: 005930)"),
    market: str = Query("W"),
    scr_code: str = Query("11541"),
    mrkt_cls: str = Query("A"),
    issuer: str = Query("00000"),
    vol_cnt: str = Query("1000"),
    excl_cls: str = Query("0"),
    price1: str = Query("0"),
    price2: str = Query("100000"),
    vol1: str = Query("0"),
    vol2: str = Query("1000000"),
    remain1: str = Query("0"),
    remain2: str = Query("365"),
    option: str = Query("0"),
    opt1: str = Query(""),
    opt2: str = Query(""),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.udrl_asset_price,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_mrkt_cls_code=mrkt_cls, fid_input_iscd=issuer,
        fid_unas_input_iscd=udrl_symbol, fid_vol_cnt=vol_cnt,
        fid_trgt_exls_cls_code=excl_cls, fid_input_price_1=price1,
        fid_input_price_2=price2, fid_input_vol_1=vol1,
        fid_input_vol_2=vol2, fid_input_rmnn_dynu_1=remain1,
        fid_input_rmnn_dynu_2=remain2, fid_option=option,
        fid_input_option_1=opt1, fid_input_option_2=opt2,
    )


# ======================================================================
# 16. updown_rate — ELW 상승률순위 [국내주식-167]
# ======================================================================
@router.get("/updown-rate", summary="ELW 상승률순위", dependencies=[Depends(RequireRead())])
async def elw_updown_rate(
    market: str = Query("W"),
    scr_code: str = Query("20277"),
    udrl_symbol: str = Query("000000"),
    issuer: str = Query("00000"),
    remain_cls: str = Query("0"),
    call_put: str = Query("0"),
    price1: str = Query(""),
    price2: str = Query(""),
    vol1: str = Query(""),
    vol2: str = Query(""),
    date1: str = Query(""),
    sort: str = Query("0"),
    settle_cls: str = Query("0"),
    date2: str = Query(""),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.updown_rate,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_unas_input_iscd=udrl_symbol, fid_input_iscd=issuer,
        fid_input_rmnn_dynu_1=remain_cls, fid_div_cls_code=call_put,
        fid_input_price_1=price1, fid_input_price_2=price2,
        fid_input_vol_1=vol1, fid_input_vol_2=vol2,
        fid_input_date_1=date1, fid_rank_sort_cls_code=sort,
        fid_blng_cls_code=settle_cls, fid_input_date_2=date2,
    )


# ======================================================================
# 17. volatility_trend_ccnl — ELW 변동성추이(체결) [국내주식-177]
# ======================================================================
@router.get("/{symbol}/volatility-trend/ccnl", summary="ELW 변동성추이(체결)", dependencies=[Depends(RequireRead())])
async def elw_volatility_trend_ccnl(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.volatility_trend_ccnl, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 18. volatility_trend_daily — ELW 변동성추이(일별) [국내주식-178]
# ======================================================================
@router.get("/{symbol}/volatility-trend/daily", summary="ELW 변동성추이(일별)", dependencies=[Depends(RequireRead())])
async def elw_volatility_trend_daily(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.volatility_trend_daily, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 19. volatility_trend_minute — ELW 변동성추이(분별) [국내주식-179]
# ======================================================================
@router.get("/{symbol}/volatility-trend/minute", summary="ELW 변동성추이(분별)", dependencies=[Depends(RequireRead())])
async def elw_volatility_trend_minute(
    symbol: str,
    market: str = Query("W"),
    interval: str = Query("60", description="60/180/300/600/1800/3600"),
    include_past: str = Query("N"),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.volatility_trend_minute,
        fid_cond_mrkt_div_code=market, fid_input_iscd=symbol,
        fid_hour_cls_code=interval, fid_pw_data_incu_yn=include_past,
    )


# ======================================================================
# 20. volatility_trend_tick — ELW 변동성추이(틱) [국내주식-180]
# ======================================================================
@router.get("/{symbol}/volatility-trend/tick", summary="ELW 변동성추이(틱)", dependencies=[Depends(RequireRead())])
async def elw_volatility_trend_tick(symbol: str, market: str = Query("W")):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(ef.volatility_trend_tick, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# 21. volume_rank — ELW 거래량순위 [국내주식-168]
# ======================================================================
@router.get("/volume-rank", summary="ELW 거래량순위", dependencies=[Depends(RequireRead())])
async def elw_volume_rank(
    market: str = Query("W"),
    scr_code: str = Query("20278"),
    udrl_symbol: str = Query("000000"),
    issuer: str = Query("00000"),
    remain_cls: str = Query(""),
    call_put: str = Query("0"),
    price1: str = Query("0"),
    price2: str = Query("100000"),
    vol1: str = Query("0"),
    vol2: str = Query("1000000"),
    date1: str = Query(""),
    sort: str = Query("0"),
    settle_cls: str = Query("0"),
    lp_issuer: str = Query("0000"),
    date2: str = Query(""),
):
    from shared.clients.kis.functions import elw_functions as ef
    return await _call(
        ef.volume_rank,
        fid_cond_mrkt_div_code=market, fid_cond_scr_div_code=scr_code,
        fid_unas_input_iscd=udrl_symbol, fid_input_iscd=issuer,
        fid_input_rmnn_dynu_1=remain_cls, fid_div_cls_code=call_put,
        fid_input_price_1=price1, fid_input_price_2=price2,
        fid_input_vol_1=vol1, fid_input_vol_2=vol2,
        fid_input_date_1=date1, fid_rank_sort_cls_code=sort,
        fid_blng_cls_code=settle_cls, fid_input_iscd_2=lp_issuer,
        fid_input_date_2=date2,
    )
