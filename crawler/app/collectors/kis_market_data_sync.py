"""
KIS Market Data Sync Collector
================================

Periodically fetches domestic stock ranking, investor trend, program trading,
and market-wide data from KIS OpenAPI and stores aggregated results in the
database so that backend services (market overview, AI insights, dashboard)
can serve fresh data without hitting KIS API on every request.

KIS Functions used:
  - ``fluctuation``               — 등락률 순위
  - ``volume_rank``               — 거래량 순위
  - ``market_cap``                — 시가총액 순위
  - ``near_new_highlow``          — 신고/신저가 근접
  - ``top_interest_stock``        — 관심종목 상위
  - ``inquire_investor``          — 종목별 투자자 매매동향
  - ``foreign_institution_total`` — 외국계 전체 매매동향
  - ``frgnmem_pchs_trend``        — 외국인 매수 추이
  - ``frgnmem_trade_trend``       — 외국인 매매 동향
  - ``comp_program_trade_today``  — 당일 프로그램매매
  - ``comp_program_trade_daily``  — 일별 프로그램매매
  - ``inquire_index_price``       — 지수 현재가 (KOSPI/KOSDAQ)
  - ``market_time``               — 장 운영시간
  - ``hts_top_view``              — HTS 인기종목
  - ``volume_power``              — 체결강도
  - ``inquire_asking_price_exp_ccn`` — 호가 (예상체결)
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)

# Module-level KIS auth flag — avoids redundant auth() calls within the
# same process lifetime while still ensuring auth is initialised.
_kis_auth_ok: bool = False


def _ensure_kis_auth() -> bool:
    """Initialise KIS auth if not already done.  Matches the pattern used by
    ``stock_price_sync`` and ``ohlcv_sync`` to avoid EGW02004 (demo key on
    real domain) or EGW00123 (expired token).
    """
    global _kis_auth_ok
    if _kis_auth_ok:
        return True
    try:
        from shared.clients.kis.functions import kis_auth as ka

        # Check if token is already valid
        try:
            token = ka.getTREnv().my_token
            if token:
                _kis_auth_ok = True
                return True
        except AttributeError:
            pass

        kis_mode = os.getenv("KIS_MODE", os.getenv("KIS_IS_REAL", "local"))
        if kis_mode.lower() in ("true", "1", "yes"):
            kis_mode = "real"
        elif kis_mode.lower() in ("false", "0", "no"):
            kis_mode = "paper"
        svr = "prod" if kis_mode == "real" else "vps"
        ka.auth(svr=svr)
        _kis_auth_ok = True
        logger.info("KIS auth (market-data-sync) OK -- server=%s", svr)
        return True
    except Exception as exc:
        logger.warning("KIS auth failed for market-data-sync: %s", exc)
        return False


class KISMarketDataCollector:
    """Collect market-wide ranking and investor data from KIS OpenAPI."""

    # ------------------------------------------------------------------
    # LS Fallback helper
    # ------------------------------------------------------------------

    @staticmethod
    async def _get_ls_client():
        """Get LS Securities client for fallback when KIS is unreachable."""
        try:
            from shared.clients.ls.client import get_ls_client
            return await get_ls_client()
        except Exception as exc:
            logger.debug("LS client unavailable for fallback: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Ranking
    # ------------------------------------------------------------------

    @staticmethod
    async def fetch_fluctuation_rank() -> List[Dict[str, Any]]:
        """등락률 순위 (상승+하락 종합)."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.fluctuation,
                fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="20170",
                fid_input_iscd="0000",
                fid_rank_sort_cls_code="0",
                fid_input_cnt_1="0",
                fid_prc_cls_code="0",
                fid_input_price_1="",
                fid_input_price_2="",
                fid_vol_cnt="",
                fid_trgt_cls_code="0",
                fid_trgt_exls_cls_code="0",
                fid_div_cls_code="0",
                fid_rsfl_rate1="",
                fid_rsfl_rate2="",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS fluctuation_rank failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for fluctuation_rank")
            return await ls.get_fluctuation_rank()
        return []

    @staticmethod
    async def fetch_volume_rank() -> List[Dict[str, Any]]:
        """거래량 순위."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.volume_rank,
                fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="20171",
                fid_input_iscd="0000",
                fid_div_cls_code="0",
                fid_blng_cls_code="0",
                fid_trgt_cls_code="0",
                fid_trgt_exls_cls_code="0",
                fid_input_price_1="",
                fid_input_price_2="",
                fid_vol_cnt="",
                fid_input_date_1="",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS volume_rank failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for volume_rank")
            return await ls.get_volume_rank()
        return []

    @staticmethod
    async def fetch_market_cap_rank() -> List[Dict[str, Any]]:
        """시가총액 순위."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.market_cap,
                fid_input_price_2="",
                fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="20174",
                fid_div_cls_code="0",
                fid_input_iscd="0000",
                fid_trgt_cls_code="0",
                fid_trgt_exls_cls_code="0",
                fid_input_price_1="",
                fid_vol_cnt="",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS market_cap failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for market_cap_rank")
            return await ls.get_market_cap_rank()
        return []

    @staticmethod
    async def fetch_near_new_highlow() -> List[Dict[str, Any]]:
        """신고/신저가 근접 종목."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.near_new_highlow,
                fid_aply_rang_vol="0",
                fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="20187",
                fid_div_cls_code="0",
                fid_input_cnt_1="0",
                fid_input_cnt_2="100",
                fid_prc_cls_code="0",
                fid_input_iscd="0000",
                fid_trgt_cls_code="0",
                fid_trgt_exls_cls_code="0",
                fid_aply_rang_prc_1="0",
                fid_aply_rang_prc_2="1000000",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS near_new_highlow failed: %s", exc)
        return []

    @staticmethod
    async def fetch_top_interest() -> List[Dict[str, Any]]:
        """관심종목 상위 (HTS 인기)."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.top_interest_stock,
                fid_input_iscd_2="000000",
                fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="20180",
                fid_input_iscd="0000",
                fid_trgt_cls_code="0",
                fid_trgt_exls_cls_code="0",
                fid_input_price_1="",
                fid_input_price_2="",
                fid_vol_cnt="",
                fid_div_cls_code="0",
                fid_input_cnt_1="1",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS top_interest_stock failed: %s", exc)
        return []

    @staticmethod
    async def fetch_hts_top_view() -> List[Dict[str, Any]]:
        """HTS 인기 종목."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.hts_top_view)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS hts_top_view failed: %s", exc)
        return []

    @staticmethod
    async def fetch_disparity_rank() -> List[Dict[str, Any]]:
        """이격도 순위."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            # disparity_rank does not exist in KIS API; skip
            df = None
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS disparity_rank failed: %s", exc)
        return []

    # ------------------------------------------------------------------
    # Investor / Foreign
    # ------------------------------------------------------------------

    @staticmethod
    async def fetch_foreign_institution_total() -> List[Dict[str, Any]]:
        """외국계 전체 매매동향."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.foreign_institution_total,
                fid_cond_mrkt_div_code="V",
                fid_cond_scr_div_code="16449",
                fid_input_iscd="0000",
                fid_div_cls_code="0",
                fid_rank_sort_cls_code="0",
                fid_etc_cls_code="0",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS foreign_institution_total failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for foreign_institution_total")
            return await ls.get_foreign_trading_rank()
        return []

    @staticmethod
    async def fetch_investor_daily_by_market() -> List[Dict[str, Any]]:
        """시장별 일별 투자자 매매동향."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            from datetime import datetime

            today = datetime.now().strftime("%Y%m%d")
            df = await asyncio.to_thread(
                dsf.inquire_investor_daily_by_market,
                fid_cond_mrkt_div_code="U",
                fid_input_iscd="0001",
                fid_input_date_1=today,
                fid_input_iscd_1="KSP",
                fid_input_date_2=today,
                fid_input_iscd_2="0001",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS investor_daily_by_market failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for investor_daily_by_market")
            result = await ls.get_investor_trading()
            return [result] if result else []
        return []

    @staticmethod
    async def fetch_investor_by_stock(symbol: str) -> List[Dict[str, Any]]:
        """종목별 투자자 매매동향."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka
            from shared.core.config import settings

            df = await asyncio.to_thread(
                dsf.inquire_investor,
                env_dv=settings.kis_env_dv,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS inquire_investor failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_foreign_pchs_trend() -> List[Dict[str, Any]]:
        """외국인 매수 추이."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.frgnmem_pchs_trend,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd="005930",
                fid_input_iscd_2="99999",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS frgnmem_pchs_trend failed: %s", exc)
        return []

    @staticmethod
    async def fetch_foreign_trade_trend() -> List[Dict[str, Any]]:
        """외국인 매매 동향."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(
                dsf.frgnmem_trade_trend,
                fid_cond_scr_div_code="20432",
                fid_cond_mrkt_div_code="J",
                fid_input_iscd="005930",
                fid_input_iscd_2="99999",
                fid_mrkt_cls_code="A",
                fid_vol_cnt="",
            )
            ka.smart_sleep()
            df1, df2 = result
            records = []
            if df1 is not None and not df1.empty:
                records.extend(df1.to_dict(orient="records"))
            if df2 is not None and not df2.empty:
                records.extend(df2.to_dict(orient="records"))
            return records
        except Exception as exc:
            logger.warning("KIS frgnmem_trade_trend failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for foreign_trade_trend")
            return await ls.get_foreign_trading_rank()
        return []

    # ------------------------------------------------------------------
    # Program Trading
    # ------------------------------------------------------------------

    @staticmethod
    async def fetch_program_trade_today() -> List[Dict[str, Any]]:
        """당일 프로그램매매."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.comp_program_trade_today,
                fid_cond_mrkt_div_code="J",
                fid_mrkt_cls_code="K",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS comp_program_trade_today failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for program_trade_today")
            result = await ls.get_program_trading()
            return [result] if result else []
        return []

    @staticmethod
    async def fetch_program_trade_daily() -> List[Dict[str, Any]]:
        """일별 프로그램매매."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.comp_program_trade_daily,
                fid_cond_mrkt_div_code="J",
                fid_mrkt_cls_code="K",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS comp_program_trade_daily failed: %s", exc)

        # LS Fallback
        ls = await KISMarketDataCollector._get_ls_client()
        if ls:
            logger.info("Falling back to LS for program_trade_daily")
            result = await ls.get_program_trading()
            return [result] if result else []
        return []

    @staticmethod
    async def fetch_investor_program_trade_today() -> List[Dict[str, Any]]:
        """투자자별 프로그램매매 당일."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.investor_program_trade_today)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS investor_program_trade_today failed: %s", exc)
        return []

    # ------------------------------------------------------------------
    # Index / Market Info
    # ------------------------------------------------------------------

    @staticmethod
    async def fetch_index_price(index_code: str = "0001") -> Optional[Dict[str, Any]]:
        """지수 현재가 (KOSPI=0001, KOSDAQ=1001)."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.inquire_index_price,
                fid_cond_mrkt_div_code="U",
                fid_input_iscd=index_code,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS index_price failed for %s: %s", index_code, exc)
        return None

    @staticmethod
    async def fetch_market_time() -> Optional[Dict[str, Any]]:
        """장 운영시간 조회."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.market_time)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS market_time failed: %s", exc)
        return None

    @staticmethod
    async def fetch_market_funds() -> List[Dict[str, Any]]:
        """시장 자금 동향."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.mktfunds)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS mktfunds failed: %s", exc)
        return []

    # ------------------------------------------------------------------
    # Aggregated collection (called by scheduler)
    # ------------------------------------------------------------------

    @classmethod
    async def collect_all_rankings(cls) -> Dict[str, Any]:
        """Collect all ranking data in sequence with rate-limit-friendly delays."""
        await asyncio.to_thread(_ensure_kis_auth)
        results: Dict[str, Any] = {}
        collectors = [
            ("fluctuation", cls.fetch_fluctuation_rank),
            ("volume", cls.fetch_volume_rank),
            ("market_cap", cls.fetch_market_cap_rank),
            ("new_highlow", cls.fetch_near_new_highlow),
            ("top_interest", cls.fetch_top_interest),
            ("disparity", cls.fetch_disparity_rank),
        ]
        for name, fn in collectors:
            try:
                results[name] = await fn()
            except Exception as exc:
                logger.warning("Ranking collector %s failed: %s", name, exc)
                results[name] = []
        return results

    @classmethod
    async def collect_investor_data(cls) -> Dict[str, Any]:
        """Collect investor/foreign/program trading data."""
        await asyncio.to_thread(_ensure_kis_auth)
        results: Dict[str, Any] = {}
        collectors = [
            ("foreign_total", cls.fetch_foreign_institution_total),
            ("investor_daily", cls.fetch_investor_daily_by_market),
            ("foreign_pchs_trend", cls.fetch_foreign_pchs_trend),
            ("foreign_trade_trend", cls.fetch_foreign_trade_trend),
            ("program_today", cls.fetch_program_trade_today),
            ("program_daily", cls.fetch_program_trade_daily),
        ]
        for name, fn in collectors:
            try:
                results[name] = await fn()
            except Exception as exc:
                logger.warning("Investor collector %s failed: %s", name, exc)
                results[name] = []
        return results

    @classmethod
    async def collect_market_info(cls) -> Dict[str, Any]:
        """Collect index prices and market-wide information."""
        await asyncio.to_thread(_ensure_kis_auth)
        kospi = await cls.fetch_index_price("0001")
        kosdaq = await cls.fetch_index_price("1001")
        market_time = await cls.fetch_market_time()
        market_funds = await cls.fetch_market_funds()

        return {
            "kospi": kospi,
            "kosdaq": kosdaq,
            "market_time": market_time,
            "market_funds": market_funds,
            "collected_at": datetime.now(KST).isoformat(),
        }
