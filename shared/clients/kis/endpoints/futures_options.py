"""
KIS OpenAPI Futures / Options Endpoints (Async Wrapper)
========================================================

Async wrappers for domestic and overseas futures/options functions.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)


class DomesticFuturesEndpoints:
    """Async wrappers for ``domestic_futureoption_functions`` (23 functions)."""

    @staticmethod
    async def get_price(symbol: str) -> Optional[Dict[str, Any]]:
        """선물/옵션 현재가 (fo_inquire_price)."""
        try:
            from shared.clients.kis.functions import domestic_futureoption_functions as dff
            from shared.clients.kis.functions import kis_auth as ka

            output1, _, _ = await asyncio.to_thread(
                dff.inquire_price,
                fid_cond_mrkt_div_code="F",
                fid_input_iscd=symbol,
                env_dv=settings.kis_env_dv,
            )
            ka.smart_sleep()
            if output1 is not None and not output1.empty:
                return output1.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS FO price failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def get_daily_price(symbol: str) -> List[Dict[str, Any]]:
        """선물/옵션 일별 시세 (fo_inquire_daily_price)."""
        try:
            from shared.clients.kis.functions import domestic_futureoption_functions as dff
            from shared.clients.kis.functions import kis_auth as ka

            _, df = await asyncio.to_thread(
                dff.inquire_daily_fuopchartprice,
                fid_cond_mrkt_div_code="F",
                fid_input_iscd=symbol,
                fid_input_date_1="",
                fid_input_date_2="",
                fid_period_div_code="D",
                env_dv=settings.kis_env_dv,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS FO daily price failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def get_asking_price(symbol: str) -> Optional[Dict[str, Any]]:
        """선물/옵션 호가 (fo_inquire_asking_price)."""
        try:
            from shared.clients.kis.functions import domestic_futureoption_functions as dff
            from shared.clients.kis.functions import kis_auth as ka

            output1, _ = await asyncio.to_thread(
                dff.inquire_asking_price,
                fid_cond_mrkt_div_code="F",
                fid_input_iscd=symbol,
                env_dv=settings.kis_env_dv,
            )
            ka.smart_sleep()
            if output1 is not None and not output1.empty:
                return output1.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS FO asking price failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def place_order(
        symbol: str, side: str, qty: int, price: str = "0",
        order_type: str = "01",
    ) -> Optional[Dict[str, Any]]:
        """선물/옵션 주문 (fo_order)."""
        try:
            from shared.clients.kis.functions import domestic_futureoption_functions as dff
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(
                dff.fo_order_cash, pdno=symbol, qty=str(qty),
                unpr=price, ord_dvsn=order_type,
                sll_type="01" if side == "SELL" else "",
            )
            ka.smart_sleep()
            return result
        except Exception as exc:
            logger.warning("KIS FO order failed for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def get_balance() -> List[Dict[str, Any]]:
        """선물/옵션 잔고 (fo_inquire_balance)."""
        try:
            from shared.clients.kis.functions import domestic_futureoption_functions as dff
            from shared.clients.kis.functions import kis_auth as ka

            from shared.core.config import settings

            df, _ = await asyncio.to_thread(
                dff.inquire_balance,
                env_dv=settings.kis_env_dv,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                mgna_dvsn="01",
                excc_stat_cd="1",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS FO balance failed: %s", exc)
        return []

    @staticmethod
    async def get_ccld() -> List[Dict[str, Any]]:
        """선물/옵션 체결내역 (fo_inquire_ccld)."""
        try:
            from shared.clients.kis.functions import domestic_futureoption_functions as dff
            from shared.clients.kis.functions import kis_auth as ka

            from shared.core.config import settings
            from datetime import datetime

            today = datetime.now().strftime("%Y%m%d")
            df, _ = await asyncio.to_thread(
                dff.inquire_ccnl,
                env_dv=settings.kis_env_dv,
                cano=settings.kis_cano,
                acnt_prdt_cd=settings.kis_account_product_code,
                strt_ord_dt=today,
                end_ord_dt=today,
                sll_buy_dvsn_cd="00",
                ccld_nccs_dvsn="00",
                sort_sqn="DS",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS FO ccld failed: %s", exc)
        return []


class OverseasFuturesEndpoints:
    """Async wrappers for ``overseas_futureoption_functions`` (31 functions)."""

    @staticmethod
    async def get_price(exchange: str, symbol: str) -> Optional[Dict[str, Any]]:
        """해외선물 현재가."""
        try:
            from shared.clients.kis.functions import overseas_futureoption_functions as off
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(off.fo_inquire_price, excd=exchange, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS overseas FO price failed for %s:%s: %s", exchange, symbol, exc)
        return None

    @staticmethod
    async def get_daily_price(exchange: str, symbol: str) -> List[Dict[str, Any]]:
        """해외선물 일별 시세."""
        try:
            from shared.clients.kis.functions import overseas_futureoption_functions as off
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(off.fo_inquire_daily_price, excd=exchange, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas FO daily price failed for %s:%s: %s", exchange, symbol, exc)
        return []

    @staticmethod
    async def place_order(
        exchange: str, symbol: str, side: str, qty: int, price: str = "0",
    ) -> Optional[Dict[str, Any]]:
        """해외선물 주문."""
        try:
            from shared.clients.kis.functions import overseas_futureoption_functions as off
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(
                off.fo_order, excd=exchange, pdno=symbol,
                qty=str(qty), unpr=price,
                sll_type="01" if side == "SELL" else "",
            )
            ka.smart_sleep()
            return result
        except Exception as exc:
            logger.warning("KIS overseas FO order failed for %s:%s: %s", exchange, symbol, exc)
        return None

    @staticmethod
    async def get_balance() -> List[Dict[str, Any]]:
        """해외선물 잔고."""
        try:
            from shared.clients.kis.functions import overseas_futureoption_functions as off
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(off.fo_inquire_balance)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS overseas FO balance failed: %s", exc)
        return []
