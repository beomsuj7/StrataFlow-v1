"""
KIS OpenAPI Overseas Stock Endpoints (Async Wrapper)
=====================================================

Provides async methods that delegate to the synchronous
``overseas_stock_functions`` module via ``asyncio.to_thread``.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)


class OverseasStockEndpoints:
    """Async wrappers around ``overseas_stock_functions`` (45 functions)."""

    # ------------------------------------------------------------------
    # Price / Quote
    # ------------------------------------------------------------------

    @staticmethod
    async def get_price(exchange: str, symbol: str) -> Optional[Dict[str, Any]]:
        """해외주식 현재체결가 (inquire_price, tr_id: HHDFS00000300)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(osf.inquire_price, excd=exchange, symb=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS overseas inquire_price failed for %s:%s: %s", exchange, symbol, exc)
        return None

    @staticmethod
    async def get_daily_price(
        exchange: str, symbol: str, period: str = "D", count: int = 30,
    ) -> List[Dict[str, Any]]:
        """해외주식 기간별 시세 (inquire_daily_price, tr_id: HHDFS76240000)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            _, df = await asyncio.to_thread(
                osf.dailyprice,
                auth="",
                excd=osf._normalize_excd(exchange),
                symb=symbol,
                gubn="0",
                bymd="",
                modp="0",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas daily_price failed for %s:%s: %s", exchange, symbol, exc)
        return []

    @staticmethod
    async def get_asking_price(exchange: str, symbol: str) -> Optional[Dict[str, Any]]:
        """해외주식 호가 (inquire_asking_price)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(osf.inquire_asking_price, excd=exchange, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS overseas asking_price failed for %s:%s: %s", exchange, symbol, exc)
        return None

    @staticmethod
    async def get_condition_search(
        exchange: str, **kwargs,
    ) -> List[Dict[str, Any]]:
        """해외주식 조건검색 (inquire_condition_search)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(osf.inquire_condition_search, excd=exchange, **kwargs)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas condition_search failed: %s", exc)
        return []

    # ------------------------------------------------------------------
    # Trading
    # ------------------------------------------------------------------

    @staticmethod
    async def place_order(
        exchange: str, symbol: str, side: str, qty: int, price: str = "0",
        order_type: str = "00",
    ) -> Optional[Dict[str, Any]]:
        """해외주식 주문 (order_cash)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(
                osf.order_cash,
                excd=exchange, pdno=symbol, ord_dvsn=order_type,
                qty=str(qty), unpr=price, sll_type="01" if side == "SELL" else "",
            )
            ka.smart_sleep()
            return result
        except Exception as exc:
            logger.warning("KIS overseas order failed for %s:%s: %s", exchange, symbol, exc)
        return None

    @staticmethod
    async def cancel_order(
        exchange: str, order_no: str, symbol: str, qty: int,
    ) -> Optional[Dict[str, Any]]:
        """해외주식 주문 정정/취소 (order_rvsecncl)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(
                osf.order_rvsecncl,
                excd=exchange, orgn_odno=order_no, pdno=symbol,
                rvse_cncl_dvsn_cd="02", qty=str(qty), unpr="0",
            )
            ka.smart_sleep()
            return result
        except Exception as exc:
            logger.warning("KIS overseas cancel failed for %s: %s", order_no, exc)
        return None

    # ------------------------------------------------------------------
    # Account / Balance
    # ------------------------------------------------------------------

    @staticmethod
    async def get_balance() -> List[Dict[str, Any]]:
        """해외주식 잔고 조회 (inquire_balance)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            from shared.core.config import settings

            df, _ = await asyncio.to_thread(
                osf.inquire_balance,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                ovrs_excg_cd="NASD",
                tr_crcy_cd="USD",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas balance failed: %s", exc)
        return []

    @staticmethod
    async def get_buyable_amount(exchange: str, symbol: str) -> Optional[Dict[str, Any]]:
        """해외주식 매수가능금액 (inquire_psamount)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            from shared.core.config import settings

            result = await asyncio.to_thread(
                osf.inquire_psamount,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                ovrs_excg_cd=exchange,
                ovrs_ord_unpr="1",
                item_cd=symbol,
            )
            ka.smart_sleep()
            if result is not None and hasattr(result, "to_dict"):
                return result.to_dict(orient="records")[0] if not result.empty else None
            return result
        except Exception as exc:
            logger.warning("KIS overseas psamount failed for %s:%s: %s", exchange, symbol, exc)
        return None

    @staticmethod
    async def get_period_profit() -> List[Dict[str, Any]]:
        """해외주식 기간손익 (inquire_period_profit)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(osf.inquire_period_profit)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas period_profit failed: %s", exc)
        return []

    @staticmethod
    async def get_settlement_list() -> List[Dict[str, Any]]:
        """해외주식 결제기준 잔고 (inquire_settle)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(osf.inquire_settle)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas settle failed: %s", exc)
        return []

    @staticmethod
    async def get_ccld(
        start_date: str = "", end_date: str = "",
    ) -> List[Dict[str, Any]]:
        """해외주식 체결내역 (inquire_ccld)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                osf.inquire_ccld, stdt=start_date, eddt=end_date,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas ccld failed: %s", exc)
        return []

    @staticmethod
    async def get_nccs() -> List[Dict[str, Any]]:
        """해외주식 미체결내역 (inquire_nccs)."""
        try:
            from shared.clients.kis.functions import overseas_stock_functions as osf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(osf.inquire_nccs)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas nccs failed: %s", exc)
        return []
