"""
KIS Domestic Bond API — Full Endpoints
All functions from domestic_bond_functions.py
"""
from __future__ import annotations

import asyncio
from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead, RequireTrade

logger = get_logger(__name__)

router = APIRouter(prefix="/kis/bond", tags=["KIS Bond"])


async def _call(func, **kw):
    from shared.clients.kis.functions import kis_auth as ka
    df = await asyncio.to_thread(func, **kw)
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

@router.get("/{bond_code}/price-full", summary="채권 현재가 상세", dependencies=[Depends(RequireRead())])
async def bond_price_full(bond_code: str):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call_one(dbf.inquire_price, fid_cond_mrkt_div_code="B", fid_input_iscd=bond_code)


@router.get("/{bond_code}/asking", summary="채권 호가", dependencies=[Depends(RequireRead())])
async def bond_asking(bond_code: str):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.inquire_asking_price, fid_cond_mrkt_div_code="B", fid_input_iscd=bond_code)


@router.get("/{bond_code}/daily-full", summary="채권 일별 시세 상세", dependencies=[Depends(RequireRead())])
async def bond_daily_full(bond_code: str):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.inquire_daily_price, fid_cond_mrkt_div_code="B", fid_input_iscd=bond_code)


@router.get("/{bond_code}/daily-chart", summary="채권 일별 차트", dependencies=[Depends(RequireRead())])
async def bond_daily_chart(bond_code: str):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.inquire_daily_itemchartprice, fid_cond_mrkt_div_code="B", fid_input_iscd=bond_code)


@router.get("/{bond_code}/issue-info", summary="채권 발행정보", dependencies=[Depends(RequireRead())])
async def bond_issue_info(bond_code: str):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.issue_info, bond_code=bond_code)


@router.get("/{bond_code}/avg-unit", summary="채권 평균단가", dependencies=[Depends(RequireRead())])
async def bond_avg_unit(bond_code: str):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.avg_unit, bond_code=bond_code)


@router.get("/search-full", summary="채권 검색 상세", dependencies=[Depends(RequireRead())])
async def bond_search_full(keyword: str = Query("")):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.search_bond_info, pdno=keyword, prdt_type_cd="302")


# ======================================================================
# Account / Trading
# ======================================================================

@router.get("/balance", summary="채권 잔고", dependencies=[Depends(RequireTrade())])
async def bond_balance():
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    from shared.core.config import settings
    return await _call(dbf.inquire_balance, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/ccnl", summary="채권 체결 내역", dependencies=[Depends(RequireTrade())])
async def bond_ccnl():
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    from shared.core.config import settings
    return await _call(dbf.inquire_ccnl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/daily-ccld", summary="채권 일별 체결", dependencies=[Depends(RequireTrade())])
async def bond_daily_ccld():
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    from shared.core.config import settings
    return await _call(dbf.inquire_daily_ccld, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/orderable", summary="채권 주문가능", dependencies=[Depends(RequireTrade())])
async def bond_orderable():
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    from shared.core.config import settings
    return await _call(dbf.inquire_psbl_order, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.get("/cancel-available", summary="채권 정정/취소 가능", dependencies=[Depends(RequireTrade())])
async def bond_cancel_available():
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    from shared.core.config import settings
    return await _call(dbf.inquire_psbl_rvsecncl, cano=settings.kis_cano, acnt_prdt_cd=settings.kis_account_product_code)


@router.post("/buy", summary="채권 매수", dependencies=[Depends(RequireTrade())])
async def bond_buy(bond_code: str = Query(...), qty: int = Query(...), price: int = Query(0)):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.buy, bond_code=bond_code, qty=str(qty), unpr=str(price))


@router.post("/sell", summary="채권 매도", dependencies=[Depends(RequireTrade())])
async def bond_sell(bond_code: str = Query(...), qty: int = Query(...), price: int = Query(0)):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.sell, bond_code=bond_code, qty=str(qty), unpr=str(price))


@router.post("/cancel", summary="채권 주문 취소", dependencies=[Depends(RequireTrade())])
async def bond_cancel(order_no: str = Query(...)):
    from shared.clients.kis.functions import domestic_bond_functions as dbf
    return await _call(dbf.order_rvsecncl, ord_no=order_no)
