"""
KIS Domestic Stock API — Extended Endpoints
All functions from domestic_stock_functions.py NOT already in kis.py
"""
from __future__ import annotations

import asyncio
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from shared.core.config import settings as _settings
from shared.core.resilience.kis_response_cache import (
    cached_kis_call,
    cached_kis_call_one,
    TTL_REALTIME,
    TTL_INTRADAY,
    TTL_STANDARD,
    TTL_FINANCIAL,
    TTL_STATIC,
)
from app.infrastructure.security import RequireRead, RequireTrade

logger = get_logger(__name__)

router = APIRouter(prefix="/kis", tags=["KIS Domestic Extra"])

_ENV_DV = _settings.kis_env_dv


async def _call(func, cache_ttl: int = TTL_STANDARD, **kw):
    return await cached_kis_call(func, cache_ttl=cache_ttl, **kw)


async def _call_one(func, cache_ttl: int = TTL_STANDARD, **kw):
    return await cached_kis_call_one(func, cache_ttl=cache_ttl, **kw)


# ======================================================================
# Quote / Price (추가)
# ======================================================================

@router.get("/quote-v2/{symbol}", summary="종목 현재가 v2", dependencies=[Depends(RequireRead())])
async def kis_price_v2(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call_one(dsf.inquire_price_2, cache_ttl=TTL_REALTIME, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


@router.get("/quote-balance/{symbol}", summary="호가 잔량", dependencies=[Depends(RequireRead())])
async def kis_quote_balance(symbol: str, vol_cnt: str = Query("", description="거래량 하한")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(
        dsf.quote_balance,
        fid_vol_cnt=vol_cnt,
        fid_cond_mrkt_div_code="J",
        fid_cond_scr_div_code="20172",
        fid_input_iscd="0000",
        fid_rank_sort_cls_code="0",
        fid_div_cls_code="0",
        fid_trgt_cls_code="0",
        fid_trgt_exls_cls_code="0",
        fid_input_price_1="",
        fid_input_price_2="",
    )


@router.get("/volume-power/{symbol}", summary="체결강도", dependencies=[Depends(RequireRead())])
async def kis_volume_power(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(
        dsf.volume_power,
        fid_trgt_exls_cls_code="0",
        fid_cond_mrkt_div_code=market,
        fid_cond_scr_div_code="20168",
        fid_input_iscd="0000",
        fid_div_cls_code="0",
        fid_input_price_1="",
        fid_input_price_2="",
        fid_vol_cnt="",
        fid_trgt_cls_code="0",
    )


@router.get("/daily-chart/{symbol}", summary="일별 차트", dependencies=[Depends(RequireRead())])
async def kis_daily_itemchart(
    symbol: str,
    market: str = Query("J"),
    period: str = Query("D", description="D=일, W=주, M=월, Y=년"),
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

    for _ in range(100):  # Max 100 pages * 100 records = 10,000 candles
        _, df = await asyncio.to_thread(
            dsf.inquire_daily_itemchartprice,
            env_dv=_ENV_DV,
            fid_cond_mrkt_div_code=market,
            fid_input_iscd=symbol,
            fid_input_date_1=start_date,
            fid_input_date_2=current_end,
            fid_period_div_code=period,
            fid_org_adj_prc="0",
        )
        ka.smart_sleep()

        if df is None or df.empty:
            break

        records = df.to_dict(orient="records")
        all_records.extend(records)

        # Find the earliest date in this batch to continue backward
        date_col = next((c for c in df.columns if "date" in c.lower() or c == "stck_bsop_date"), None)
        if date_col is None:
            break
        earliest = df[date_col].min()
        if not earliest or earliest <= start_date:
            break
        # Shift end date to one day before earliest
        try:
            dt = datetime.strptime(str(earliest), "%Y%m%d")
            current_end = (dt - timedelta(days=1)).strftime("%Y%m%d")
        except ValueError:
            break
        if current_end < start_date:
            break

    return all_records


@router.get("/time-dailychart/{symbol}", summary="분봉 일별 차트", dependencies=[Depends(RequireRead())])
async def kis_time_daily(symbol: str, market: str = Query("J"), hour: str = Query("130000", description="입력시간 HHMMSS"), date: str = Query("", description="입력날짜 YYYYMMDD")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime
    if not date:
        date = datetime.now().strftime("%Y%m%d")
    return await _call(dsf.inquire_time_dailychartprice, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_input_hour_1=hour, fid_input_date_1=date)


@router.get("/conclusion-time/{symbol}", summary="시간별 체결", dependencies=[Depends(RequireRead())])
async def kis_time_itemconclusion(symbol: str, hour: str = Query("", description="조회 시간 (HHMMSS, 빈값=전체)")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(
        dsf.inquire_time_itemconclusion,
        env_dv=_ENV_DV,
        fid_cond_mrkt_div_code="J",
        fid_input_iscd=symbol,
        fid_input_hour_1=hour or "000000",
    )


@router.get("/daily-trade-volume/{symbol}", summary="일별 거래량 상세", dependencies=[Depends(RequireRead())])
async def kis_daily_trade_vol(symbol: str, market: str = Query("J"), period: str = Query("D", description="D=일,W=주,M=월")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_daily_trade_volume, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_period_div_code=period)


@router.get("/elw-price/{symbol}", summary="ELW 현재가 (국내주식)", dependencies=[Depends(RequireRead())])
async def kis_elw_price_domestic(symbol: str):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call_one(dsf.inquire_elw_price, fid_cond_mrkt_div_code="W", fid_input_iscd=symbol)


@router.get("/search-stock", summary="종목 검색", dependencies=[Depends(RequireRead())])
async def kis_search_stock(product_type: str = Query("300", description="상품유형코드"), pdno: str = Query("", description="종목코드")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.search_stock_info, cache_ttl=TTL_STATIC, prdt_type_cd=product_type, pdno=pdno)


# ======================================================================
# Overtime (시간외)
# ======================================================================

@router.get("/overtime-price/{symbol}", summary="시간외 현재가", dependencies=[Depends(RequireRead())])
async def kis_overtime_price(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call_one(dsf.inquire_overtime_price, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


@router.get("/overtime-asking/{symbol}", summary="시간외 호가", dependencies=[Depends(RequireRead())])
async def kis_overtime_asking(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call_one(dsf.inquire_overtime_asking_price, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


@router.get("/overtime-volume", summary="시간외 거래량 순위", dependencies=[Depends(RequireRead())])
async def kis_overtime_vol(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.overtime_volume, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20176", fid_rank_sort_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="")


@router.get("/overtime-conclusion/{symbol}", summary="시간외 체결", dependencies=[Depends(RequireRead())])
async def kis_overtime_conclusion(symbol: str, hour_cls: str = Query("0", description="시간구분코드")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_time_overtimeconclusion, env_dv=_ENV_DV, fid_cond_mrkt_div_code="J", fid_input_iscd=symbol, fid_hour_cls_code=hour_cls)


@router.get("/overtime-fluctuation", summary="시간외 등락률", dependencies=[Depends(RequireRead())])
async def kis_overtime_fluct(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.overtime_fluctuation, fid_cond_mrkt_div_code=market, fid_mrkt_cls_code="00", fid_cond_scr_div_code="20176", fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="")


@router.get("/overtime-exp-fluct", summary="시간외 예상체결 등락", dependencies=[Depends(RequireRead())])
async def kis_overtime_exp_fluct(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.overtime_exp_trans_fluct, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20176", fid_rank_sort_cls_code="0", fid_div_cls_code="0", fid_input_iscd="0000")


@router.get("/after-hour-balance", summary="시간외 잔량 순위", dependencies=[Depends(RequireRead())])
async def kis_after_hour_balance(sort: str = Query("1", description="1:장전,2:장후,3:매도,4:매수"), market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.after_hour_balance, fid_input_price_1="", fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20176", fid_rank_sort_cls_code=sort, fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_2="")


# ======================================================================
# Ranking / 순위 (추가)
# ======================================================================

@router.get("/ranking/fluctuation-detail", summary="등락률 상세", dependencies=[Depends(RequireRead())])
async def kis_fluctuation_detail(market: str = Query("J"), sort: str = Query("0")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.fluctuation, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20170", fid_rank_sort_cls_code=sort, fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="", fid_input_cnt_1="0", fid_prc_cls_code="0", fid_rsfl_rate1="", fid_rsfl_rate2="")


@router.get("/ranking/volume-surge", summary="거래량 급증순위", dependencies=[Depends(RequireRead())])
async def kis_volume_surge(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.volume_rank, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20171", fid_input_iscd="0000", fid_div_cls_code="0", fid_blng_cls_code="0", fid_trgt_cls_code="0", fid_trgt_exls_cls_code="0", fid_input_price_1="", fid_input_price_2="", fid_vol_cnt="", fid_input_date_1="")


@router.get("/ranking/new-highlow", summary="신고저가", dependencies=[Depends(RequireRead())])
async def kis_new_highlow(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.near_new_highlow, fid_aply_rang_vol="0", fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20187", fid_div_cls_code="0", fid_input_cnt_1="0", fid_input_cnt_2="100", fid_prc_cls_code="0", fid_input_iscd="0000", fid_trgt_cls_code="0", fid_trgt_exls_cls_code="0", fid_aply_rang_prc_1="0", fid_aply_rang_prc_2="1000000")


@router.get("/ranking/bulk-trans", summary="대량체결건수", dependencies=[Depends(RequireRead())])
async def kis_bulk_trans(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.bulk_trans_num, fid_aply_rang_prc_2="", fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20176", fid_input_iscd="0000", fid_rank_sort_cls_code="0", fid_div_cls_code="0", fid_input_price_1="", fid_aply_rang_prc_1="", fid_input_iscd_2="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="")


@router.get("/ranking/capture-uplow", summary="상하한가 포착", dependencies=[Depends(RequireRead())])
async def kis_capture_uplow(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.capture_uplowprice, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20174", fid_prc_cls_code="0", fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="")


@router.get("/ranking/trade-volume", summary="거래량 순위", dependencies=[Depends(RequireRead())])
async def kis_trade_vol(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.volume_rank, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20170", fid_rank_sort_cls_code="0", fid_div_cls_code="0", fid_input_iscd="0000", fid_blng_cls_code="0", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="", fid_input_date_1="")


@router.get("/ranking/trade-by-amount", summary="거래대금별", dependencies=[Depends(RequireRead())])
async def kis_tradprt_byamt(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.tradprt_byamt, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="11119", fid_input_iscd="0000")


@router.get("/ranking/trade-pbmn", summary="거래대금 비중", dependencies=[Depends(RequireRead())])
async def kis_trade_pbmn(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.volume_rank, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20176", fid_rank_sort_cls_code="0", fid_div_cls_code="0", fid_input_iscd="0000", fid_blng_cls_code="0", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="", fid_input_date_1="")


@router.get("/ranking/top-interest", summary="관심종목 상위", dependencies=[Depends(RequireRead())])
async def kis_top_interest(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.top_interest_stock, fid_input_iscd_2="000000", fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20180", fid_input_iscd="0000", fid_trgt_cls_code="0", fid_trgt_exls_cls_code="0", fid_input_price_1="", fid_input_price_2="", fid_vol_cnt="", fid_div_cls_code="0", fid_input_cnt_1="1")


@router.get("/ranking/short-sale/{symbol}", summary="공매도 현황", dependencies=[Depends(RequireRead())])
async def kis_short_sale_detail(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.short_sale, fid_aply_rang_vol="", fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_cond_scr_div_code="20174", fid_period_div_code="D", fid_input_cnt_1="20", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_aply_rang_prc_1="", fid_aply_rang_prc_2="")


@router.get("/ranking/pbar-tratio", summary="가격대별 거래 비중", dependencies=[Depends(RequireRead())])
async def kis_pbar_tratio(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.pbar_tratio, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20174", fid_rank_sort_cls_code="0", fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="")


@router.get("/ranking/prefer-disparity", summary="우선주 괴리율", dependencies=[Depends(RequireRead())])
async def kis_prefer_disparate(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.prefer_disparate_ratio, fid_vol_cnt="", fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20174", fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_input_price_1="", fid_input_price_2="")


@router.get("/ranking/profit-asset-index", summary="수익자산 지수", dependencies=[Depends(RequireRead())])
async def kis_profit_asset(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.profit_asset_index, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20170", fid_rank_sort_cls_code="0", fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_1="", fid_input_price_2="", fid_input_option_1="", fid_input_option_2="", fid_blng_cls_code="0")


@router.get("/ranking/traded-by-company", summary="증권사별 거래", dependencies=[Depends(RequireRead())])
async def kis_traded_by_company(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime

    today = datetime.now().strftime("%Y%m%d")
    return await _call(
        dsf.traded_by_company,
        fid_trgt_exls_cls_code="0",
        fid_cond_mrkt_div_code=market,
        fid_cond_scr_div_code="20186",
        fid_div_cls_code="0",
        fid_rank_sort_cls_code="0",
        fid_input_date_1=today,
        fid_input_date_2=today,
        fid_input_iscd="0000",
        fid_trgt_cls_code="0",
        fid_aply_rang_vol="0",
        fid_aply_rang_prc_2="",
        fid_aply_rang_prc_1="",
    )


# ======================================================================
# Expected / 예상
# ======================================================================

@router.get("/expected/closing/{symbol}", summary="예상 종가", dependencies=[Depends(RequireRead())])
async def kis_exp_closing(
    symbol: str,
    market: str = Query("J"),
    rank_sort: str = Query("0", description="0:전체,1:상한가,2:하한가,3:상승률,4:하락률"),
    blng_cls: str = Query("0", description="0:전체,1:종가범위연장"),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(
        dsf.exp_closing_price,
        fid_cond_mrkt_div_code=market,
        fid_input_iscd=symbol,
        fid_rank_sort_cls_code=rank_sort,
        fid_cond_scr_div_code="11173",
        fid_blng_cls_code=blng_cls,
    )


@router.get("/expected/index-trend", summary="예상 지수 추이", dependencies=[Depends(RequireRead())])
async def kis_exp_index_trend(mkop_cls: str = Query("1")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.exp_index_trend, fid_mkop_cls_code=mkop_cls, fid_input_hour_1="60", fid_input_iscd="0001", fid_cond_mrkt_div_code="U")


@router.get("/expected/price-trend", summary="예상 체결가 추이", dependencies=[Depends(RequireRead())])
async def kis_exp_price_trend(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(
        dsf.exp_price_trend,
        fid_cond_mrkt_div_code=market,
        fid_input_iscd="005930",
        fid_mkop_cls_code="0",
    )


@router.get("/expected/total-index", summary="예상 종합지수", dependencies=[Depends(RequireRead())])
async def kis_exp_total_index(mrkt_cls: str = Query("1")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.exp_total_index, fid_mrkt_cls_code=mrkt_cls, fid_cond_mrkt_div_code="U", fid_cond_scr_div_code="11175", fid_input_iscd="0001", fid_mkop_cls_code="1")


@router.get("/expected/trans-updown", summary="예상 거래 등락", dependencies=[Depends(RequireRead())])
async def kis_exp_trans_updown():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.exp_trans_updown, fid_rank_sort_cls_code="0", fid_cond_mrkt_div_code="J", fid_cond_scr_div_code="20182", fid_input_iscd="0000", fid_div_cls_code="0", fid_aply_rang_prc_1="", fid_vol_cnt="", fid_pbmn="", fid_blng_cls_code="0", fid_mkop_cls_code="1")


# ======================================================================
# Investor / Program Trade (투자자 / 프로그램매매)
# ======================================================================

@router.get("/investor/daily-by-market", summary="시장별 일별 투자자", dependencies=[Depends(RequireRead())])
async def kis_investor_daily_market(market: str = Query("U")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta

    today = datetime.now().strftime("%Y%m%d")
    start = (datetime.now() - timedelta(days=30)).strftime("%Y%m%d")
    return await _call(
        dsf.inquire_investor_daily_by_market,
        fid_cond_mrkt_div_code=market,
        fid_input_iscd="0001",
        fid_input_date_1=start,
        fid_input_iscd_1="KSP",
        fid_input_date_2=today,
        fid_input_iscd_2="0001",
    )


@router.get("/investor/time-by-market", summary="시장별 시간별 투자자", dependencies=[Depends(RequireRead())])
async def kis_investor_time_market(iscd: str = Query("0001"), market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_investor_time_by_market, cache_ttl=TTL_INTRADAY, fid_input_iscd=iscd, fid_input_iscd_2="0001")


@router.get("/investor/by-stock-daily/{symbol}", summary="종목 투자자별 일별", dependencies=[Depends(RequireRead())])
async def kis_investor_by_stock_daily(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.investor_trade_by_stock_daily, cache_ttl=TTL_INTRADAY, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_input_date_1="", fid_org_adj_prc="0", fid_etc_cls_code="")


@router.get("/investor/trend-estimate/{symbol}", summary="투자자 동향 추정", dependencies=[Depends(RequireRead())])
async def kis_investor_trend_est(symbol: str):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.investor_trend_estimate, cache_ttl=TTL_INTRADAY, mksc_shrn_iscd=symbol)


@router.get("/member/daily/{symbol}", summary="회원사 일별 매매", dependencies=[Depends(RequireRead())])
async def kis_member_daily(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_member_daily, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_input_iscd_2="", fid_input_date_1="", fid_input_date_2="")


@router.get("/foreign/pchs-trend", summary="외국인 매수 추이", dependencies=[Depends(RequireRead())])
async def kis_frgn_pchs_trend(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.frgnmem_pchs_trend, fid_cond_mrkt_div_code=market, fid_input_iscd="0000", fid_input_iscd_2="")


@router.get("/foreign/trade-estimate", summary="외국인 매매 추정", dependencies=[Depends(RequireRead())])
async def kis_frgn_trade_est(market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.frgnmem_trade_estimate, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20174", fid_input_iscd="0000", fid_rank_sort_cls_code="0", fid_rank_sort_cls_code_2="0")


@router.get("/foreign/trade-trend", summary="외국인 매매 동향", dependencies=[Depends(RequireRead())])
async def kis_frgn_trade_trend():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.frgnmem_trade_trend, fid_cond_scr_div_code="20174", fid_cond_mrkt_div_code="J", fid_input_iscd="0000", fid_input_iscd_2="", fid_mrkt_cls_code="K", fid_vol_cnt="")


@router.get("/invest-opbysec/{symbol}", summary="증권사별 투자의견", dependencies=[Depends(RequireRead())])
async def kis_invest_opbysec(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.invest_opbysec, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol, fid_cond_scr_div_code="20174", fid_div_cls_code="0", fid_input_date_1="", fid_input_date_2="")


@router.get("/hts-top-view", summary="HTS 인기 종목", dependencies=[Depends(RequireRead())])
async def kis_hts_top_view():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.hts_top_view)


@router.get("/program/today", summary="당일 프로그램매매", dependencies=[Depends(RequireRead())])
async def kis_program_today(market: str = Query("J"), mrkt_cls: str = Query("K", description="K:코스피,Q:코스닥")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.comp_program_trade_today, fid_cond_mrkt_div_code=market, fid_mrkt_cls_code=mrkt_cls)


@router.get("/program/daily", summary="일별 프로그램매매", dependencies=[Depends(RequireRead())])
async def kis_program_daily(market: str = Query("J"), mrkt_cls: str = Query("K", description="K:코스피,Q:코스닥")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.comp_program_trade_daily, fid_cond_mrkt_div_code=market, fid_mrkt_cls_code=mrkt_cls)


@router.get("/program/investor-today", summary="투자자별 프로그램매매 당일", dependencies=[Depends(RequireRead())])
async def kis_program_investor_today(market: str = Query("1", description="1:코스피,4:코스닥")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.investor_program_trade_today, mrkt_div_cls_code=market)


@router.get("/program/by-stock/{symbol}", summary="종목별 프로그램매매", dependencies=[Depends(RequireRead())])
async def kis_program_by_stock(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.program_trade_by_stock, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


@router.get("/program/by-stock-daily/{symbol}", summary="종목별 일별 프로그램매매", dependencies=[Depends(RequireRead())])
async def kis_program_by_stock_daily(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.program_trade_by_stock_daily, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)


# ======================================================================
# Financial (추가)
# ======================================================================

@router.get("/financial/{symbol}/financial-ratio", summary="재무비율", dependencies=[Depends(RequireRead())])
async def kis_financial_ratio_detail(symbol: str, div: str = Query("0"), market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.finance_financial_ratio, cache_ttl=TTL_FINANCIAL, fid_div_cls_code=div, fid_input_iscd=symbol, fid_cond_mrkt_div_code=market)


@router.get("/financial/{symbol}/other-ratios", summary="기타 주요비율", dependencies=[Depends(RequireRead())])
async def kis_other_ratios(symbol: str, div: str = Query("0"), market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.finance_other_major_ratios, cache_ttl=TTL_FINANCIAL, fid_input_iscd=symbol, fid_div_cls_code=div, fid_cond_mrkt_div_code=market)


@router.get("/financial/{symbol}/ratio-all", summary="재무비율 종합", dependencies=[Depends(RequireRead())])
async def kis_ratio_all(symbol: str, trgt: str = Query("0"), market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.finance_ratio, fid_trgt_cls_code=trgt, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20166", fid_input_iscd=symbol, fid_div_cls_code="0", fid_input_price_1="", fid_input_price_2="", fid_vol_cnt="", fid_input_option_1="", fid_input_option_2="", fid_rank_sort_cls_code="0", fid_blng_cls_code="0", fid_trgt_exls_cls_code="0")


@router.get("/financial/{symbol}/dividend-rate", summary="배당수익률", dependencies=[Depends(RequireRead())])
async def kis_dividend_rate(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    rows = await _call(dsf.dividend_rate, cache_ttl=TTL_FINANCIAL, cts_area=cts, gb1="0", upjong="0001", gb2="0", gb3="2", f_dt=one_year_ago, t_dt=today, gb4="0")
    # Filter to the requested symbol -- the KIS API returns a market-wide ranking
    matched = [r for r in rows if r.get("sht_cd") == symbol or r.get("stck_shrn_iscd") == symbol or r.get("pdno") == symbol]
    return matched if matched else []


@router.get("/financial/{symbol}/market-value", summary="시장가치", dependencies=[Depends(RequireRead())])
async def kis_market_value(
    symbol: str,
    trgt: str = Query("0"),
    mrkt: str = Query("J"),
    scr: str = Query("20179"),
    div_cls: str = Query("0"),
    price1: str = Query(""),
    price2: str = Query(""),
    vol: str = Query(""),
    opt1: str = Query("2025"),
    opt2: str = Query("3"),
    sort: str = Query("23"),
    blng: str = Query("0"),
    exls: str = Query("0"),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(
        dsf.market_value,
        fid_trgt_cls_code=trgt,
        fid_cond_mrkt_div_code=mrkt,
        fid_cond_scr_div_code=scr,
        fid_input_iscd=symbol,
        fid_div_cls_code=div_cls,
        fid_input_price_1=price1,
        fid_input_price_2=price2,
        fid_vol_cnt=vol,
        fid_input_option_1=opt1,
        fid_input_option_2=opt2,
        fid_rank_sort_cls_code=sort,
        fid_blng_cls_code=blng,
        fid_trgt_exls_cls_code=exls,
    )


# ======================================================================
# Credit / Short / Lending
# ======================================================================

@router.get("/credit/by-company/{symbol}", summary="증권사별 신용잔고", dependencies=[Depends(RequireRead())])
async def kis_credit_by_company(symbol: str, sort: str = Query("0"), market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.credit_by_company, cache_ttl=TTL_FINANCIAL, fid_rank_sort_cls_code=sort, fid_input_iscd=symbol, fid_slct_yn="0", fid_cond_scr_div_code="20477", fid_cond_mrkt_div_code=market)


@router.get("/credit/daily/{symbol}", summary="일별 신용잔고", dependencies=[Depends(RequireRead())])
async def kis_daily_credit(
    symbol: str,
    market: str = Query("J"),
    date: str = Query("", description="조회시작일 YYYYMMDD (기본: 오늘)"),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime
    if not date:
        date = datetime.now().strftime("%Y%m%d")
    return await _call(
        dsf.daily_credit_balance,
        fid_cond_mrkt_div_code=market,
        fid_cond_scr_div_code="20476",
        fid_input_iscd=symbol,
        fid_input_date_1=date,
    )


@router.get("/credit/daily-loan/{symbol}", summary="일별 대출 거래", dependencies=[Depends(RequireRead())])
async def kis_daily_loan(symbol: str, mrkt: str = Query("1", description="1:코스피,2:코스닥,3:종합")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.daily_loan_trans, mrkt_div_cls_code=mrkt, mksc_shrn_iscd=symbol)


@router.get("/lendable/{symbol}", summary="대차 가능", dependencies=[Depends(RequireRead())])
async def kis_lendable(symbol: str, excg: str = Query("01")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.lendable_by_company, excg_dvsn_cd=excg, pdno=symbol, thco_stln_psbl_yn="Y", inqr_dvsn_1="0", ctx_area_fk200="", ctx_area_nk100="")


# ======================================================================
# Corporate Action (KSD Info)
# ======================================================================

@router.get("/corporate/{symbol}/dividend-detail", summary="배당 상세", dependencies=[Depends(RequireRead())])
async def kis_ksd_dividend(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_dividend, cts=cts, gb1="0", f_dt=one_year_ago, t_dt=today, sht_cd=symbol, high_gb="0")


@router.get("/corporate/{symbol}/bonus-issue", summary="무상증자", dependencies=[Depends(RequireRead())])
async def kis_ksd_bonus(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_bonus_issue, cts=cts, f_dt=one_year_ago, t_dt=today, sht_cd=symbol)


@router.get("/corporate/{symbol}/paidin-capital", summary="유상증자", dependencies=[Depends(RequireRead())])
async def kis_ksd_paidin(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_paidin_capin, cts=cts, gb1="0", f_dt=one_year_ago, t_dt=today, sht_cd=symbol)


@router.get("/corporate/{symbol}/rev-split", summary="액면분할", dependencies=[Depends(RequireRead())])
async def kis_ksd_rev_split(symbol: str):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_rev_split, sht_cd=symbol, cts="", f_dt=one_year_ago, t_dt=today, market_gb="0")


@router.get("/corporate/{symbol}/cap-dcrs", summary="감자", dependencies=[Depends(RequireRead())])
async def kis_ksd_cap_dcrs(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_cap_dcrs, cts=cts, sht_cd=symbol, f_dt=one_year_ago, t_dt=today)


@router.get("/corporate/{symbol}/merger-split", summary="합병/분할", dependencies=[Depends(RequireRead())])
async def kis_ksd_merger(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_merger_split, cts=cts, sht_cd=symbol, f_dt=one_year_ago, t_dt=today)


@router.get("/corporate/{symbol}/sharehld-meet", summary="주주총회", dependencies=[Depends(RequireRead())])
async def kis_ksd_sharehld(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_sharehld_meet, cts=cts, sht_cd=symbol, f_dt=one_year_ago, t_dt=today)


@router.get("/corporate/{symbol}/list-info", summary="상장정보", dependencies=[Depends(RequireRead())])
async def kis_ksd_list_info(symbol: str, cts: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_list_info, sht_cd=symbol, t_dt=today, f_dt=one_year_ago, cts=cts)


@router.get("/corporate/{symbol}/mand-deposit", summary="의무예치", dependencies=[Depends(RequireRead())])
async def kis_ksd_mand_deposit(symbol: str = "", t_dt: str = Query("", description="YYYYMMDD")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    if not t_dt:
        t_dt = datetime.now().strftime("%Y%m%d")
    f_dt = (datetime.strptime(t_dt, "%Y%m%d") - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_mand_deposit, t_dt=t_dt, sht_cd=symbol, f_dt=f_dt, cts="")


@router.get("/corporate/{symbol}/pub-offer", summary="공모", dependencies=[Depends(RequireRead())])
async def kis_ksd_pub_offer(symbol: str):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_pub_offer, sht_cd=symbol, cts="", f_dt=one_year_ago, t_dt=today)


@router.get("/corporate/{symbol}/forfeit", summary="실권", dependencies=[Depends(RequireRead())])
async def kis_ksd_forfeit(symbol: str):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_forfeit, sht_cd=symbol, t_dt=today, f_dt=one_year_ago, cts="")


@router.get("/corporate/{symbol}/purreq", summary="매수청구", dependencies=[Depends(RequireRead())])
async def kis_ksd_purreq(symbol: str):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.ksdinfo_purreq, sht_cd=symbol, t_dt=today, f_dt=one_year_ago, cts="")


@router.get("/corporate/{symbol}/period-rights", summary="기간 권리", dependencies=[Depends(RequireRead())])
async def kis_period_rights(symbol: str, inqr: str = Query("03")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    from datetime import datetime, timedelta
    now = datetime.now()
    start = (now - timedelta(days=365)).strftime("%Y%m%d")
    end = now.strftime("%Y%m%d")
    return await _call(dsf.period_rights, inqr_dvsn=inqr, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, inqr_strt_dt=start, inqr_end_dt=end, pdno=symbol)


# ======================================================================
# Index (추가)
# ======================================================================

@router.get("/index/{code}/tick", summary="지수 틱 시세", dependencies=[Depends(RequireRead())])
async def kis_index_tick(code: str, market: str = Query("U")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_index_tickprice, fid_input_iscd=code, fid_cond_mrkt_div_code=market)


@router.get("/index/{code}/time", summary="지수 시간별 시세", dependencies=[Depends(RequireRead())])
async def kis_index_time(code: str, hour: str = Query(""), market: str = Query("U")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_index_timeprice, fid_input_hour_1=hour, fid_input_iscd=code, fid_cond_mrkt_div_code=market)


@router.get("/index/{code}/category", summary="업종별 시세", dependencies=[Depends(RequireRead())])
async def kis_index_category(code: str, market: str = Query("U")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_index_category_price, fid_cond_mrkt_div_code=market, fid_input_iscd=code, fid_cond_scr_div_code="20214", fid_mrkt_cls_code="K", fid_blng_cls_code="0")


@router.get("/index-chart/{code}", summary="지수 일별 차트", dependencies=[Depends(RequireRead())])
async def kis_index_daily_chart(code: str, market: str = Query("U"), period: str = Query("D", description="D=일,W=주,M=월")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y%m%d")
    one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    return await _call(dsf.inquire_daily_indexchartprice, fid_cond_mrkt_div_code=market, fid_input_iscd=code, fid_input_date_1=one_year_ago, fid_input_date_2=today, fid_period_div_code=period)


@router.get("/index-chart/{code}/time", summary="지수 분봉 차트", dependencies=[Depends(RequireRead())])
async def kis_index_time_chart(code: str, market: str = Query("U"), hour: str = Query("130000", description="입력시간 HHMMSS")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_time_indexchartprice, fid_cond_mrkt_div_code=market, fid_input_iscd=code, fid_etc_cls_code="", fid_input_hour_1=hour, fid_pw_data_incu_yn="N")


# ======================================================================
# Market Info
# ======================================================================

@router.get("/market-time", summary="장운영시간", dependencies=[Depends(RequireRead())])
@router.get("/market/time", summary="장운영시간(호환)", dependencies=[Depends(RequireRead())])
async def kis_market_time():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.market_time)


@router.get("/holiday", summary="휴장일 확인", dependencies=[Depends(RequireRead())])
@router.get("/market/holiday", summary="휴장일 확인(호환)", dependencies=[Depends(RequireRead())])
async def kis_holiday(date: str = Query("", description="YYYYMMDD")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from datetime import datetime
    if not date:
        date = datetime.now().strftime("%Y%m%d")
    return await _call(dsf.chk_holiday, bass_dt=date)


@router.get("/mktfunds", summary="시장 자금 동향", dependencies=[Depends(RequireRead())])
async def kis_mktfunds(date: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.mktfunds, fid_input_date_1=date)


# ======================================================================
# Condition Search (조건검색)
# ======================================================================

@router.get("/psearch/titles", summary="저장 조건검색식 목록", dependencies=[Depends(RequireRead())])
async def kis_psearch_title(user_id: str = Query(...)):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.psearch_title, user_id=user_id)


@router.get("/psearch/result", summary="조건검색 실행", dependencies=[Depends(RequireRead())])
async def kis_psearch_result(user_id: str = Query(...), seq: str = Query(...)):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.psearch_result, user_id=user_id, seq=seq)


# ======================================================================
# Watchlist / Group
# ======================================================================

@router.get("/watchlist/groups", summary="관심종목 그룹 목록", dependencies=[Depends(RequireRead())])
async def kis_group_list(type: str = Query("1"), fid_etc_cls_code: str = Query("00")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    env = ka.getTREnv()
    if not env.my_htsid:
        return []
    return await _call(dsf.intstock_grouplist, type=type, fid_etc_cls_code=fid_etc_cls_code, user_id=env.my_htsid)


@router.get("/watchlist/groups/{group_id}/stocks", summary="그룹 내 종목", dependencies=[Depends(RequireRead())])
async def kis_group_stocks(group_id: str, type: str = Query("1"), fid_etc_cls_code: str = Query("4")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka
    env = ka.getTREnv()
    if not env.my_htsid:
        return []
    return await _call(dsf.intstock_stocklist_by_group, type=type, user_id=env.my_htsid, inter_grp_code=group_id, fid_etc_cls_code=fid_etc_cls_code)


@router.get("/watchlist/multi-price", summary="복수 종목 시세", dependencies=[Depends(RequireRead())])
async def kis_multi_price(symbols: str = Query(..., description="콤마구분 종목코드"), market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.intstock_multprice, fid_cond_mrkt_div_code_1=market, fid_input_iscd_1=symbols)


# ======================================================================
# Account (추가, RequireTrade)
# ======================================================================

@router.get("/account/balance-v2", summary="계좌 잔고 v2", dependencies=[Depends(RequireTrade())])
async def kis_account_balance_v2():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.inquire_account_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/account/realized-pl", summary="실현 손익", dependencies=[Depends(RequireTrade())])
async def kis_realized_pl():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(
        dsf.inquire_balance_rlz_pl,
        cano=settings.kis_cano,
        acnt_prdt_cd=settings.kis_account_product_code,
        afhr_flpr_yn="N",
        inqr_dvsn="00",
        unpr_dvsn="01",
        fund_sttl_icld_yn="N",
        fncg_amt_auto_rdpt_yn="N",
        prcs_dvsn="00",
    )


# NOTE: /account/ccnl and /account/daily-ccld are defined in kis.py (primary router).
# Removed from here to avoid route conflicts and ensure correct date-range handling.


@router.get("/account/credit-amount", summary="신용 주문가능", dependencies=[Depends(RequireTrade())])
async def kis_credit_psamount(
    symbol: str = Query("005930", description="종목코드"),
    ord_dvsn: str = Query("00", description="주문구분 (00:지정가)"),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(
        dsf.inquire_credit_psamount,
        cano=settings.kis_cano,
        acnt_prdt_cd=settings.kis_account_product_code,
        pdno=symbol,
        ord_dvsn=ord_dvsn,
        crdt_type="21",
        cma_evlu_amt_icld_yn="N",
        ovrs_icld_yn="N",
    )


@router.get("/account/cancel-available", summary="정정/취소 가능 주문", dependencies=[Depends(RequireTrade())])
async def kis_psbl_rvsecncl():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.inquire_psbl_rvsecncl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, inqr_dvsn_1="0", inqr_dvsn_2="0")


@router.get("/account/period-trade-profit", summary="기간 매매 손익", dependencies=[Depends(RequireTrade())])
async def kis_period_trade_profit(start: str = Query(""), end: str = Query("")):
    from datetime import datetime, timedelta
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    now = datetime.now()
    if not start:
        start = (now - timedelta(days=30)).strftime("%Y%m%d")
    if not end:
        end = now.strftime("%Y%m%d")
    return await _call(dsf.inquire_period_trade_profit, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, sort_dvsn="00", inqr_strt_dt=start, inqr_end_dt=end, cblc_dvsn="00")


@router.get("/account/after-hour-balance", summary="시간외 잔고", dependencies=[Depends(RequireTrade())])
async def kis_after_hour_bal_acct():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.after_hour_balance, fid_input_price_1="", fid_cond_mrkt_div_code="J", fid_cond_scr_div_code="20176", fid_rank_sort_cls_code="1", fid_div_cls_code="0", fid_input_iscd="0000", fid_trgt_exls_cls_code="0", fid_trgt_cls_code="0", fid_vol_cnt="", fid_input_price_2="")


@router.get("/account/margin", summary="통합증거금", dependencies=[Depends(RequireTrade())])
async def kis_margin():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.intgr_margin, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, cma_evlu_amt_icld_yn="Y", wcrc_frcr_dvsn_cd="01", fwex_ctrt_frcr_dvsn_cd="01")


# ======================================================================
# Orders (추가, RequireTrade)
# ======================================================================

@router.post("/order/cash", summary="현금 주문", dependencies=[Depends(RequireTrade())])
async def kis_order_cash(
    symbol: str = Query(...), side: str = Query(..., description="buy/sell"),
    qty: int = Query(...), price: int = Query(0), order_type: str = Query("00", description="00:지정가,01:시장가"),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.order_cash, env_dv=_ENV_DV, ord_dv=side, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, pdno=symbol, ord_dvsn=order_type, ord_qty=str(qty), ord_unpr=str(price), excg_id_dvsn_cd="KRX")


@router.post("/order/credit", summary="신용 주문", dependencies=[Depends(RequireTrade())])
async def kis_order_credit(
    symbol: str = Query(...), side: str = Query("buy"), qty: int = Query(...), price: int = Query(0),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.order_credit, ord_dv=side, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, pdno=symbol, crdt_type="21", loan_dt="", ord_dvsn="00", ord_qty=str(qty), ord_unpr=str(price))


@router.post("/order/cancel", summary="주문 정정/취소", dependencies=[Depends(RequireTrade())])
async def kis_order_cancel(
    order_no: str = Query(...), symbol: str = Query(...), qty: int = Query(...),
    cancel: bool = Query(True, description="True=취소, False=정정"),
    price: int = Query(0),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.order_rvsecncl, env_dv=_ENV_DV, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, krx_fwdg_ord_orgno="", orgn_odno=order_no, ord_dvsn="00", rvse_cncl_dvsn_cd="02" if cancel else "01", ord_qty=str(qty), ord_unpr=str(price), qty_all_ord_yn="Y", excg_id_dvsn_cd="KRX")


@router.post("/order/reserve", summary="예약 주문", dependencies=[Depends(RequireTrade())])
async def kis_order_reserve(
    symbol: str = Query(...), side: str = Query("buy"), qty: int = Query(...), price: int = Query(0),
):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.order_resv, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, pdno=symbol, ord_qty=str(qty), ord_unpr=str(price), sll_buy_dvsn_cd="02" if side == "buy" else "01", ord_dvsn_cd="00", ord_objt_cblc_dvsn_cd="10")


@router.get("/order/reserve-list", summary="예약 주문 체결 내역", dependencies=[Depends(RequireTrade())])
async def kis_order_reserve_ccnl(date: str = Query("")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    from datetime import datetime
    if not date:
        date = datetime.now().strftime("%Y%m%d")
    return await _call(dsf.order_resv_ccnl, rsvn_ord_ord_dt=date, rsvn_ord_end_dt=date, tmnl_mdia_kind_cd="00", cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, prcs_dvsn_cd="0", cncl_yn="N")


@router.delete("/order/reserve/{order_id}", summary="예약 주문 취소", dependencies=[Depends(RequireTrade())])
async def kis_order_reserve_cancel(order_id: str, ord_dt: str = Query("", description="주문일자 YYYYMMDD")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    from datetime import datetime
    if not ord_dt:
        ord_dt = datetime.now().strftime("%Y%m%d")
    return await _call(dsf.order_resv_rvsecncl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, rsvn_ord_seq=order_id, rsvn_ord_orgno="", rsvn_ord_ord_dt=ord_dt, ord_type="cancel")


# ======================================================================
# Pension
# ======================================================================

@router.get("/pension/balance", summary="연금 잔고", dependencies=[Depends(RequireTrade())])
async def kis_pension_balance():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(
        dsf.pension_inquire_balance,
        cano=settings.kis_cano,
        acnt_prdt_cd=settings.kis_account_product_code,
        acca_dvsn_cd="00",
        inqr_dvsn="00",
    )


@router.get("/pension/daily-ccld", summary="연금 일별 체결", dependencies=[Depends(RequireTrade())])
async def kis_pension_daily_ccld():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.pension_inquire_daily_ccld, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, user_dvsn_cd="0", sll_buy_dvsn_cd="00", ccld_nccs_dvsn="00", inqr_dvsn_3="00")


@router.get("/pension/deposit", summary="연금 예수금", dependencies=[Depends(RequireTrade())])
async def kis_pension_deposit():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.pension_inquire_deposit, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, acca_dvsn_cd="00")


@router.get("/pension/present-balance", summary="연금 현재잔고", dependencies=[Depends(RequireTrade())])
async def kis_pension_present():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.pension_inquire_present_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, user_dvsn_cd="0")


@router.get("/pension/orderable", summary="연금 주문가능", dependencies=[Depends(RequireTrade())])
async def kis_pension_orderable():
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.core.config import settings
    return await _call(dsf.pension_inquire_psbl_order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, pdno="005930", acca_dvsn_cd="00", cma_evlu_amt_icld_yn="Y", ord_unpr="0", ord_dvsn="00")


# ======================================================================
# Misc
# ======================================================================

@router.get("/compound-interest", summary="복리 계산", dependencies=[Depends(RequireRead())])
async def kis_comp_interest(market: str = Query("J"), symbol: str = Query("0000")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.comp_interest, fid_cond_mrkt_div_code=market, fid_cond_scr_div_code="20702", fid_div_cls_code="1", fid_div_cls_code1="")


@router.get("/{symbol}/daily-overtime-price", summary="시간외일자별주가", dependencies=[Depends(RequireRead())])
async def kis_daily_overtimeprice(symbol: str, market: str = Query("J")):
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    return await _call(dsf.inquire_daily_overtimeprice, env_dv=_ENV_DV, fid_cond_mrkt_div_code=market, fid_input_iscd=symbol)
