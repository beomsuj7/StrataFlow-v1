"""
KIS OpenAPI Domestic Bond Endpoints (Async Wrapper)
=====================================================

Async wrappers around ``domestic_bond_functions`` (15 functions).
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)


class BondEndpoints:
    """Async wrappers for KIS domestic bond functions."""

    @staticmethod
    async def get_price(bond_code: str) -> Optional[Dict[str, Any]]:
        """채권 현재가 (bond_inquire_price)."""
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dbf.inquire_price,
                fid_cond_mrkt_div_code="B",
                fid_input_iscd=bond_code,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS bond price failed for %s: %s", bond_code, exc)
        return None

    @staticmethod
    async def get_daily_price(bond_code: str) -> List[Dict[str, Any]]:
        """채권 일별 시세 (bond_inquire_daily_price)."""
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dbf.inquire_daily_price,
                fid_cond_mrkt_div_code="B",
                fid_input_iscd=bond_code,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS bond daily price failed for %s: %s", bond_code, exc)
        return []

    @staticmethod
    async def search(keyword: str = "") -> List[Dict[str, Any]]:
        """채권 종목 검색 (bond_search)."""
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dbf.search_bond_info, pdno=keyword, prdt_type_cd="302")
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS bond search failed: %s", exc)
        return []

    @staticmethod
    async def place_order(
        bond_code: str, qty: int, price: str, side: str = "BUY",
    ) -> Optional[Dict[str, Any]]:
        """채권 주문 (bond_order_cash)."""
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(
                dbf.bond_order_cash,
                pdno=bond_code, qty=str(qty), unpr=price,
                sll_type="01" if side == "SELL" else "",
            )
            ka.smart_sleep()
            return result
        except Exception as exc:
            logger.warning("KIS bond order failed for %s: %s", bond_code, exc)
        return None

    @staticmethod
    async def get_balance() -> List[Dict[str, Any]]:
        """채권 잔고 (bond_inquire_balance)."""
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            from shared.core.config import settings

            df = await asyncio.to_thread(
                dbf.inquire_balance,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS bond balance failed: %s", exc)
        return []
