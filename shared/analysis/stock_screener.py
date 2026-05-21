"""Stock Screener -- 조건검색 기반 30종목 스크리닝 엔진 (점진적 완화 지원).

KIS OpenAPI를 활용하여 다음 5가지 조건으로 종목을 필터링합니다:
1. [실적] 영업이익 증가율 YoY 15% 이상
2. [수급] 최근 5거래일 중 기관+외국인 순매수 3일 이상
3. [추세] 이동평균선 정배열 (20일선 > 60일선 > 120일선)
4. [거래대금] 최근 20일 이내 일 거래대금 500억 이상 발생 1회 이상
5. [타점/이격도] 20일 이동평균선 대비 이격도 98%~105%

조건을 모두 통과하는 종목이 30개 미만이면 **점진적 완화**를 수행합니다:
- 5/5 -> 4/5 -> 3/5 -> 2/5 순서로 조건을 완화하며 30개를 채웁니다.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import pandas as pd

from shared.core.logger import get_logger

from .screening_conditions import (
    check_earnings,
    check_supply_demand,
    check_trend_and_disparity,
    fetch_volume_candidates,
)
from .screening_types import ScreeningConfig, ScreeningScore

# Re-export types for backward compatibility
__all__ = ["StockScreener", "ScreeningConfig", "ScreeningScore"]

logger = get_logger(__name__)


class StockScreener:
    """한국 주식시장 종목 스크리닝 엔진.

    KIS OpenAPI의 ranking/screening 함수들을 활용하여
    수급.실적.차트.거래대금.이격도 5가지 조건으로 종목을 압축합니다.
    30개 미달 시 조건을 점진적으로 완화하여 항상 max_results개를 채웁니다.
    """

    def __init__(self, config: Optional[ScreeningConfig] = None):
        self.config = config or ScreeningConfig()
        self._candidates: list[ScreeningScore] = []

    async def run_full_screening(self) -> list[ScreeningScore]:
        """전체 스크리닝 프로세스를 실행한다.

        Returns:
            조건 충족 종목 리스트 (점수 내림차순, 최대 max_results개).
            점진적 완화로 30개를 항상 채운다.
        """
        logger.info("Starting full stock screening process...")
        start_time = datetime.now()

        try:
            # Step 1: 거래대금 상위 종목 후보군 수집 (1차 필터)
            logger.info("[Step 1/5] Fetching volume/turnover ranking candidates...")
            candidates = await fetch_volume_candidates(self.config)
            logger.info("Volume candidates: %d stocks", len(candidates))

            # Step 2: 수급 조건 평가
            logger.info("[Step 2/5] Checking supply/demand conditions...")
            candidates = await check_supply_demand(candidates, self.config)
            logger.info("After supply/demand evaluation: %d stocks", len(candidates))

            # Step 3: 실적 조건 평가
            logger.info("[Step 3/5] Checking earnings conditions...")
            candidates = await check_earnings(candidates, self.config)
            logger.info("After earnings evaluation: %d stocks", len(candidates))

            # Step 4: 차트/추세 조건 + 이격도 평가
            logger.info("[Step 4/5] Checking trend & disparity conditions...")
            candidates = await check_trend_and_disparity(candidates, self.config)
            logger.info("After trend/disparity evaluation: %d stocks", len(candidates))

            # Step 5: 종합 점수 산출
            logger.info("[Step 5/5] Calculating final scores...")
            candidates = self._calculate_scores(candidates)

            # Step 6: 점진적 완화로 30개 채우기
            result = self._select_with_progressive_relaxation(candidates)

            elapsed = (datetime.now() - start_time).total_seconds()
            logger.info(
                "Screening complete: %d stocks selected in %.1fs",
                len(result),
                elapsed,
            )
            self._candidates = result
            return result

        except Exception as e:
            logger.error("Screening failed: %s", str(e), exc_info=True)
            raise

    def _select_with_progressive_relaxation(
        self,
        candidates: list[ScreeningScore],
    ) -> list[ScreeningScore]:
        """점진적 완화로 max_results개 종목을 채운다.

        우선순위:
        1. 5/5 조건 모두 충족 -> 2. 4/5 -> 3. 3/5 -> 4. 2/5 -> 5. 점수순 나머지

        Args:
            candidates: 모든 후보 종목 (점수 계산 완료 상태).

        Returns:
            최대 max_results개 종목 (점수 내림차순).
        """
        max_results = self.config.max_results
        min_relaxation = self.config.relaxation_min_conditions

        if not self.config.enable_progressive_relaxation:
            # 완화 미사용 -- 기존 로직 (엄격 AND)
            strict = [c for c in candidates if c.all_conditions_met]
            strict.sort(key=lambda s: s.total_score, reverse=True)
            return strict[:max_results]

        selected: list[ScreeningScore] = []
        seen: set[str] = set()

        # 5조건 -> 4 -> 3 -> 2 순서로 완화
        for threshold in range(5, min_relaxation - 1, -1):
            tier = [
                c for c in candidates
                if c.conditions_met_count >= threshold and c.symbol not in seen
            ]
            tier.sort(key=lambda s: s.total_score, reverse=True)

            for c in tier:
                if len(selected) >= max_results:
                    break
                selected.append(c)
                seen.add(c.symbol)

            if len(selected) >= max_results:
                break

            if tier:
                logger.info(
                    "Progressive relaxation: %d/%d conditions -> added %d stocks (total: %d/%d)",
                    threshold,
                    5,
                    len(tier),
                    len(selected),
                    max_results,
                )

        # 그래도 부족하면 점수순으로 나머지 채움 (조건 1개 이상)
        if len(selected) < max_results:
            remaining = [c for c in candidates if c.symbol not in seen]
            remaining.sort(key=lambda s: s.total_score, reverse=True)
            for c in remaining:
                if len(selected) >= max_results:
                    break
                selected.append(c)
                seen.add(c.symbol)

            logger.info(
                "Filled remaining by score: total %d/%d",
                len(selected),
                max_results,
            )

        return selected

    def _calculate_scores(
        self, candidates: list[ScreeningScore]
    ) -> list[ScreeningScore]:
        """5가지 조건의 통과 여부와 세부 수치를 바탕으로 종합 점수를 산출한다.

        가중치: 수급 30 . 실적 25 . 추세 20 . 거래대금 15 . 이격도 10.
        """
        for c in candidates:
            score = 0.0

            # 수급 (30점)
            if c.supply_pass:
                score += 20.0
                if c.inst_foreign_buy_days >= 4:
                    score += 10.0
                elif c.inst_foreign_buy_days >= 3:
                    score += 7.0
            elif c.inst_foreign_buy_days >= 1:
                score += 5.0

            # 실적 (25점)
            if c.earnings_pass:
                score += 15.0
                if c.earnings_growth_pct >= 50:
                    score += 10.0
                elif c.earnings_growth_pct >= 30:
                    score += 7.0
                elif c.earnings_growth_pct >= 15:
                    score += 3.0
                if c.roe >= 15:
                    score += 2.0

            # 추세 (20점)
            if c.trend_pass:
                score += 12.0
                if c.ma_alignment == "정배열":
                    score += 8.0
                elif c.ma_alignment == "정배열(초기)":
                    score += 5.0
            if c.near_52w_high:
                score += 3.0

            # 거래대금 (15점)
            if c.volume_pass:
                score += 10.0
                if c.max_daily_turnover >= 1000:
                    score += 5.0

            # 이격도 (10점)
            if c.disparity_pass:
                score += 7.0
                if 100 <= c.disparity_20 <= 102:
                    score += 3.0

            c.total_score = min(score, 100.0)

        return candidates

    # --------------------------------------------------------------
    # Public Utilities
    # --------------------------------------------------------------

    async def _fetch_volume_candidates(self) -> list[ScreeningScore]:
        """거래대금 후보 수집 (위임)."""
        return await fetch_volume_candidates(self.config)

    async def _check_supply_demand(
        self, candidates: list[ScreeningScore]
    ) -> list[ScreeningScore]:
        """수급 조건 체크 (위임)."""
        return await check_supply_demand(candidates, self.config)

    async def _check_earnings(
        self, candidates: list[ScreeningScore]
    ) -> list[ScreeningScore]:
        """실적 조건 체크 (위임)."""
        return await check_earnings(candidates, self.config)

    async def _check_trend_and_disparity(
        self, candidates: list[ScreeningScore]
    ) -> list[ScreeningScore]:
        """추세/이격도 체크 (위임)."""
        return await check_trend_and_disparity(candidates, self.config)

    def get_top_n(self, n: int = 30) -> list[ScreeningScore]:
        """상위 N개 종목 반환."""
        return self._candidates[:n]

    def get_symbols(self) -> list[str]:
        """스크리닝된 종목코드 리스트 반환."""
        return [c.symbol for c in self._candidates]

    def to_dataframe(self) -> pd.DataFrame:
        """스크리닝 결과를 DataFrame으로 변환."""
        if not self._candidates:
            return pd.DataFrame()

        records = []
        for c in self._candidates:
            records.append({
                "종목코드": c.symbol,
                "종목명": c.name,
                "시장": c.market,
                "종합점수": round(c.total_score, 1),
                "충족조건수": c.conditions_met_count,
                "수급통과": "Y" if c.supply_pass else "N",
                "실적통과": "Y" if c.earnings_pass else "N",
                "추세통과": "Y" if c.trend_pass else "N",
                "거래대금통과": "Y" if c.volume_pass else "N",
                "이격도통과": "Y" if c.disparity_pass else "N",
                "영업이익증가율(%)": round(c.earnings_growth_pct, 1),
                "ROE(%)": round(c.roe, 1),
                "수급일수": c.inst_foreign_buy_days,
                "이동평균배열": c.ma_alignment,
                "이격도(20일)": round(c.disparity_20, 1),
                "최고거래대금(억)": round(c.max_daily_turnover, 0),
                "현재가": c.current_price,
                "52주고가근접": "Y" if c.near_52w_high else "",
            })

        return pd.DataFrame(records)

    def summary(self) -> str:
        """스크리닝 결과 요약 문자열."""
        if not self._candidates:
            return "스크리닝 결과 없음"

        lines = [
            f"=== 종목 스크리닝 결과 ({datetime.now().strftime('%Y-%m-%d %H:%M')}) ===",
            f"선정 종목 수: {len(self._candidates)}개",
            "",
        ]

        for i, c in enumerate(self._candidates, 1):
            status = "*" if c.all_conditions_met else f"({c.conditions_met_count}/5)"
            lines.append(
                f"  {i:2d}. [{c.symbol}] {c.name:10s} "
                f"점수:{c.total_score:5.1f} {status} "
                f"수급:{'Y' if c.supply_pass else 'N'} "
                f"실적:{'Y' if c.earnings_pass else 'N'} "
                f"추세:{'Y' if c.trend_pass else 'N'} "
                f"거래대금:{'Y' if c.volume_pass else 'N'} "
                f"이격도:{'Y' if c.disparity_pass else 'N'}"
            )

        return "\n".join(lines)
