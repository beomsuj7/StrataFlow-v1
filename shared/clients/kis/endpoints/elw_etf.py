"""
KIS OpenAPI ELW / ETF / ETN Endpoints (Async Wrapper)
======================================================

Async wrappers for ELW (21 functions) and ETF/ETN (5 functions).
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)


# ======================================================================
# ELW Endpoints
# ======================================================================

class ELWEndpoints:
    """Async wrappers for ``elw_functions`` (21 functions)."""

    @staticmethod
    async def get_price(symbol: str) -> Optional[Dict[str, Any]]:
        """ELW 현재가 (elw_inquire_price)."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.inquire_elw_price,
                fid_cond_mrkt_div_code="W",
                fid_input_iscd=symbol,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS ELW price failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def get_daily_price(symbol: str) -> List[Dict[str, Any]]:
        """ELW 일별 시세 (elw_inquire_daily_price)."""
        try:
            from shared.clients.kis.functions import elw_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.elw_inquire_daily_price, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ELW daily price failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def get_asking_price(symbol: str) -> Optional[Dict[str, Any]]:
        """ELW 호가 (elw_inquire_asking_price)."""
        try:
            from shared.clients.kis.functions import elw_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.elw_inquire_asking_price, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS ELW asking price failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def get_greeks(symbol: str) -> Optional[Dict[str, Any]]:
        """ELW 그리스 지표 (elw_greeks)."""
        try:
            from shared.clients.kis.functions import elw_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.elw_greeks, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS ELW greeks failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def search(underlying: str = "") -> List[Dict[str, Any]]:
        """ELW 종목 검색 (elw_search)."""
        try:
            from shared.clients.kis.functions import elw_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.elw_search, underlying=underlying)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ELW search failed: %s", exc)
        return []

    @staticmethod
    async def get_volume_rank() -> List[Dict[str, Any]]:
        """ELW 거래량 순위 (elw_volume_rank)."""
        try:
            from shared.clients.kis.functions import elw_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.elw_volume_rank)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ELW volume rank failed: %s", exc)
        return []


# ======================================================================
# ETF / ETN Endpoints
# ======================================================================

class ETFETNEndpoints:
    """Async wrappers for ``etfetn_functions`` (5 functions)."""

    @staticmethod
    async def get_price(symbol: str) -> Optional[Dict[str, Any]]:
        """ETF/ETN 현재가."""
        try:
            from shared.clients.kis.functions import etfetn_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.inquire_price, fid_cond_mrkt_div_code="J", fid_input_iscd=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS ETF/ETN price failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def get_daily_price(symbol: str) -> List[Dict[str, Any]]:
        """ETF/ETN 일별 시세."""
        try:
            from shared.clients.kis.functions import etfetn_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.etfetn_inquire_daily_price, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ETF/ETN daily price failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def get_nav(symbol: str) -> Optional[Dict[str, Any]]:
        """ETF/ETN NAV 조회."""
        try:
            from shared.clients.kis.functions import etfetn_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.etfetn_nav, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS ETF/ETN NAV failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def get_component_stocks(symbol: str) -> List[Dict[str, Any]]:
        """ETF 구성종목 조회."""
        try:
            from shared.clients.kis.functions import etfetn_functions as ef
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(ef.etfetn_component_stocks, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ETF component stocks failed for %s: %s", symbol, exc)
        return []
