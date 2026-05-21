"""
Market Analysis Application Service

Orchestrates market analysis use cases:
  - Market heatmap
  - Correlation matrix
  - Cointegration analysis
  - Stock scanner

Depends on IMarketAnalysisRepository (DI) and shared analysis libraries.
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from shared.core.logger import get_logger

from app.domain.entities.market_analysis import (
    KRX_SECTORS,
    MIN_CORRELATION_DATA_POINTS,
    MIN_COINTEGRATION_DATA_POINTS,
    MIN_SCANNER_DATA_POINTS,
    DEFAULT_SCANNER_LIMIT,
    CointegrationAnalysisResult,
    CointegrationInput,
    CorrelationMatrixResult,
    MarketHeatmapResult,
    ScannerFilter,
    ScannerResult,
    apply_scanner_filters,
    build_cointegration_insufficient_data,
    build_cointegration_result,
    build_correlation_result,
    build_identity_matrix,
    build_market_heatmap,
    build_scanner_hit,
    parse_scanner_filter,
    sort_scanner_hits,
    validate_cointegration_input,
    validate_correlation_symbols,
)
from shared.core.timezone import KST
from app.domain.repositories.market_analysis_repository import IMarketAnalysisRepository

logger = get_logger(__name__)


class MarketAnalysisService:
    """Application-layer service for market analysis endpoints."""

    def __init__(
        self,
        repo: IMarketAnalysisRepository,
        correlation_calculator: Callable,   # calculate_correlation_matrix
        cointegration_tester_factory: Callable,  # CointegrationTester class
    ) -> None:
        self._repo = repo
        self._calc_corr = correlation_calculator
        self._coint_factory = cointegration_tester_factory

    # -- Heatmap --------------------------------------------
    async def get_heatmap(self) -> MarketHeatmapResult:
        """Generate market heatmap based on recent price changes."""
        all_symbols = [s for syms in KRX_SECTORS.values() for s in syms]
        price_map = await self._repo.fetch_close_prices(all_symbols, period_days=5)
        return build_market_heatmap(price_map)

    # -- Correlation ----------------------------------------
    async def get_correlation_matrix(
        self,
        raw_symbols: str,
        period_days: int = 90,
    ) -> CorrelationMatrixResult:
        """Calculate correlation matrix for given symbols.

        Raises ValidationError if symbol count is invalid.
        """
        symbol_list = validate_correlation_symbols(raw_symbols)

        price_data = await self._repo.fetch_close_prices(symbol_list, period_days)

        # Filter symbols with sufficient data
        valid_prices = {
            sym: p for sym, p in price_data.items()
            if len(p) >= MIN_CORRELATION_DATA_POINTS
        }

        if len(valid_prices) < 2:
            return build_identity_matrix(
                symbol_list, period_days,
                "Insufficient price data -- identity matrix returned",
            )

        corr_df = self._calc_corr(valid_prices, method="pearson")

        if corr_df is None:
            return build_identity_matrix(
                symbol_list, period_days,
                "Correlation calculation failed -- identity matrix returned",
            )

        ordered_symbols = list(corr_df.columns)
        raw_matrix = corr_df.values.tolist()
        min_data = min(len(p) for p in valid_prices.values())

        return build_correlation_result(ordered_symbols, raw_matrix, period_days, min_data)

    # -- Cointegration -------------------------------------
    async def analyze_cointegration(
        self,
        raw_request: Dict[str, Any],
    ) -> CointegrationAnalysisResult:
        """Analyze cointegration between two symbols.

        Raises ValidationError if < 2 symbols provided.
        """
        inp: CointegrationInput = validate_cointegration_input(raw_request)
        sym1, sym2 = inp.symbols[0], inp.symbols[1]

        price_data = await self._repo.fetch_close_prices(inp.symbols, inp.period_days)
        p1, p2 = price_data.get(sym1, []), price_data.get(sym2, [])

        min_len = min(len(p1), len(p2))
        if min_len < MIN_COINTEGRATION_DATA_POINTS:
            return build_cointegration_insufficient_data(inp.symbols, inp.period_days, min_len)

        arr1 = np.array(p1[-min_len:])
        arr2 = np.array(p2[-min_len:])

        tester = self._coint_factory(significance_level=inp.significance_level)
        result = tester.test_pair(sym1, arr1, sym2, arr2)

        return build_cointegration_result(result, inp.period_days, min_len)

    # -- Scanner --------------------------------------------
    async def scan_stocks(
        self,
        raw_filters: Dict[str, Any],
        limit: int = DEFAULT_SCANNER_LIMIT,
    ) -> ScannerResult:
        """Scan stocks based on technical criteria."""
        scanner_filter = parse_scanner_filter(raw_filters)

        available = await self._repo.fetch_available_symbols(
            period_days=30, min_data_points=MIN_SCANNER_DATA_POINTS,
        )
        if not available:
            return ScannerResult(
                matches=[],
                total=0,
                filters_applied=scanner_filter,
                timestamp=_utcnow_iso(),
                note="No stocks with recent data found",
            )

        price_data = await self._repo.fetch_close_prices(available, period_days=30)

        hits = []
        for sym, prices in price_data.items():
            hit = build_scanner_hit(sym, prices)
            if hit is not None:
                hits.append(hit)

        filtered = apply_scanner_filters(hits, scanner_filter)
        sorted_hits = sort_scanner_hits(filtered)

        return ScannerResult(
            matches=sorted_hits[:limit],
            total=len(sorted_hits),
            filters_applied=scanner_filter,
            timestamp=_utcnow_iso(),
        )


# -- Helpers ----------------------------------------------------

def _utcnow_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(KST).isoformat()
