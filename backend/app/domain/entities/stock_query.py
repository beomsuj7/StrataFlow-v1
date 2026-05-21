"""
Stock Query Domain Entities

주식 조회 관련 도메인 엔티티와 비즈니스 로직.
Router에 있던 인라인 계산을 도메인 계층으로 이동한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Optional

from shared.core.exceptions import ValidationError


# ============================================================================
# CONSTANTS
# ============================================================================

SYMBOL_LENGTH = 6
"""한국 증권 종목 코드 길이 (6자리 숫자)."""

VALID_REPORT_TYPES = frozenset({"QUARTERLY", "ANNUAL"})
"""유효한 재무제표 보고서 유형."""


# ============================================================================
# VALIDATION
# ============================================================================


def validate_symbol(symbol: str) -> None:
    """종목 코드를 검증한다.

    Args:
        symbol: 6자리 숫자 종목코드.

    Raises:
        ValidationError: 코드가 유효하지 않은 경우.
    """
    if len(symbol) != SYMBOL_LENGTH or not symbol.isdigit():
        raise ValidationError(
            f"잘못된 종목 코드: {symbol} (6자리 숫자여야 합니다)"
        )


def validate_report_type(report_type: Optional[str]) -> Optional[str]:
    """보고서 유형을 검증하고 정규화한다.

    Args:
        report_type: 'QUARTERLY' 또는 'ANNUAL' (대소문자 무관).

    Returns:
        대문자로 정규화된 보고서 유형, 또는 None.

    Raises:
        ValidationError: 유효하지 않은 보고서 유형.
    """
    if report_type is None:
        return None
    upper = report_type.upper()
    if upper not in VALID_REPORT_TYPES:
        raise ValidationError(
            f"report_type은 'QUARTERLY' 또는 'ANNUAL'이어야 합니다: {report_type}"
        )
    return upper


# ============================================================================
# VALUE OBJECTS
# ============================================================================


@dataclass(frozen=True)
class StockPriceChange:
    """가격 변동 계산 결과.

    Attributes:
        change: 전일 대비 변동금액.
        change_percent: 전일 대비 변동률(%).
    """

    change: Decimal = field(default_factory=lambda: Decimal("0"))
    change_percent: float = 0.0

    @classmethod
    def compute(
        cls,
        current_price: Optional[Decimal],
        previous_close: Optional[Decimal],
    ) -> StockPriceChange:
        """현재가와 전일 종가로부터 변동 계산."""
        if (
            current_price is not None
            and previous_close is not None
            and previous_close > 0
        ):
            change = current_price - previous_close
            change_pct = (float(change) / float(previous_close)) * 100
            return cls(change=change, change_percent=change_pct)
        return cls()


@dataclass(frozen=True)
class StockSummaryData:
    """종목 요약 정보.

    Attributes:
        symbol: 종목코드.
        name: 종목명.
        current_price: 현재가.
        previous_close: 전일 종가.
        volume: 거래량.
        market_cap: 시가총액.
    """

    symbol: str
    name: str
    current_price: Optional[Decimal] = None
    previous_close: Optional[Decimal] = None
    volume: int = 0
    market_cap: Optional[Decimal] = None
    stock_type: str = "COMMON"
    market: str = ""

    @property
    def price_change(self) -> StockPriceChange:
        return StockPriceChange.compute(self.current_price, self.previous_close)


@dataclass(frozen=True)
class StockQuoteDetail:
    """종목 상세 시세.

    Attributes:
        symbol: 종목코드.
        name: 종목명.
        current_price: 현재가.
        open_price: 시가.
        high_price: 고가.
        low_price: 저가.
        close_price: 종가.
        previous_close: 전일 종가.
        volume: 거래량.
        avg_volume: 평균 거래량.
        market_cap: 시가총액.
        week_52_high: 52주 최고가.
        week_52_low: 52주 최저가.
        last_updated: 최종 갱신 시각.
    """

    symbol: str
    name: str
    current_price: Decimal = field(default_factory=lambda: Decimal("0"))
    open_price: Decimal = field(default_factory=lambda: Decimal("0"))
    high_price: Decimal = field(default_factory=lambda: Decimal("0"))
    low_price: Decimal = field(default_factory=lambda: Decimal("0"))
    close_price: Decimal = field(default_factory=lambda: Decimal("0"))
    previous_close: Decimal = field(default_factory=lambda: Decimal("0"))
    volume: int = 0
    avg_volume: int = 0
    market_cap: Optional[Decimal] = None
    week_52_high: Decimal = field(default_factory=lambda: Decimal("0"))
    week_52_low: Decimal = field(default_factory=lambda: Decimal("0"))
    last_updated: Optional[str] = None

    @property
    def price_change(self) -> StockPriceChange:
        cur = self.current_price if self.current_price else None
        prev = self.previous_close if self.previous_close else None
        return StockPriceChange.compute(cur, prev)


@dataclass(frozen=True)
class TechnicalIndicatorsData:
    """기술적 지표 데이터.

    Attributes:
        symbol: 종목코드.
        timestamp: 지표 기준 시각.
        sma_5: 5일 단순이동평균.
        sma_20: 20일 단순이동평균.
        sma_60: 60일 단순이동평균.
    """

    symbol: str
    timestamp: str
    sma_5: Optional[Decimal] = None
    sma_20: Optional[Decimal] = None
    sma_60: Optional[Decimal] = None


@dataclass(frozen=True)
class StockSearchResultData:
    """종목 검색 결과.

    Attributes:
        symbol: 종목코드.
        name: 종목명.
        market: 시장구분 (KOSPI, KOSDAQ 등).
        stock_type: 종목유형.
        volume: 거래량.
        is_tradable: 매매가능 여부.
    """

    symbol: str
    name: str
    market: str = ""
    stock_type: str = "common"
    volume: int = 0
    is_tradable: bool = True


# ============================================================================
# DOMAIN LOGIC -- RELEVANCE SCORING
# ============================================================================


def compute_relevance_score(
    result: StockSearchResultData,
    query: str,
) -> float:
    """검색 쿼리에 대한 종목의 관련성 점수를 계산한다.

    Args:
        result: 종목 검색 결과.
        query: 사용자 검색어.

    Returns:
        0.0 ~ 1.0 범위의 관련성 점수.
    """
    q = query.lower()
    sym = result.symbol.lower()
    name = result.name.lower()

    # Base score from match type
    if sym == q:
        score = 1.0
    elif sym.startswith(q):
        score = 0.8
    elif q in sym:
        score = 0.5
    elif name == q:
        score = 0.9
    elif name.startswith(q):
        score = 0.7
    elif q in name:
        score = 0.4
    else:
        score = 0.0

    # Liquidity boost
    if result.volume > 1_000_000:
        score += 0.1
    elif result.volume > 500_000:
        score += 0.05

    # Tradability boost
    if result.is_tradable:
        score += 0.05

    return min(score, 1.0)


# ============================================================================
# DOMAIN LOGIC -- TECHNICAL INDICATORS
# ============================================================================


def compute_sma(prices: list[Decimal], period: int) -> Optional[Decimal]:
    """단순이동평균(SMA)을 계산한다.

    Args:
        prices: 시간순 종가 리스트 (과거->현재).
        period: 이동평균 기간.

    Returns:
        SMA 값, 데이터 부족 시 None.
    """
    if len(prices) < period:
        return None
    return sum(prices[-period:]) / period
