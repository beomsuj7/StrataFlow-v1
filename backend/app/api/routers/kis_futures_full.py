"""
KIS Domestic Futures/Options API — Full Endpoints
All functions from domestic_futureoption_functions.py
"""
from __future__ import annotations

import asyncio
from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from shared.core.config import settings as _settings
from app.infrastructure.security import RequireRead, RequireTrade

logger = get_logger(__name__)

router = APIRouter(prefix="/kis/futures", tags=["KIS Futures/Options"])

_ENV_DV = _settings.kis_env_dv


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
# Price / Quote
# ======================================================================

@router.get("/{symbol}/price", summary="선물/옵션 현재가", dependencies=[Depends(RequireRead())])
async def futures_price(symbol: str):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call_one(
        dff.inquire_price,
        fid_cond_mrkt_div_code="F",
        fid_input_iscd=symbol,
        env_dv=_ENV_DV,
    )


@router.get("/{symbol}/asking", summary="선물/옵션 호가", dependencies=[Depends(RequireRead())])
async def futures_asking(symbol: str):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call(
        dff.inquire_asking_price,
        fid_cond_mrkt_div_code="F",
        fid_input_iscd=symbol,
        env_dv=_ENV_DV,
    )


@router.get("/{symbol}/daily-chart", summary="선물/옵션 일별 차트", dependencies=[Depends(RequireRead())])
async def futures_daily_chart(symbol: str):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call(
        dff.inquire_daily_fuopchartprice,
        fid_cond_mrkt_div_code="F",
        fid_input_iscd=symbol,
        fid_input_date_1="",
        fid_input_date_2="",
        fid_period_div_code="D",
        env_dv=_ENV_DV,
    )


@router.get("/{symbol}/time-chart", summary="선물/옵션 분봉 차트", dependencies=[Depends(RequireRead())])
async def futures_time_chart(symbol: str):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call(
        dff.inquire_time_fuopchartprice,
        fid_cond_mrkt_div_code="F",
        fid_input_iscd=symbol,
        fid_hour_cls_code="60",
        fid_pw_data_incu_yn="Y",
        fid_fake_tick_incu_yn="N",
        fid_input_date_1="",
        fid_input_hour_1="",
    )


@router.get("/{symbol}/exp-price", summary="선물 예상가 추이", dependencies=[Depends(RequireRead())])
async def futures_exp_price(symbol: str):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call(dff.exp_price_trend, fid_input_iscd=symbol, fid_cond_mrkt_div_code="F")


# Display boards
@router.get("/board/futures", summary="선물 현황판", dependencies=[Depends(RequireRead())])
@router.get("/display/futures", summary="선물 현황판(호환)", dependencies=[Depends(RequireRead())])
async def futures_display_board():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call(
        dff.display_board_futures,
        fid_cond_mrkt_div_code="F",
        fid_cond_scr_div_code="20503",
        fid_cond_mrkt_cls_code="MKI",
    )


@router.get("/board/option-list", summary="옵션 종목 목록", dependencies=[Depends(RequireRead())])
@router.get("/display/options", summary="옵션 종목 목록(호환)", dependencies=[Depends(RequireRead())])
async def option_list():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call(
        dff.display_board_option_list,
        fid_cond_scr_div_code="509",
        fid_cond_mrkt_div_code="O",
        fid_cond_mrkt_cls_code="",
    )


@router.get("/board/callput", summary="콜풋 현황판", dependencies=[Depends(RequireRead())])
async def futures_callput():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from datetime import datetime

    return await _call(
        dff.display_board_callput,
        fid_cond_mrkt_div_code="O",
        fid_cond_scr_div_code="20503",
        fid_mrkt_cls_code="CO",
        fid_mtrt_cnt=datetime.now().strftime("%Y%m"),
        fid_mrkt_cls_code1="PO",
        fid_cond_mrkt_cls_code="",
    )


@router.get("/board/top", summary="선물 상위", dependencies=[Depends(RequireRead())])
async def futures_top():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    return await _call(
        dff.display_board_top,
        fid_cond_mrkt_div_code="F",
        fid_input_iscd="101S03",
        fid_cond_mrkt_div_code1="",
        fid_cond_scr_div_code="",
        fid_mtrt_cnt="",
        fid_cond_mrkt_cls_code="",
    )


# ======================================================================
# Account / Trading
# ======================================================================

@router.get("/balance", summary="선물 잔고", dependencies=[Depends(RequireTrade())])
async def futures_balance():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/balance/settlement-pl", summary="선물 정산 손익", dependencies=[Depends(RequireTrade())])
async def futures_settlement_pl():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_balance_settlement_pl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/balance/valuation-pl", summary="선물 평가 손익", dependencies=[Depends(RequireTrade())])
async def futures_valuation_pl():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_balance_valuation_pl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/ccnl", summary="선물 체결 내역", dependencies=[Depends(RequireTrade())])
async def futures_ccnl():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_ccnl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/ccnl-bstime", summary="선물 체결 시간별", dependencies=[Depends(RequireTrade())])
async def futures_ccnl_bstime():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_ccnl_bstime, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/daily-fee", summary="선물 일별 수수료", dependencies=[Depends(RequireTrade())])
async def futures_daily_fee():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_daily_amount_fee, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/deposit", summary="선물 예수금", dependencies=[Depends(RequireTrade())])
async def futures_deposit():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_deposit, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/orderable/{symbol}", summary="선물 주문가능", dependencies=[Depends(RequireTrade())])
async def futures_orderable(symbol: str):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_psbl_order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, pdno=symbol)


@router.post("/order", summary="선물 주문", dependencies=[Depends(RequireTrade())])
async def futures_order(
    symbol: str = Query(...), side: str = Query(..., description="buy/sell"),
    qty: int = Query(...), price: str = Query("0"),
):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, shtn_pdno=symbol, sll_buy_dvsn_cd="02" if side == "buy" else "01", ord_qty=str(qty), unit_price=price)


@router.post("/order/cancel", summary="선물 주문 취소", dependencies=[Depends(RequireTrade())])
async def futures_cancel(order_no: str = Query(...), qty: int = Query(...)):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.order_rvsecncl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, orgn_odno=order_no, rvse_cncl_dvsn_cd="02", ord_qty=str(qty))


# ======================================================================
# Night Session (야간)
# ======================================================================

@router.get("/ngt/balance", summary="야간 선물 잔고", dependencies=[Depends(RequireTrade())])
async def futures_ngt_balance():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_ngt_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/ngt/ccnl", summary="야간 선물 체결", dependencies=[Depends(RequireTrade())])
async def futures_ngt_ccnl():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_ngt_ccnl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/ngt/orderable/{symbol}", summary="야간 선물 주문가능", dependencies=[Depends(RequireTrade())])
async def futures_ngt_orderable(symbol: str):
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.inquire_psbl_ngt_order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code, pdno=symbol)


@router.get("/ngt/margin", summary="야간 증거금", dependencies=[Depends(RequireTrade())])
async def futures_ngt_margin():
    from shared.clients.kis.functions import domestic_futureoption_functions as dff
    from shared.core.config import settings
    return await _call(dff.ngt_margin_detail, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)
