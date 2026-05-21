"""
Stock Application Service

주식 조회 관련 비즈니스 워크플로우를 조율한다.
도메인 계층의 검증/계산 로직을 활용하여 데이터를 조합한다.
PriceProvider 3단계 펫백(KIS->LS->Naver)을 통한 실시간가격 보완.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Optional

from shared.core.exceptions import RecordNotFoundError, ValidationError
from shared.core.logger import get_logger

from app.domain.entities.stock_query import (
    StockQuoteDetail,
    StockSearchResultData,
    StockSummaryData,
    TechnicalIndicatorsData,
    compute_relevance_score,
    compute_sma,
    validate_report_type,
    validate_symbol,
)
from shared.core.timezone import KST
from app.domain.repositories.stock_query_repository import (
    IStockQueryRepository,
)

logger = get_logger(__name__)


class StockService:
    """주식 조회 애플리케이션 서비스.

    Args:
        repository: IStockQueryRepository 구현체 (DI로 주입).
        price_provider: PriceProvider (KIS->LS->Naver 펫백). None이면 DB만 사용.
    """

    def __init__(
        self,
        repository: IStockQueryRepository,
        price_provider=None,
    ) -> None:
        self._repo = repository
        self._price_provider = price_provider

    # ------------------------------------------------------------------
    # 1. 종목 요약
    # ------------------------------------------------------------------

    async def get_summaries(
        self, symbols: list[str],
    ) -> list[StockSummaryData]:
        """여러 종목의 요약 정보를 조회한다.

        DB에서 조회 후 가격이 없거나 0인 종목은 PriceProvider를 통해 보완한다.

        Args:
            symbols: 종목코드 리스트.

        Returns:
            종목별 StockSummaryData 리스트(누락 종목은 플레이스홀더 포함).

        Raises:
            ValidationError: 종목코드가 유효하지 않은 경우.
        """
        for s in symbols:
            validate_symbol(s)

        results = await self._repo.get_summaries(symbols)
        existing = {r.symbol for r in results}

        # 누락 종목 플레이스홀더
        for sym in symbols:
            if sym not in existing:
                results.append(
                    StockSummaryData(symbol=sym, name=f"Stock {sym}"),
                )

        # PriceProvider로 가격 보완 (DB에 가격이 없거나 0인 경우)
        if self._price_provider:
            enriched: list[StockSummaryData] = []
            for r in results:
                if not r.current_price or r.current_price <= 0:
                    enriched.append(await self._enrich_summary_price(r))
                else:
                    enriched.append(r)
            results = enriched

        return results

    async def _enrich_summary_price(
        self, summary: StockSummaryData,
    ) -> StockSummaryData:
        """PriceProvider로 종목 요약 가격을 보완한다."""
        try:
            result = await self._price_provider.get_price(summary.symbol)
            if result is not None and result.price > 0:
                logger.info(
                    "Price enriched from %s for %s: %.0f",
                    result.source, summary.symbol, result.price,
                )
                return StockSummaryData(
                    symbol=summary.symbol,
                    name=summary.name,
                    current_price=Decimal(str(result.price)),
                    previous_close=summary.previous_close,
                    volume=summary.volume,
                    market_cap=summary.market_cap,
                )
        except Exception as exc:
            logger.warning(
                "PriceProvider failed for %s summary: %s", summary.symbol, exc,
            )
        return summary

    # ------------------------------------------------------------------
    # 2. 종목 상세 시세
    # ------------------------------------------------------------------

    async def get_quote(self, symbol: str) -> StockQuoteDetail:
        """종목 상세 시세를 조회한다.

        DB에서 조회 후 current_price가 0이거나 없으면 PriceProvider(KIS->LS->Naver)로 보완.

        Raises:
            ValidationError: 잘못된 종목코드.
            RecordNotFoundError: 종목을 찾을 수 없는 경우.
        """
        validate_symbol(symbol)

        quote = await self._repo.get_quote(symbol)
        if quote is None:
            raise RecordNotFoundError("Stock", symbol)

        # DB 가격이 없거나 0이면 PriceProvider로 실시간 가격 보완
        if self._price_provider and (not quote.current_price or quote.current_price <= 0):
            try:
                result = await self._price_provider.get_price(symbol)
                if result is not None and result.price > 0:
                    logger.info(
                        "Quote price enriched from %s for %s: %.0f",
                        result.source, symbol, result.price,
                    )
                    price = Decimal(str(result.price))
                    quote = replace(
                        quote,
                        current_price=price,
                        close_price=price if not quote.close_price or quote.close_price <= 0 else quote.close_price,
                        last_updated=datetime.now(KST).isoformat(),
                    )
            except Exception as exc:
                logger.warning(
                    "PriceProvider failed for %s quote: %s", symbol, exc,
                )

        return quote

    # ------------------------------------------------------------------
    # 3. 기술적 지표
    # ------------------------------------------------------------------

    async def get_indicators(
        self, symbol: str,
    ) -> TechnicalIndicatorsData:
        """기술적 지표를 계산하여 반환한다.

        Raises:
            ValidationError: 잘못된 종목코드.
        """
        validate_symbol(symbol)

        prices = await self._repo.get_indicators_raw_prices(symbol)
        timestamp = await self._repo.get_latest_indicator_timestamp(symbol)

        if not timestamp:
            timestamp = datetime.now(KST).isoformat()

        sma_5 = compute_sma(prices, 5) if len(prices) >= 5 else None
        sma_20 = compute_sma(prices, 20) if len(prices) >= 20 else None
        sma_60 = compute_sma(prices, 60) if len(prices) >= 60 else None

        return TechnicalIndicatorsData(
            symbol=symbol,
            timestamp=timestamp,
            sma_5=sma_5,
            sma_20=sma_20,
            sma_60=sma_60,
        )

    # ------------------------------------------------------------------
    # 4. 종목 검색
    # ------------------------------------------------------------------

    async def search(
        self, query: str, limit: int = 10,
    ) -> list[tuple[StockSearchResultData, float]]:
        """종목을 검색하고 관련성 점수를 부여한다.

        Returns:
            (검색결과, 점수) 튜플 리스트, 점수 내림차순.
        """
        results = await self._repo.search(query, limit)

        scored = [
            (r, round(compute_relevance_score(r, query), 2))
            for r in results
        ]
        scored.sort(key=lambda x: -x[1])

        return scored

    # ------------------------------------------------------------------
    # 5. 재무제표
    # ------------------------------------------------------------------

    async def get_financials(
        self,
        symbol: str,
        *,
        report_type: Optional[str] = None,
        limit: int = 8,
    ) -> list[dict]:
        """종목 재무제표를 조회한다.

        Raises:
            ValidationError: 잘못된 종목코드 또는 보고서 유형.
            RecordNotFoundError: 재무 데이터가 없는 경우.
        """
        validate_symbol(symbol)
        normalized_type = validate_report_type(report_type)

        financials = await self._repo.get_financials(
            symbol, report_type=normalized_type, limit=limit,
        )

        if not financials:
            raise RecordNotFoundError("StockFinancials", symbol)

        return financials

    # ------------------------------------------------------------------
    # 6. KIS 실시간 종목 데이터 (KIS API 보강)
    # ------------------------------------------------------------------

    async def get_stock_news(self, symbol: str) -> list[dict]:
        """KIS API를 통해 종목 관련 뉴스 제목을 조회한다."""
        validate_symbol(symbol)
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka
            import asyncio

            df = await asyncio.to_thread(
                dsf.news_title,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
                fid_input_date_1=(datetime.now(KST) - timedelta(days=7)).strftime("%Y%m%d"),
                fid_input_date_2=datetime.now(KST).strftime("%Y%m%d"),
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return [
                    {
                        "title": str(row.get("data_dt", "")),
                        "date": str(row.get("cntt_sjnm", "")),
                        "source": str(row.get("dprt_clss_nm", "")),
                    }
                    for _, row in df.iterrows()
                ]
        except Exception as exc:
            logger.warning("KIS news fetch failed for %s: %s", symbol, exc)
        return []

    async def get_investment_opinion(self, symbol: str) -> list[dict]:
        """KIS API를 통해 투자 의견(증권사 리포트) 데이터를 조회한다."""
        validate_symbol(symbol)
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka
            import asyncio

            df = await asyncio.to_thread(
                dsf.invest_opinion,
                fid_cond_mrkt_div_code="J",
                fid_cond_scr_div_code="16633",
                fid_input_iscd=symbol,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return [
                    {
                        "date": str(row.get("stck_bsop_date", "")),
                        "firm": str(row.get("mbcr_name", "")),
                        "opinion": str(row.get("invt_opnn", "")),
                        "target_price": str(row.get("stck_prpr", "")),
                    }
                    for _, row in df.iterrows()
                ]
        except Exception as exc:
            logger.warning("KIS investment opinion fetch failed for %s: %s", symbol, exc)
        return []

    async def get_stock_financials_from_kis(self, symbol: str) -> dict:
        """KIS API를 통해 재무비율(성장성/수익성/안정성) 데이터를 조회한다."""
        validate_symbol(symbol)
        result = {}
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka
            import asyncio

            # 성장성 비율
            df_growth = await asyncio.to_thread(
                dsf.finance_growth_ratio,
                fid_input_iscd=symbol,
                fid_div_cls_code="0",
                fid_cond_mrkt_div_code="J",
            )
            ka.smart_sleep()
            if df_growth is not None and not df_growth.empty:
                result["growth"] = df_growth.to_dict(orient="records")

            # 수익성 비율
            df_profit = await asyncio.to_thread(
                dsf.finance_profit_ratio,
                fid_input_iscd=symbol,
                fid_div_cls_code="0",
                fid_cond_mrkt_div_code="J",
            )
            ka.smart_sleep()
            if df_profit is not None and not df_profit.empty:
                result["profitability"] = df_profit.to_dict(orient="records")

            # 안정성 비율
            df_stability = await asyncio.to_thread(
                dsf.finance_stability_ratio,
                fid_input_iscd=symbol,
                fid_div_cls_code="0",
                fid_cond_mrkt_div_code="J",
            )
            ka.smart_sleep()
            if df_stability is not None and not df_stability.empty:
                result["stability"] = df_stability.to_dict(orient="records")

            # 재무상태표
            df_bs = await asyncio.to_thread(
                dsf.finance_balance_sheet,
                fid_input_iscd=symbol,
                fid_div_cls_code="0",
                fid_cond_mrkt_div_code="J",
            )
            ka.smart_sleep()
            if df_bs is not None and not df_bs.empty:
                result["balance_sheet"] = df_bs.to_dict(orient="records")

            # 손익계산서
            df_is = await asyncio.to_thread(
                dsf.finance_income_statement,
                fid_input_iscd=symbol,
                fid_div_cls_code="0",
                fid_cond_mrkt_div_code="J",
            )
            ka.smart_sleep()
            if df_is is not None and not df_is.empty:
                result["income_statement"] = df_is.to_dict(orient="records")

        except Exception as exc:
            logger.warning("KIS financial data fetch failed for %s: %s", symbol, exc)
        return result
