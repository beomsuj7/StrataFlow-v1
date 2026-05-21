"""
Credit / Short-Selling Data Sync Collector
=============================================

Fetches credit-balance and short-sale data from KIS OpenAPI
so that backend services can expose margin-sentiment indicators
and the tradingbot can incorporate short-interest signals.

KIS Functions used:
  - ``credit_balance``          (tr_id: FHKST01010400) — 종목별 신용잔고
  - ``daily_credit_balance``    (tr_id: FHKST01010500) — 일자별 신용잔고 추이
  - ``daily_short_sale``        (tr_id: FHKST03010800) — 일자별 공매도 데이터
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import List, Dict, Any, Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)


class KISCreditDataCollector:
    """Collect credit-balance and short-sale data from KIS OpenAPI."""

    @staticmethod
    async def fetch_credit_balance(symbol: str) -> List[Dict[str, Any]]:
        """종목별 신용잔고 (tr_id: FHKST01010400)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.credit_balance, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS credit_balance failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_daily_credit_balance(symbol: str) -> List[Dict[str, Any]]:
        """일자별 신용잔고 추이 (tr_id: FHKST01010500)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.daily_credit_balance, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS daily_credit_balance failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_daily_short_sale(symbol: str) -> List[Dict[str, Any]]:
        """일자별 공매도 데이터 (tr_id: FHKST03010800)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.daily_short_sale, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS daily_short_sale failed for %s: %s", symbol, exc)
        return []

    @classmethod
    async def fetch_all(cls, symbol: str) -> Dict[str, List[Dict[str, Any]]]:
        """Fetch credit balance + short sale data for a symbol."""
        return {
            "credit_balance": await cls.fetch_credit_balance(symbol),
            "daily_credit_balance": await cls.fetch_daily_credit_balance(symbol),
            "daily_short_sale": await cls.fetch_daily_short_sale(symbol),
        }
