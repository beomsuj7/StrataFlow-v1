"""
Financial Statements Data Sync Collector
==========================================

Fetches financial statement data from KIS OpenAPI
so that backend/stock_service can serve authoritative financial ratios
and the tradingbot screener can filter by fundamentals.

KIS Functions used:
  - ``finance_balance_sheet``    (tr_id: FHKST66430300) — 재무제표 대차대조표
  - ``finance_income_statement`` (tr_id: FHKST66430200) — 재무제표 손익계산서
  - ``finance_growth_ratio``     (tr_id: FHKST66430800) — 성장성 비율
  - ``finance_profit_ratio``     (tr_id: FHKST66430500) — 수익성 비율
  - ``finance_stability_ratio``  (tr_id: FHKST66430600) — 안정성 비율
"""
from __future__ import annotations

import asyncio
from typing import List, Dict, Any

from shared.core.logger import get_logger

logger = get_logger(__name__)


class KISFinancialDataCollector:
    """Collect financial statement data from KIS OpenAPI."""

    @staticmethod
    async def fetch_balance_sheet(symbol: str) -> List[Dict[str, Any]]:
        """재무제표 대차대조표 (tr_id: FHKST66430300)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.finance_balance_sheet, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS finance_balance_sheet failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_income_statement(symbol: str) -> List[Dict[str, Any]]:
        """재무제표 손익계산서 (tr_id: FHKST66430200)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.finance_income_statement, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS finance_income_statement failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_growth_ratio(symbol: str) -> List[Dict[str, Any]]:
        """성장성 비율 (tr_id: FHKST66430800)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.finance_growth_ratio, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS finance_growth_ratio failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_profit_ratio(symbol: str) -> List[Dict[str, Any]]:
        """수익성 비율 (tr_id: FHKST66430500)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.finance_profit_ratio, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS finance_profit_ratio failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_stability_ratio(symbol: str) -> List[Dict[str, Any]]:
        """안정성 비율 (tr_id: FHKST66430600)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.finance_stability_ratio, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS finance_stability_ratio failed for %s: %s", symbol, exc)
        return []

    @classmethod
    async def fetch_all(cls, symbol: str) -> Dict[str, List[Dict[str, Any]]]:
        """Fetch all financial data for a symbol."""
        return {
            "balance_sheet": await cls.fetch_balance_sheet(symbol),
            "income_statement": await cls.fetch_income_statement(symbol),
            "growth_ratio": await cls.fetch_growth_ratio(symbol),
            "profit_ratio": await cls.fetch_profit_ratio(symbol),
            "stability_ratio": await cls.fetch_stability_ratio(symbol),
        }
