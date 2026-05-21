"""
KIS Corporate Action Collector (shared)

Provides ``KISCorporateActionCollector`` -- a thin wrapper over the KIS
``ksdinfo_*`` OpenAPI functions that returns plain ``List[Dict]`` results.

This module lives under ``shared`` so that both backend and crawler services
can use it without cross-service imports.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List

from shared.core.logger import get_logger

logger = get_logger(__name__)


class KISCorporateActionCollector:
    """Collect corporate action data from KIS OpenAPI (KSD Info).

    Uses 12 ``ksdinfo_*`` functions from ``domestic_stock_functions``
    to get authoritative data directly from the Korea Securities Depository.
    """

    @staticmethod
    async def fetch_dividend(symbol: str) -> List[Dict[str, Any]]:
        """배당 정보 (KIS ksdinfo_dividend, tr_id: HHKDB669102C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_dividend, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_dividend failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_bonus_issue(symbol: str) -> List[Dict[str, Any]]:
        """무상증자 정보 (KIS ksdinfo_bonus_issue, tr_id: HHKDB669101C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_bonus_issue, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_bonus_issue failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_paidin_capin(symbol: str) -> List[Dict[str, Any]]:
        """유상증자 정보 (KIS ksdinfo_paidin_capin, tr_id: HHKDB669100C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_paidin_capin, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_paidin_capin failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_merger_split(symbol: str) -> List[Dict[str, Any]]:
        """합병/분할 정보 (KIS ksdinfo_merger_split, tr_id: HHKDB669104C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_merger_split, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_merger_split failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_cap_decrease(symbol: str) -> List[Dict[str, Any]]:
        """감자 정보 (KIS ksdinfo_cap_dcrs, tr_id: HHKDB669106C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_cap_dcrs, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_cap_dcrs failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_reverse_split(symbol: str) -> List[Dict[str, Any]]:
        """주식병합 정보 (KIS ksdinfo_rev_split, tr_id: HHKDB669105C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_rev_split, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_rev_split failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_shareholder_meeting(symbol: str) -> List[Dict[str, Any]]:
        """주주총회 정보 (KIS ksdinfo_sharehld_meet, tr_id: HHKDB669111C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_sharehld_meet, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_sharehld_meet failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_public_offering(symbol: str) -> List[Dict[str, Any]]:
        """공모 정보 (KIS ksdinfo_pub_offer, tr_id: HHKDB669108C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_pub_offer, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_pub_offer failed for %s: %s", symbol, exc)
        return []

    @classmethod
    async def fetch_all(cls, symbol: str) -> Dict[str, List[Dict[str, Any]]]:
        """Fetch all corporate action data from KIS for a given symbol."""
        return {
            "dividend": await cls.fetch_dividend(symbol),
            "bonus_issue": await cls.fetch_bonus_issue(symbol),
            "paid_in_capital": await cls.fetch_paidin_capin(symbol),
            "merger_split": await cls.fetch_merger_split(symbol),
            "capital_decrease": await cls.fetch_cap_decrease(symbol),
            "reverse_split": await cls.fetch_reverse_split(symbol),
            "shareholder_meeting": await cls.fetch_shareholder_meeting(symbol),
            "public_offering": await cls.fetch_public_offering(symbol),
        }
