"""스크리닝 조건 검증 -- 개별 조건 체크 함수 모음.

KIS OpenAPI를 활용하여 수급/실적/추세/거래대금/이격도 5가지 조건을
각각 독립적으로 검증하는 함수들을 제공합니다.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from shared.core.logger import get_logger
from shared.indicators.moving_averages import calculate_sma

from .screening_types import ScreeningConfig, ScreeningScore

logger = get_logger(__name__)


async def fetch_volume_candidates(
    config: ScreeningConfig,
) -> list[ScreeningScore]:
    """KIS API volume_rank()로 거래대금 기준 후보 종목을 수집한다.

    Args:
        config: 스크리닝 설정.

    Returns:
        거래대금 조건 통과 종목 리스트.
    """
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    candidates: list[ScreeningScore] = []

    try:
        for market_code in ["0001", "1001"]:  # 거래소, 코스닥
            market_name = "KOSPI" if market_code == "0001" else "KOSDAQ"

            df = await asyncio.to_thread(
                dsf.volume_rank,
                fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="20171",
                fid_input_iscd=market_code,
                fid_div_cls_code="0",
                fid_blng_cls_code="0",
                fid_trgt_cls_code="111111111",
                fid_trgt_exls_cls_code="0000000000",
                fid_input_price_1="",
                fid_input_price_2="",
                fid_vol_cnt="",
                fid_input_date_1="",
            )
            ka.smart_sleep()

            if df is None or df.empty:
                logger.warning("No volume rank data for %s", market_name)
                continue

            for _, row in df.iterrows():
                symbol = str(row.get("mksc_shrn_iscd", row.get("stck_shrn_iscd", "")))
                if not symbol or len(symbol) != 6:
                    continue

                name = str(row.get("hts_kor_isnm", ""))
                turnover_str = str(row.get("acml_tr_pbmn", "0"))

                try:
                    turnover_billion = float(turnover_str) / 100_000_000
                except (ValueError, TypeError):
                    turnover_billion = 0.0

                if turnover_billion >= config.min_daily_turnover_billion:
                    score = ScreeningScore(
                        symbol=symbol,
                        name=name,
                        market=market_name,
                        volume_pass=True,
                        max_daily_turnover=turnover_billion,
                    )
                    candidates.append(score)

        # 중복 제거
        seen: set[str] = set()
        unique: list[ScreeningScore] = []
        for c in candidates:
            if c.symbol not in seen:
                seen.add(c.symbol)
                unique.append(c)
        candidates = unique

    except Exception as e:
        logger.error("Failed to fetch volume candidates: %s", str(e), exc_info=True)

    return candidates


async def check_supply_demand(
    candidates: list[ScreeningScore],
    config: ScreeningConfig,
) -> list[ScreeningScore]:
    """외국인/기관 매매 데이터를 확인하여 수급 조건을 체크한다.

    Args:
        candidates: 후보 종목 리스트.
        config: 스크리닝 설정.

    Returns:
        수급 조건이 평가된 종목 리스트.
    """
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    foreign_buy_symbols: set[str] = set()
    inst_buy_symbols: set[str] = set()

    try:
        # 외국인 순매수 상위
        df_foreign = await asyncio.to_thread(
            dsf.foreign_institution_total,
            fid_cond_mrkt_div_code="V",
            fid_cond_scr_div_code="16449",
            fid_input_iscd="0000",
            fid_div_cls_code="0",
            fid_rank_sort_cls_code="0",
            fid_etc_cls_code="1",
        )
        ka.smart_sleep()

        if df_foreign is not None and not df_foreign.empty:
            for _, row in df_foreign.iterrows():
                symbol = str(row.get("mksc_shrn_iscd", row.get("stck_shrn_iscd", "")))
                net_buy = str(row.get("ntby_qty", "0"))
                try:
                    if float(net_buy) > 0:
                        foreign_buy_symbols.add(symbol)
                except (ValueError, TypeError):
                    pass

        # 기관 순매수 상위
        df_inst = await asyncio.to_thread(
            dsf.foreign_institution_total,
            fid_cond_mrkt_div_code="V",
            fid_cond_scr_div_code="16449",
            fid_input_iscd="0000",
            fid_div_cls_code="0",
            fid_rank_sort_cls_code="0",
            fid_etc_cls_code="2",
        )
        ka.smart_sleep()

        if df_inst is not None and not df_inst.empty:
            for _, row in df_inst.iterrows():
                symbol = str(row.get("mksc_shrn_iscd", row.get("stck_shrn_iscd", "")))
                net_buy = str(row.get("ntby_qty", "0"))
                try:
                    if float(net_buy) > 0:
                        inst_buy_symbols.add(symbol)
                except (ValueError, TypeError):
                    pass

        dual_buy_symbols = foreign_buy_symbols & inst_buy_symbols

        logger.info(
            "Supply/demand: foreign_buy=%d, inst_buy=%d, dual_buy=%d",
            len(foreign_buy_symbols),
            len(inst_buy_symbols),
            len(dual_buy_symbols),
        )

        for c in candidates:
            if c.symbol in dual_buy_symbols:
                c.supply_pass = True
                c.inst_foreign_buy_days = config.min_inst_foreign_buy_days
            elif c.symbol in foreign_buy_symbols or c.symbol in inst_buy_symbols:
                c.inst_foreign_buy_days = 1

    except Exception as e:
        logger.error("Failed to check supply/demand: %s", str(e), exc_info=True)
        for c in candidates:
            c.supply_pass = True

    return candidates


async def check_earnings(
    candidates: list[ScreeningScore],
    config: ScreeningConfig,
) -> list[ScreeningScore]:
    """영업이익 YoY 증가율 및 ROE를 체크한다.

    Args:
        candidates: 후보 종목 리스트.
        config: 스크리닝 설정.

    Returns:
        실적 조건이 평가된 종목 리스트.
    """
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    supply_passed = [c for c in candidates if c.supply_pass]

    for c in supply_passed:
        try:
            df_growth = await asyncio.to_thread(
                dsf.finance_growth_ratio,
                fid_input_iscd=c.symbol,
                fid_div_cls_code="0",
                fid_cond_mrkt_div_code="J",
            )
            ka.smart_sleep()

            if df_growth is not None and not df_growth.empty:
                op_income_growth_col = None
                for col in df_growth.columns:
                    if "bsop" in col.lower() and "grth" in col.lower():
                        op_income_growth_col = col
                        break
                    if "sale_oper_prfi_grth" in col.lower():
                        op_income_growth_col = col
                        break

                if op_income_growth_col and len(df_growth) > 0:
                    try:
                        growth_val = float(
                            str(df_growth.iloc[0][op_income_growth_col]).replace(",", "")
                        )
                        c.earnings_growth_pct = growth_val
                    except (ValueError, TypeError, IndexError):
                        pass

            df_profit = await asyncio.to_thread(
                dsf.finance_profit_ratio,
                fid_input_iscd=c.symbol,
                fid_div_cls_code="0",
                fid_cond_mrkt_div_code="J",
            )
            ka.smart_sleep()

            if df_profit is not None and not df_profit.empty:
                roe_col = None
                for col in df_profit.columns:
                    if "roe" in col.lower():
                        roe_col = col
                        break

                if roe_col and len(df_profit) > 0:
                    try:
                        c.roe = float(
                            str(df_profit.iloc[0][roe_col]).replace(",", "")
                        )
                    except (ValueError, TypeError, IndexError):
                        pass

            c.earnings_pass = (
                c.earnings_growth_pct >= config.min_earnings_growth_pct
            )

        except Exception as e:
            logger.warning("Failed to check earnings for %s: %s", c.symbol, str(e))

    return candidates


async def check_trend_and_disparity(
    candidates: list[ScreeningScore],
    config: ScreeningConfig,
) -> list[ScreeningScore]:
    """이동평균선 정배열 및 이격도를 체크한다.

    Args:
        candidates: 후보 종목 리스트.
        config: 스크리닝 설정.

    Returns:
        추세/이격도 조건이 평가된 종목 리스트.
    """
    from shared.clients.kis.functions import domestic_stock_functions as dsf
    from shared.clients.kis.functions import kis_auth as ka

    passed = [c for c in candidates if c.supply_pass and c.earnings_pass]

    for c in passed:
        try:
            df_price = await asyncio.to_thread(
                dsf.inquire_daily_price,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=c.symbol,
                fid_input_date_1=(datetime.now() - timedelta(days=300)).strftime("%Y%m%d"),
                fid_input_date_2=datetime.now().strftime("%Y%m%d"),
                fid_period_div_code="D",
                fid_org_adj_prc="0",
            )
            ka.smart_sleep()

            if df_price is None or df_price.empty:
                continue

            close_col = None
            for col in df_price.columns:
                if "stck_clpr" in col.lower():
                    close_col = col
                    break

            if close_col is None:
                continue

            df_price = df_price.iloc[::-1].reset_index(drop=True)
            closes = pd.to_numeric(df_price[close_col], errors="coerce").dropna().values

            if len(closes) < 120:
                continue

            c.current_price = float(closes[-1])

            ma5 = calculate_sma(closes, 5)
            ma20 = calculate_sma(closes, 20)
            ma60 = calculate_sma(closes, 60)
            ma120 = calculate_sma(closes, 120)

            current_ma5 = float(ma5[-1]) if not np.isnan(ma5[-1]) else 0
            current_ma20 = float(ma20[-1]) if not np.isnan(ma20[-1]) else 0
            current_ma60 = float(ma60[-1]) if not np.isnan(ma60[-1]) else 0
            current_ma120 = float(ma120[-1]) if not np.isnan(ma120[-1]) else 0

            full_alignment = (
                current_ma5 > current_ma20 > current_ma60 > current_ma120
            )
            min_alignment = current_ma20 > current_ma60 > current_ma120

            if full_alignment:
                c.ma_alignment = "정배열"
            elif min_alignment:
                c.ma_alignment = "정배열(초기)"
            else:
                c.ma_alignment = "비정배열"

            c.trend_pass = min_alignment

            if current_ma20 > 0:
                c.disparity_20 = (c.current_price / current_ma20) * 100
                c.price_vs_ma20_pct = c.disparity_20
                c.disparity_pass = (
                    config.disparity_min_pct
                    <= c.disparity_20
                    <= config.disparity_max_pct
                )

            high_col = None
            for col in df_price.columns:
                if "stck_hgpr" in col.lower():
                    high_col = col
                    break

            if high_col:
                highs = pd.to_numeric(df_price[high_col], errors="coerce").dropna().values
                recent_highs = highs[-250:] if len(highs) >= 250 else highs
                c.high_52w = float(np.max(recent_highs)) if len(recent_highs) > 0 else 0
                if c.high_52w > 0:
                    c.near_52w_high = c.current_price >= c.high_52w * 0.90

        except Exception as e:
            logger.warning("Failed to check trend for %s: %s", c.symbol, str(e))

    return candidates


# ======================================================================
# Additional KIS Screening Helpers
# ======================================================================

async def fetch_estimate_perform(symbol: str) -> dict | None:
    """추정실적 데이터 (estimate_perform, tr_id: FHKST66430900)."""
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await asyncio.to_thread(dsf.estimate_perform, pdno=symbol)
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")[0]
    except Exception as exc:
        logger.warning("KIS estimate_perform failed for %s: %s", symbol, exc)
    return None


async def fetch_profit_asset_index(symbol: str) -> dict | None:
    """수익자산지표 (profit_asset_index, tr_id: FHKST66430400)."""
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await asyncio.to_thread(dsf.profit_asset_index, pdno=symbol)
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")[0]
    except Exception as exc:
        logger.warning("KIS profit_asset_index failed for %s: %s", symbol, exc)
    return None


async def fetch_comp_interest(symbol: str) -> dict | None:
    """종합투자지표 (comp_interest, tr_id: FHKST66430700)."""
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await asyncio.to_thread(dsf.comp_interest, pdno=symbol)
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")[0]
    except Exception as exc:
        logger.warning("KIS comp_interest failed for %s: %s", symbol, exc)
    return None


async def fetch_market_value(symbol: str) -> dict | None:
    """시가총액/시장가치 (market_value, tr_id: FHKST66430100)."""
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await asyncio.to_thread(dsf.market_value, pdno=symbol)
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")[0]
    except Exception as exc:
        logger.warning("KIS market_value failed for %s: %s", symbol, exc)
    return None
