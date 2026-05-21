"""
KIS Overseas Stock & FuturesOptions API — Full Endpoints
All functions from overseas_stock_functions.py + overseas_futureoption_functions.py
"""
from __future__ import annotations

import asyncio
from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead, RequireTrade

logger = get_logger(__name__)

router = APIRouter(prefix="/kis/overseas", tags=["KIS Overseas"])


async def _call(func, **kw):
    from shared.clients.kis.functions import kis_auth as ka

    result = await asyncio.to_thread(func, **kw)
    if isinstance(result, tuple):
        df = next((item for item in result if hasattr(item, "empty") and not item.empty), None)
        if df is None:
            df = next((item for item in result if hasattr(item, "empty")), None)
    else:
        df = result

    ka.smart_sleep()
    if df is not None and not df.empty:
        return df.to_dict(orient="records")
    return []


async def _call_one(func, **kw):
    rows = await _call(func, **kw)
    return rows[0] if rows else {}


# ======================================================================
# Overseas Stock — Quote / Price
# ======================================================================

@router.get("/stock/{exchange}/{symbol}/price", summary="해외 현재가", dependencies=[Depends(RequireRead())])
async def overseas_price(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call_one(osf.inquire_price, excd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/price-detail", summary="해외 시세 상세", dependencies=[Depends(RequireRead())])
async def overseas_price_detail(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call_one(osf.price_detail, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/daily", summary="해외 일별 시세", dependencies=[Depends(RequireRead())])
async def overseas_daily(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.dailyprice, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/asking", summary="해외 호가", dependencies=[Depends(RequireRead())])
async def overseas_asking(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.inquire_asking_price, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/ccnl", summary="해외 체결", dependencies=[Depends(RequireRead())])
async def overseas_ccnl(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.inquire_ccnl, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/daily-chart", summary="해외 일별 차트", dependencies=[Depends(RequireRead())])
async def overseas_daily_chart(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.inquire_daily_chartprice, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/time-chart", summary="해외 시간별 차트", dependencies=[Depends(RequireRead())])
async def overseas_time_chart(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.inquire_time_itemchartprice, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/index-chart", summary="해외 지수 차트", dependencies=[Depends(RequireRead())])
async def overseas_index_chart(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.inquire_time_indexchartprice, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/daily-index", summary="해외 지수 일별", dependencies=[Depends(RequireRead())])
async def overseas_daily_index(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.inquire_daily_indexchartprice, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/stock-detail", summary="해외 종목 상세", dependencies=[Depends(RequireRead())])
async def overseas_stock_detail(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call_one(osf.stock_detail, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/search-info", summary="해외 종목 검색 정보", dependencies=[Depends(RequireRead())])
async def overseas_search_info(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.search_info, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/industry-theme", summary="해외 업종 테마", dependencies=[Depends(RequireRead())])
async def overseas_industry_theme(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.industry_theme, excg_cd=exchange, symb=symbol)


@router.get("/stock/search", summary="해외 종목 검색", dependencies=[Depends(RequireRead())])
async def overseas_search(keyword: str = Query(...), exchange: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.inquire_search, excg_cd=exchange, keyword=keyword)


@router.get("/stock/{exchange}/{symbol}/news", summary="해외 종목 뉴스", dependencies=[Depends(RequireRead())])
async def overseas_news(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.news_title, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/market-cap", summary="해외 시가총액", dependencies=[Depends(RequireRead())])
async def overseas_market_cap(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call_one(osf.market_cap, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/volume", summary="해외 체결강도", dependencies=[Depends(RequireRead())])
async def overseas_volume_power(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.volume_power, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/updown", summary="해외 등락률", dependencies=[Depends(RequireRead())])
async def overseas_updown(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.updown_rate, excg_cd=exchange, symb=symbol)


@router.get("/stock/{exchange}/{symbol}/delayed-asking", summary="아시아 지연호가", dependencies=[Depends(RequireRead())])
async def overseas_delayed_asking(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.delayed_asking_price_asia, excg_cd=exchange, symb=symbol)


@router.get("/market-time", summary="해외 장 운영시간", dependencies=[Depends(RequireRead())])
async def overseas_market_time():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from datetime import datetime

    return await _call(osf.countries_holiday, trad_dt=datetime.now().strftime("%Y%m%d"))


@router.get("/holiday", summary="해외 휴장일", dependencies=[Depends(RequireRead())])
async def overseas_holiday():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.countries_holiday)


# ======================================================================
# Overseas Stock — Account / Trading
# ======================================================================

@router.get("/stock/balance-full", summary="해외 잔고 상세", dependencies=[Depends(RequireTrade())])
async def overseas_balance_full():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(
        osf.inquire_balance,
        cano=settings.kis_cano,
        acnt_prdt_cd=settings.kis_account_product_code,
        ovrs_excg_cd="NASD",
        tr_crcy_cd="USD",
    )


@router.get("/stock/present-balance", summary="해외 현재 잔고", dependencies=[Depends(RequireTrade())])
async def overseas_present_balance():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_present_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/payment-balance", summary="해외 결제기준 잔고", dependencies=[Depends(RequireTrade())])
async def overseas_payment_balance():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_paymt_stdr_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/open-orders", summary="해외 미체결", dependencies=[Depends(RequireTrade())])
async def overseas_open_orders():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_nccs, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/daily-ccld", summary="해외 일별 체결", dependencies=[Depends(RequireTrade())])
async def overseas_daily_ccld():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_daily_ccld, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/daily-order", summary="해외 일별 주문", dependencies=[Depends(RequireTrade())])
async def overseas_daily_order():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_daily_order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/period-ccld", summary="해외 기간 체결", dependencies=[Depends(RequireTrade())])
async def overseas_period_ccld(start: str = Query(""), end: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_period_ccld, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, stdt=start, eddt=end)


@router.get("/stock/period-profit", summary="해외 기간 손익", dependencies=[Depends(RequireTrade())])
async def overseas_period_profit(start: str = Query(""), end: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_period_profit, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, stdt=start, eddt=end)


@router.get("/stock/period-trans", summary="해외 기간 거래", dependencies=[Depends(RequireTrade())])
async def overseas_period_trans(start: str = Query(""), end: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_period_trans, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, stdt=start, eddt=end)


@router.get("/stock/unsettled", summary="해외 미결제", dependencies=[Depends(RequireTrade())])
async def overseas_unsettled():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_unpd, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/orderable", summary="해외 주문가능금액", dependencies=[Depends(RequireTrade())])
async def overseas_orderable():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_psamount, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.post("/stock/order", summary="해외 주문", dependencies=[Depends(RequireTrade())])
async def overseas_order(
    exchange: str = Query(...), symbol: str = Query(...), side: str = Query(...),
    qty: int = Query(...), price: str = Query("0"),
):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, excg_cd=exchange, symb=symbol, sll_buy_dvsn_cd="02" if side == "buy" else "01", qty=str(qty), unpr=price)


@router.post("/stock/order/cancel", summary="해외 주문 취소", dependencies=[Depends(RequireTrade())])
async def overseas_order_cancel(order_no: str = Query(...)):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.order_rvsecncl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, orgn_odno=order_no)


@router.post("/stock/order/reserve", summary="해외 예약 주문", dependencies=[Depends(RequireTrade())])
async def overseas_reserve(
    exchange: str = Query(...), symbol: str = Query(...), side: str = Query(...),
    qty: int = Query(...), price: str = Query("0"),
):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.order_resv, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, excg_cd=exchange, symb=symbol, sll_buy_dvsn_cd="02" if side == "buy" else "01", qty=str(qty), unpr=price)


@router.get("/stock/reserve-list", summary="해외 예약 주문 목록", dependencies=[Depends(RequireTrade())])
async def overseas_reserve_list():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.order_resv_list, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/reserve-ccnl", summary="해외 예약 주문 체결", dependencies=[Depends(RequireTrade())])
async def overseas_reserve_ccnl():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.order_resv_ccnl)


@router.post("/stock/daytime-order", summary="해외 주간 주문", dependencies=[Depends(RequireTrade())])
async def overseas_daytime(
    exchange: str = Query(...), symbol: str = Query(...), side: str = Query(...),
    qty: int = Query(...), price: str = Query("0"),
):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.daytime_order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, excg_cd=exchange, symb=symbol, sll_buy_dvsn_cd="02" if side == "buy" else "01", qty=str(qty), unpr=price)


@router.post("/stock/daytime-order/cancel", summary="해외 주간 주문 취소", dependencies=[Depends(RequireTrade())])
async def overseas_daytime_cancel(order_no: str = Query(...)):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.daytime_order_rvsecncl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, orgn_odno=order_no)


# ======================================================================
# Overseas Futures / Options
# ======================================================================

@router.get("/futureoption/{symbol}/price", summary="해외선물 현재가", dependencies=[Depends(RequireRead())])
async def overseas_fo_price(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call_one(off.inquire_price, pdno=symbol)


@router.get("/futureoption/{symbol}/daily-chart", summary="해외선물 일별 차트", dependencies=[Depends(RequireRead())])
async def overseas_fo_daily_chart(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.inquire_daily_fuopchartprice, pdno=symbol)


@router.get("/futureoption/{symbol}/time-chart", summary="해외선물 시간 차트", dependencies=[Depends(RequireRead())])
async def overseas_fo_time_chart(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.inquire_time_futurechartprice, pdno=symbol)


@router.get("/futureoption/{symbol}/opt-chart", summary="해외옵션 시간 차트", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_chart(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.inquire_time_optchartprice, pdno=symbol)


@router.get("/futureoption/{symbol}/contract", summary="해외선물 계약 상세", dependencies=[Depends(RequireRead())])
async def overseas_fo_contract(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.search_contract_detail, pdno=symbol)


@router.get("/futureoption/{symbol}/opt-detail", summary="해외옵션 상세", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_detail(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.search_opt_detail, pdno=symbol)


@router.get("/futureoption/balance", summary="해외선물 잔고", dependencies=[Depends(RequireTrade())])
async def overseas_fo_balance():
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    from shared.core.config import settings
    return await _call(off.inquire_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/futureoption/ccnl", summary="해외선물 체결", dependencies=[Depends(RequireTrade())])
async def overseas_fo_ccnl():
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    from shared.core.config import settings
    return await _call(off.inquire_ccnl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/futureoption/deposit", summary="해외선물 예수금", dependencies=[Depends(RequireTrade())])
async def overseas_fo_deposit():
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    from shared.core.config import settings
    return await _call(off.inquire_deposit, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/futureoption/margin", summary="해외선물 증거금", dependencies=[Depends(RequireTrade())])
async def overseas_fo_margin():
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    from shared.core.config import settings
    return await _call(off.margin_detail, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.post("/futureoption/order", summary="해외선물 주문", dependencies=[Depends(RequireTrade())])
async def overseas_fo_order(
    symbol: str = Query(...), side: str = Query(...), qty: int = Query(...), price: str = Query("0"),
):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    from shared.core.config import settings
    return await _call(off.order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, shtn_pdno=symbol, sll_buy_dvsn_cd="02" if side == "buy" else "01", ord_qty=str(qty), unit_price=price)


@router.post("/futureoption/order/cancel", summary="해외선물 주문 취소", dependencies=[Depends(RequireTrade())])
async def overseas_fo_cancel(order_no: str = Query(...)):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    from shared.core.config import settings
    return await _call(off.order_rvsecncl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, orgn_odno=order_no)


# ======================================================================
# Overseas Stock — Additional Quotation / Analysis Endpoints
# ======================================================================

@router.get("/stock/{exchange}/{symbol}/price-fluct", summary="해외주식 가격급등락", dependencies=[Depends(RequireRead())])
async def overseas_price_fluct(exchange: str, symbol: str, gubn: str = Query("0"), mixn: str = Query(""), vol_rang: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.price_fluct, excd=exchange, gubn=gubn, mixn=mixn, vol_rang=vol_rang)


@router.get("/stock/{exchange}/{symbol}/trade-turnover", summary="해외주식 거래회전율순위", dependencies=[Depends(RequireRead())])
async def overseas_trade_turnover(exchange: str, nday: str = Query("1"), vol_rang: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.trade_turnover, excd=exchange, nday=nday, vol_rang=vol_rang)


@router.get("/stock/{exchange}/{symbol}/ccnl-trend", summary="해외주식 체결추이", dependencies=[Depends(RequireRead())])
async def overseas_ccnl_trend(exchange: str, symbol: str, tday: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.quot_inquire_ccnl, excd=exchange, tday=tday, symb=symbol)


@router.get("/stock/{exchange}/industry-price", summary="해외주식 업종별코드", dependencies=[Depends(RequireRead())])
async def overseas_industry_price(exchange: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.industry_price, excd=exchange)


@router.get("/stock/{exchange}/{symbol}/rights-ice", summary="해외주식 권리종합", dependencies=[Depends(RequireRead())])
async def overseas_rights_ice(exchange: str, symbol: str):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.rights_by_ice, ncod=exchange, symb=symbol)


@router.get("/stock/brknews", summary="해외속보 제목", dependencies=[Depends(RequireRead())])
async def overseas_brknews(news_code: str = Query(""), scr_code: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.brknews_title, fid_news_ofer_entp_code=news_code, fid_cond_scr_div_code=scr_code)


@router.get("/stock/{symbol}/colable", summary="해외주식 담보대출 가능종목", dependencies=[Depends(RequireRead())])
async def overseas_colable(symbol: str, natn_cd: str = Query(""), inqr_sqn_dvsn: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    return await _call(osf.colable_by_company, pdno=symbol, natn_cd=natn_cd, inqr_sqn_dvsn=inqr_sqn_dvsn)


@router.get("/stock/foreign-margin", summary="해외주식 외화증거금", dependencies=[Depends(RequireTrade())])
async def overseas_foreign_margin():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.foreign_margin, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/stock/algo-ordno", summary="해외주식 알고리즘 주문번호", dependencies=[Depends(RequireTrade())])
async def overseas_algo_ordno(trad_dt: str = Query("")):
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.algo_ordno, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, trad_dt=trad_dt)


@router.get("/stock/algo-ccnl", summary="해외주식 알고리즘 체결", dependencies=[Depends(RequireTrade())])
async def overseas_algo_ccnl():
    from shared.clients.kis.functions import overseas_stock_functions as osf
    from shared.core.config import settings
    return await _call(osf.inquire_algo_ccnl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


# ======================================================================
# Overseas Futures/Options — Additional Chart & Analysis Endpoints
# ======================================================================

@router.get("/futureoption/{symbol}/tick-ccnl", summary="해외선물 체결추이(틱)", dependencies=[Depends(RequireRead())])
async def overseas_fo_tick_ccnl(symbol: str, exchange: str = Query(""), start: str = Query(""), end: str = Query(""), qry_tp: str = Query("0"), qry_cnt: str = Query("100"), qry_gap: str = Query("0"), index_key: str = Query("")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.tick_ccnl, srs_cd=symbol, exch_cd=exchange, start_date_time=start, close_date_time=end, qry_tp=qry_tp, qry_cnt=qry_cnt, qry_gap=qry_gap, index_key=index_key)


@router.get("/futureoption/{symbol}/daily-ccnl", summary="해외선물 체결추이(일별)", dependencies=[Depends(RequireRead())])
async def overseas_fo_daily_ccnl(symbol: str, exchange: str = Query(""), start: str = Query(""), end: str = Query(""), qry_tp: str = Query("0"), qry_cnt: str = Query("100"), qry_gap: str = Query("0"), index_key: str = Query("")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.daily_ccnl, srs_cd=symbol, exch_cd=exchange, start_date_time=start, close_date_time=end, qry_tp=qry_tp, qry_cnt=qry_cnt, qry_gap=qry_gap, index_key=index_key)


@router.get("/futureoption/{symbol}/weekly-ccnl", summary="해외선물 체결추이(주간)", dependencies=[Depends(RequireRead())])
async def overseas_fo_weekly_ccnl(symbol: str, exchange: str = Query(""), start: str = Query(""), end: str = Query(""), qry_tp: str = Query("0"), qry_cnt: str = Query("100"), qry_gap: str = Query("0"), index_key: str = Query("")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.weekly_ccnl, srs_cd=symbol, exch_cd=exchange, start_date_time=start, close_date_time=end, qry_tp=qry_tp, qry_cnt=qry_cnt, qry_gap=qry_gap, index_key=index_key)


@router.get("/futureoption/{symbol}/monthly-ccnl", summary="해외선물 체결추이(월간)", dependencies=[Depends(RequireRead())])
async def overseas_fo_monthly_ccnl(symbol: str, exchange: str = Query(""), start: str = Query(""), end: str = Query(""), qry_tp: str = Query("0"), qry_cnt: str = Query("100"), qry_gap: str = Query("0"), index_key: str = Query("")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.monthly_ccnl, srs_cd=symbol, exch_cd=exchange, start_date_time=start, close_date_time=end, qry_tp=qry_tp, qry_cnt=qry_cnt, qry_gap=qry_gap, index_key=index_key)


@router.get("/futureoption/{symbol}/investor-trend", summary="해외선물 투자자 미결제 추이", dependencies=[Depends(RequireRead())])
async def overseas_fo_investor_trend(symbol: str, bsop_date: str = Query(""), upmu_gubun: str = Query(""), cts_key: str = Query("")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.investor_unpd_trend, prod_iscd=symbol, bsop_date=bsop_date, upmu_gubun=upmu_gubun, cts_key=cts_key)


@router.get("/futureoption/{symbol}/opt-price", summary="해외옵션 현재가", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_price(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.opt_price, srs_cd=symbol)


@router.get("/futureoption/{symbol}/opt-asking", summary="해외옵션 호가", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_asking(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.opt_asking_price, srs_cd=symbol)


@router.get("/futureoption/{symbol}/opt-detail-info", summary="해외옵션 종목상세", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_detail_info(symbol: str):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.opt_detail, srs_cd=symbol)


@router.get("/futureoption/{symbol}/opt-tick-ccnl", summary="해외옵션 체결추이(틱)", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_tick_ccnl(symbol: str, exchange: str = Query(""), qry_cnt: str = Query("100")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.opt_tick_ccnl, srs_cd=symbol, exch_cd=exchange, qry_cnt=qry_cnt)


@router.get("/futureoption/{symbol}/opt-daily-ccnl", summary="해외옵션 체결추이(일별)", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_daily_ccnl(symbol: str, exchange: str = Query(""), qry_cnt: str = Query("100")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.opt_daily_ccnl, srs_cd=symbol, exch_cd=exchange, qry_cnt=qry_cnt)


@router.get("/futureoption/{symbol}/opt-weekly-ccnl", summary="해외옵션 체결추이(주간)", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_weekly_ccnl(symbol: str, exchange: str = Query(""), qry_cnt: str = Query("100")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.opt_weekly_ccnl, srs_cd=symbol, exch_cd=exchange, qry_cnt=qry_cnt)


@router.get("/futureoption/{symbol}/opt-monthly-ccnl", summary="해외옵션 체결추이(월간)", dependencies=[Depends(RequireRead())])
async def overseas_fo_opt_monthly_ccnl(symbol: str, exchange: str = Query(""), qry_cnt: str = Query("100")):
    from shared.clients.kis.functions import overseas_futureoption_functions as off
    return await _call(off.opt_monthly_ccnl, srs_cd=symbol, exch_cd=exchange, qry_cnt=qry_cnt)
