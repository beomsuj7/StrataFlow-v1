"""
KIS WebSocket 구독 레지스트리.

모든 WebSocket 실시간 데이터 유형을 등록하고
카테고리별로 구독 함수를 제공합니다.

Usage:
    from shared.clients.kis.ws_registry import WS_REGISTRY, get_ws_function

    # 특정 구독 유형 조회
    func = get_ws_function("domestic_stock", "ccnl_krx")

    # 카테고리별 전체 목록
    for name, info in WS_REGISTRY["domestic_stock"].items():
        print(name, info["description"])
"""
from __future__ import annotations

from typing import Any, Callable

from shared.clients.kis.functions import domestic_stock_functions_ws as ds_ws
from shared.clients.kis.functions import overseas_stock_functions_ws as os_ws
from shared.clients.kis.functions import domestic_futureoption_functions_ws as df_ws
from shared.clients.kis.functions import overseas_futureoption_functions_ws as of_ws
from shared.clients.kis.functions import elw_functions_ws as elw_ws
from shared.clients.kis.functions import etfetn_functions_ws as etf_ws
from shared.clients.kis.functions import domestic_bond_functions_ws as bond_ws


WS_REGISTRY: dict[str, dict[str, dict[str, Any]]] = {
    # ======================================
    # 국내주식 (25 functions)
    # ======================================
    "domestic_stock": {
        "ccnl_krx": {"func": ds_ws.ccnl_krx, "description": "국내주식 실시간체결 (KRX)", "tr_id": "H0STCNT0"},
        "ccnl_nxt": {"func": ds_ws.ccnl_nxt, "description": "국내주식 실시간체결 (NXT)", "tr_id": "H0NXCNT0"},
        "ccnl_total": {"func": ds_ws.ccnl_total, "description": "국내주식 실시간체결 (통합)", "tr_id": "H0UNCNT0"},
        "ccnl_notice": {"func": ds_ws.ccnl_notice, "description": "국내주식 실시간체결통보", "tr_id": "H0STCNI0"},
        "asking_price_krx": {"func": ds_ws.asking_price_krx, "description": "국내주식 실시간호가 (KRX)", "tr_id": "H0STASP0"},
        "asking_price_nxt": {"func": ds_ws.asking_price_nxt, "description": "국내주식 실시간호가 (NXT)", "tr_id": "H0NXASP0"},
        "asking_price_total": {"func": ds_ws.asking_price_total, "description": "국내주식 실시간호가 (통합)", "tr_id": "H0UNASP0"},
        "exp_ccnl_krx": {"func": ds_ws.exp_ccnl_krx, "description": "국내주식 실시간예상체결 (KRX)", "tr_id": "H0STANC0"},
        "exp_ccnl_nxt": {"func": ds_ws.exp_ccnl_nxt, "description": "국내주식 실시간예상체결 (NXT)", "tr_id": "H0NXANC0"},
        "exp_ccnl_total": {"func": ds_ws.exp_ccnl_total, "description": "국내주식 실시간예상체결 (통합)", "tr_id": "H0UNANC0"},
        "overtime_ccnl_krx": {"func": ds_ws.overtime_ccnl_krx, "description": "국내주식 시간외 실시간체결 (KRX)", "tr_id": "H0STOUP0"},
        "overtime_asking_price_krx": {"func": ds_ws.overtime_asking_price_krx, "description": "국내주식 시간외 실시간호가 (KRX)", "tr_id": "H0STOAA0"},
        "overtime_exp_ccnl_krx": {"func": ds_ws.overtime_exp_ccnl_krx, "description": "국내주식 시간외 실시간예상체결 (KRX)", "tr_id": "H0STOAC0"},
        "index_ccnl": {"func": ds_ws.index_ccnl, "description": "국내지수 실시간체결", "tr_id": "H0UPCNT0"},
        "index_exp_ccnl": {"func": ds_ws.index_exp_ccnl, "description": "국내지수 실시간예상체결", "tr_id": "H0UPANC0"},
        "index_program_trade": {"func": ds_ws.index_program_trade, "description": "국내지수 실시간프로그램매매", "tr_id": "H0UPPGM0"},
        "program_trade_krx": {"func": ds_ws.program_trade_krx, "description": "국내주식 실시간프로그램매매 (KRX)", "tr_id": "H0STPGM0"},
        "program_trade_nxt": {"func": ds_ws.program_trade_nxt, "description": "국내주식 실시간프로그램매매 (NXT)", "tr_id": "H0NXPGM0"},
        "program_trade_total": {"func": ds_ws.program_trade_total, "description": "국내주식 실시간프로그램매매 (통합)", "tr_id": "H0UNPGM0"},
        "member_krx": {"func": ds_ws.member_krx, "description": "국내주식 실시간회원사 (KRX)", "tr_id": "H0STMBC0"},
        "member_nxt": {"func": ds_ws.member_nxt, "description": "국내주식 실시간회원사 (NXT)", "tr_id": "H0NXMBC0"},
        "member_total": {"func": ds_ws.member_total, "description": "국내주식 실시간회원사 (통합)", "tr_id": "H0UNMBC0"},
        "market_status_krx": {"func": ds_ws.market_status_krx, "description": "국내주식 장운영정보 (KRX)", "tr_id": "H0STMKO0"},
        "market_status_nxt": {"func": ds_ws.market_status_nxt, "description": "국내주식 장운영정보 (NXT)", "tr_id": "H0NXMKO0"},
        "market_status_total": {"func": ds_ws.market_status_total, "description": "국내주식 장운영정보 (통합)", "tr_id": "H0UNMKO0"},
    },

    # ======================================
    # 해외주식 (4 functions)
    # ======================================
    "overseas_stock": {
        "delayed_ccnl": {"func": os_ws.delayed_ccnl, "description": "해외주식 실시간지연체결", "tr_id": "HDFSCNT0"},
        "asking_price": {"func": os_ws.asking_price, "description": "해외주식 실시간호가", "tr_id": "HDFSASP0"},
        "delayed_asking_price_asia": {"func": os_ws.delayed_asking_price_asia, "description": "해외주식 지연호가(아시아)", "tr_id": "HDFSASP1"},
        "ccnl_notice": {"func": os_ws.ccnl_notice, "description": "해외주식 실시간체결통보", "tr_id": "H0GSCNI0"},
    },

    # ======================================
    # 국내선물옵션 (20 functions)
    # ======================================
    "domestic_futureoption": {
        "index_futures_ccnl": {"func": df_ws.index_futures_realtime_conclusion, "description": "지수선물 실시간체결", "tr_id": "H0IFCNT0"},
        "index_futures_asking": {"func": df_ws.index_futures_realtime_quote, "description": "지수선물 실시간호가", "tr_id": "H0IFASP0"},
        "index_option_ccnl": {"func": df_ws.index_option_realtime_conclusion, "description": "지수옵션 실시간체결", "tr_id": "H0IOCNT0"},
        "index_option_asking": {"func": df_ws.index_option_realtime_quote, "description": "지수옵션 실시간호가", "tr_id": "H0IOASP0"},
        "stock_futures_ccnl": {"func": df_ws.stock_futures_realtime_conclusion, "description": "주식선물 실시간체결", "tr_id": "H0SFCNT0"},
        "stock_futures_asking": {"func": df_ws.stock_futures_realtime_quote, "description": "주식선물 실시간호가", "tr_id": "H0SFASP0"},
        "stock_option_ccnl": {"func": df_ws.stock_option_ccnl, "description": "주식옵션 실시간체결", "tr_id": "H0SOCNT0"},
        "stock_option_asking": {"func": df_ws.stock_option_asking_price, "description": "주식옵션 실시간호가", "tr_id": "H0SOASP0"},
        "commodity_futures_ccnl": {"func": df_ws.commodity_futures_realtime_conclusion, "description": "상품선물 실시간체결", "tr_id": "H0CFCNT0"},
        "commodity_futures_asking": {"func": df_ws.commodity_futures_realtime_quote, "description": "상품선물 실시간호가", "tr_id": "H0CFASP0"},
        "fuopt_ccnl_notice": {"func": df_ws.fuopt_ccnl_notice, "description": "선물옵션 실시간체결통보", "tr_id": "H0IFCNI0"},
        "futures_exp_ccnl": {"func": df_ws.futures_exp_ccnl, "description": "주식선물 실시간예상체결", "tr_id": "H0SFANC0"},
        "option_exp_ccnl": {"func": df_ws.option_exp_ccnl, "description": "옵션 실시간예상체결", "tr_id": "H0SOANC0"},
        "krx_ngt_futures_ccnl": {"func": df_ws.krx_ngt_futures_ccnl, "description": "KRX 야간선물 실시간체결", "tr_id": "H0NFCNT0"},
        "krx_ngt_futures_asking": {"func": df_ws.krx_ngt_futures_asking_price, "description": "KRX 야간선물 실시간호가", "tr_id": "H0NFASP0"},
        "krx_ngt_futures_notice": {"func": df_ws.krx_ngt_futures_ccnl_notice, "description": "KRX 야간선물 체결통보", "tr_id": "H0NFCNI0"},
        "krx_ngt_option_ccnl": {"func": df_ws.krx_ngt_option_ccnl, "description": "KRX 야간옵션 실시간체결", "tr_id": "H0NOCNT0"},
        "krx_ngt_option_asking": {"func": df_ws.krx_ngt_option_asking_price, "description": "KRX 야간옵션 실시간호가", "tr_id": "H0NOASP0"},
        "krx_ngt_option_exp_ccnl": {"func": df_ws.krx_ngt_option_exp_ccnl, "description": "KRX 야간옵션 예상체결", "tr_id": "H0NOANC0"},
        "krx_ngt_option_notice": {"func": df_ws.krx_ngt_option_notice, "description": "KRX 야간옵션 체결통보", "tr_id": "H0NOCNI0"},
    },

    # ======================================
    # 해외선물옵션 (4 functions)
    # ======================================
    "overseas_futureoption": {
        "ccnl": {"func": of_ws.ccnl, "description": "해외선물옵션 실시간체결", "tr_id": "HDFFF020"},
        "asking_price": {"func": of_ws.asking_price, "description": "해외선물옵션 실시간호가", "tr_id": "HDFFF010"},
        "ccnl_notice": {"func": of_ws.ccnl_notice, "description": "해외선물옵션 실시간체결통보", "tr_id": "HDFFF2C0"},
        "order_notice": {"func": of_ws.order_notice, "description": "해외선물옵션 주문통보", "tr_id": "HDFFF3C0"},
    },

    # ======================================
    # ELW (3 functions)
    # ======================================
    "elw": {
        "ccnl": {"func": elw_ws.elw_ccnl, "description": "ELW 실시간체결", "tr_id": "H0EWCNT0"},
        "asking_price": {"func": elw_ws.elw_asking_price, "description": "ELW 실시간호가", "tr_id": "H0EWASP0"},
        "exp_ccnl": {"func": elw_ws.elw_exp_ccnl, "description": "ELW 실시간예상체결", "tr_id": "H0EWANC0"},
    },

    # ======================================
    # ETF/ETN (1 function)
    # ======================================
    "etf": {
        "nav_trend": {"func": etf_ws.etf_nav_trend, "description": "ETF NAV추이", "tr_id": "H0STNAV0"},
    },

    # ======================================
    # 채권 (3 functions)
    # ======================================
    "bond": {
        "ccnl": {"func": bond_ws.bond_ccnl, "description": "일반채권 실시간체결", "tr_id": "H0BJCNT0"},
        "asking_price": {"func": bond_ws.bond_asking_price, "description": "일반채권 실시간호가", "tr_id": "H0BJASP0"},
        "index_ccnl": {"func": bond_ws.bond_index_ccnl, "description": "채권지수 실시간체결", "tr_id": "H0BICNT0"},
    },
}


def get_ws_function(category: str, name: str) -> Callable | None:
    """카테고리와 이름으로 WS 구독 함수를 조회."""
    entry = WS_REGISTRY.get(category, {}).get(name)
    return entry["func"] if entry else None


def get_all_ws_types() -> list[dict[str, str]]:
    """모든 WS 구독 유형을 반환 (API 문서용)."""
    result = []
    for category, entries in WS_REGISTRY.items():
        for name, info in entries.items():
            result.append({
                "category": category,
                "name": name,
                "description": info["description"],
                "tr_id": info["tr_id"],
            })
    return result
