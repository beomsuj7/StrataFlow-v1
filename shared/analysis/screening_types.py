"""스크리닝 데이터 모델 -- 조건검색 결과 및 설정 타입 정의.

Stock Screener에서 사용하는 모든 데이터 클래스를 정의합니다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class ScreeningScore:
    """개별 종목의 스크리닝 점수와 항목별 통과 여부."""

    symbol: str
    name: str = ""
    market: str = ""  # KOSPI / KOSDAQ

    # 조건별 통과 여부 + 세부 수치
    earnings_pass: bool = False
    earnings_growth_pct: float = 0.0  # 영업이익 YoY 증가율 (%)
    roe: float = 0.0

    supply_pass: bool = False
    inst_foreign_buy_days: int = 0  # 최근 5일 중 기관+외국인 동시 순매수 일수
    pension_fund_buy_days: int = 0  # 연기금 연속 매수 일수

    trend_pass: bool = False
    ma_alignment: str = ""  # "정배열" / "역배열" / "혼재"
    price_vs_ma20_pct: float = 0.0  # 주가 vs 20일선 이격도 (%)

    volume_pass: bool = False
    max_daily_turnover: float = 0.0  # 최근 20일 최고 거래대금 (억원)

    disparity_pass: bool = False
    disparity_20: float = 0.0  # 20일 이격도

    # 종합 점수 (0~100)
    total_score: float = 0.0

    # 추가 정보
    current_price: Decimal = Decimal("0")
    market_cap: Decimal = Decimal("0")
    high_52w: Decimal = Decimal("0")
    near_52w_high: bool = False  # 52주 신고가 부근 (-10% 이내)

    @property
    def all_conditions_met(self) -> bool:
        """5가지 조건 모두 충족 여부."""
        return all([
            self.earnings_pass,
            self.supply_pass,
            self.trend_pass,
            self.volume_pass,
            self.disparity_pass,
        ])

    @property
    def conditions_met_count(self) -> int:
        """충족 조건 개수 (0~5)."""
        return sum([
            self.earnings_pass,
            self.supply_pass,
            self.trend_pass,
            self.volume_pass,
            self.disparity_pass,
        ])


@dataclass
class ScreeningConfig:
    """스크리닝 파라미터 설정."""

    # 실적 조건
    min_earnings_growth_pct: float = 15.0  # YoY 영업이익 증가율 최소 (%)
    min_roe: float = 10.0  # ROE 최소 (%)

    # 수급 조건
    supply_lookback_days: int = 5  # 수급 조회 기간 (거래일)
    min_inst_foreign_buy_days: int = 3  # 기관+외국인 동시 순매수 최소 일수

    # 추세 조건
    require_ma_alignment: bool = True  # 20일 > 60일 > 120일 정배열 필수 여부

    # 거래대금 조건
    volume_lookback_days: int = 20
    min_daily_turnover_billion: float = 500.0  # 최소 일 거래대금 (억원)
    min_turnover_occurrence: int = 1  # 최소 발생 횟수

    # 이격도 조건
    disparity_min_pct: float = 98.0  # 20일 이격도 하한
    disparity_max_pct: float = 105.0  # 20일 이격도 상한

    # 결과 제한
    max_results: int = 30
    min_conditions_met: int = 5  # 최소 충족 조건 수 (ALL)

    # 점진적 완화 (30개 미달 시)
    enable_progressive_relaxation: bool = True
    relaxation_min_conditions: int = 2  # 최소 완화 허용 조건 수

    # 시장 필터
    markets: list[str] = field(default_factory=lambda: ["KOSPI", "KOSDAQ"])
    exclude_admin_stocks: bool = True  # 관리종목 제외
    exclude_etf: bool = True  # ETF 제외
