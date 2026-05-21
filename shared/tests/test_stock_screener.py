"""
Stock Screener Tests

StockScreener 모듈의 단위 테스트 스위트
5가지 조건검색 로직, 점수 산출, 후보 필터링, 점진적 완화 테스트
"""

import pytest
from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import pandas as pd
import numpy as np

from shared.analysis.stock_screener import (
    ScreeningScore,
    ScreeningConfig,
    StockScreener,
)


# ============================================
# Test Suite: ScreeningScore
# ============================================


class TestScreeningScore:
    """ScreeningScore 데이터클래스 테스트"""

    def test_default_values(self):
        """기본값으로 초기화"""
        score = ScreeningScore(symbol="005930")
        assert score.symbol == "005930"
        assert score.name == ""
        assert score.total_score == 0.0
        assert not score.earnings_pass
        assert not score.supply_pass
        assert not score.trend_pass
        assert not score.volume_pass
        assert not score.disparity_pass

    def test_all_conditions_met_true(self):
        """5조건 모두 충족"""
        score = ScreeningScore(
            symbol="005930",
            earnings_pass=True,
            supply_pass=True,
            trend_pass=True,
            volume_pass=True,
            disparity_pass=True,
        )
        assert score.all_conditions_met is True
        assert score.conditions_met_count == 5

    def test_all_conditions_met_false(self):
        """일부 조건만 충족"""
        score = ScreeningScore(
            symbol="005930",
            earnings_pass=True,
            supply_pass=True,
            trend_pass=False,
            volume_pass=True,
            disparity_pass=False,
        )
        assert score.all_conditions_met is False
        assert score.conditions_met_count == 3

    def test_zero_conditions_met(self):
        """조건 0개 충족"""
        score = ScreeningScore(symbol="000660")
        assert score.conditions_met_count == 0
        assert not score.all_conditions_met

    def test_near_52w_high_flag(self):
        """52주 신고가 근접 여부"""
        score = ScreeningScore(
            symbol="005930",
            current_price=Decimal("70000"),
            high_52w=Decimal("75000"),
            near_52w_high=True,
        )
        assert score.near_52w_high is True


# ============================================
# Test Suite: ScreeningConfig
# ============================================


class TestScreeningConfig:
    """ScreeningConfig 파라미터 테스트"""

    def test_default_config(self):
        """기본 설정값 확인"""
        config = ScreeningConfig()
        assert config.min_earnings_growth_pct == 15.0
        assert config.min_inst_foreign_buy_days == 3
        assert config.min_daily_turnover_billion == 500.0
        assert config.disparity_min_pct == 98.0
        assert config.disparity_max_pct == 105.0
        assert config.max_results == 30
        assert config.min_conditions_met == 5
        assert "KOSPI" in config.markets
        assert "KOSDAQ" in config.markets

    def test_custom_config(self):
        """커스텀 설정"""
        config = ScreeningConfig(
            min_earnings_growth_pct=20.0,
            min_daily_turnover_billion=1000.0,
            max_results=50,
        )
        assert config.min_earnings_growth_pct == 20.0
        assert config.min_daily_turnover_billion == 1000.0
        assert config.max_results == 50

    def test_progressive_relaxation_defaults(self):
        """점진적 완화 기본값 확인"""
        config = ScreeningConfig()
        assert config.enable_progressive_relaxation is True
        assert config.relaxation_min_conditions == 2


# ============================================
# Test Suite: StockScreener - Score Calculation
# ============================================


class TestScoreCalculation:
    """점수 산출 (_calculate_scores) 테스트"""

    def _make_screener(self) -> StockScreener:
        return StockScreener(ScreeningConfig())

    def test_perfect_score(self):
        """5조건 모두 충족 + 최고 수치 -- 최고 점수"""
        screener = self._make_screener()
        candidates = [
            ScreeningScore(
                symbol="005930",
                supply_pass=True,
                inst_foreign_buy_days=5,
                earnings_pass=True,
                earnings_growth_pct=60.0,
                roe=20.0,
                trend_pass=True,
                ma_alignment="정배열",
                near_52w_high=True,
                volume_pass=True,
                max_daily_turnover=1500.0,
                disparity_pass=True,
                disparity_20=101.0,
            ),
        ]

        result = screener._calculate_scores(candidates)

        assert len(result) == 1
        # 수급: 20+10=30, 실적: 15+10+2=27, 추세: 12+8+3=23, 거래: 10+5=15, 이격: 7+3=10
        # Total = 100 (capped)
        assert result[0].total_score == 100.0

    def test_zero_score(self):
        """아무 조건도 충족하지 않은 종목"""
        screener = self._make_screener()
        candidates = [
            ScreeningScore(symbol="999999"),
        ]

        result = screener._calculate_scores(candidates)
        assert result[0].total_score == 0.0

    def test_supply_only_score(self):
        """수급 조건만 충족 (30점 만점)"""
        screener = self._make_screener()

        # 외국인+기관 쌍끌이 4일
        candidates = [
            ScreeningScore(
                symbol="005930",
                supply_pass=True,
                inst_foreign_buy_days=4,
            ),
        ]
        result = screener._calculate_scores(candidates)
        assert result[0].total_score == 30.0  # 20 + 10

        # 3일
        candidates2 = [
            ScreeningScore(
                symbol="005931",
                supply_pass=True,
                inst_foreign_buy_days=3,
            ),
        ]
        result2 = screener._calculate_scores(candidates2)
        assert result2[0].total_score == 27.0  # 20 + 7

    def test_partial_supply_score(self):
        """한쪽만 순매수 (supply_pass=False, buy_days=1)"""
        screener = self._make_screener()
        candidates = [
            ScreeningScore(
                symbol="005930",
                supply_pass=False,
                inst_foreign_buy_days=1,
            ),
        ]
        result = screener._calculate_scores(candidates)
        assert result[0].total_score == 5.0

    def test_earnings_score_tiers(self):
        """실적 보너스 구간별 점수"""
        screener = self._make_screener()

        # 50%+ -> 15 + 10 = 25
        c1 = ScreeningScore(symbol="A", earnings_pass=True, earnings_growth_pct=55.0)
        # 30~49% -> 15 + 7 = 22
        c2 = ScreeningScore(symbol="B", earnings_pass=True, earnings_growth_pct=35.0)
        # 15~29% -> 15 + 3 = 18
        c3 = ScreeningScore(symbol="C", earnings_pass=True, earnings_growth_pct=18.0)

        result = screener._calculate_scores([c1, c2, c3])
        assert result[0].total_score == 25.0
        assert result[1].total_score == 22.0
        assert result[2].total_score == 18.0

    def test_earnings_with_roe_bonus(self):
        """ROE 15%+ 보너스 (+2)"""
        screener = self._make_screener()
        c = ScreeningScore(
            symbol="A",
            earnings_pass=True,
            earnings_growth_pct=20.0,
            roe=16.0,
        )
        result = screener._calculate_scores([c])
        # 15 + 3 + 2 = 20
        assert result[0].total_score == 20.0

    def test_trend_score_variants(self):
        """추세 점수 -- 정배열 / 정배열(초기)"""
        screener = self._make_screener()

        # 완벽 정배열: 12 + 8 = 20
        c1 = ScreeningScore(symbol="A", trend_pass=True, ma_alignment="정배열")
        # 초기 정배열: 12 + 5 = 17
        c2 = ScreeningScore(symbol="B", trend_pass=True, ma_alignment="정배열(초기)")

        result = screener._calculate_scores([c1, c2])
        assert result[0].total_score == 20.0
        assert result[1].total_score == 17.0

    def test_trend_52w_high_bonus(self):
        """52주 신고가 부근 보너스 (+3)"""
        screener = self._make_screener()
        c = ScreeningScore(symbol="A", near_52w_high=True)
        result = screener._calculate_scores([c])
        assert result[0].total_score == 3.0

    def test_volume_score_tiers(self):
        """거래대금 점수 -- 500억 이상 / 1000억 이상"""
        screener = self._make_screener()

        # 1000억 이상: 10 + 5 = 15
        c1 = ScreeningScore(symbol="A", volume_pass=True, max_daily_turnover=1200.0)
        # 500억 이상: 10
        c2 = ScreeningScore(symbol="B", volume_pass=True, max_daily_turnover=600.0)

        result = screener._calculate_scores([c1, c2])
        assert result[0].total_score == 15.0
        assert result[1].total_score == 10.0

    def test_disparity_optimal_range(self):
        """이격도 -- 최적 눌림목 타점 100~102%"""
        screener = self._make_screener()

        # 최적 구간: 7 + 3 = 10
        c1 = ScreeningScore(symbol="A", disparity_pass=True, disparity_20=101.0)
        # 일반 통과: 7
        c2 = ScreeningScore(symbol="B", disparity_pass=True, disparity_20=103.5)

        result = screener._calculate_scores([c1, c2])
        assert result[0].total_score == 10.0
        assert result[1].total_score == 7.0

    def test_score_capped_at_100(self):
        """점수는 100을 초과할 수 없음"""
        screener = self._make_screener()
        c = ScreeningScore(
            symbol="A",
            supply_pass=True, inst_foreign_buy_days=5,
            earnings_pass=True, earnings_growth_pct=100.0, roe=20.0,
            trend_pass=True, ma_alignment="정배열", near_52w_high=True,
            volume_pass=True, max_daily_turnover=2000.0,
            disparity_pass=True, disparity_20=101.0,
        )
        result = screener._calculate_scores([c])
        assert result[0].total_score <= 100.0


# ============================================
# Test Suite: StockScreener - Volume Candidates
# ============================================


class TestFetchVolumeCandidates:
    """거래대금 후보군 수집 테스트"""

    @pytest.fixture
    def screener(self):
        return StockScreener(ScreeningConfig(min_daily_turnover_billion=500.0))

    @pytest.mark.asyncio
    async def test_fetch_volume_candidates_success(self, screener):
        """정상적으로 거래대금 후보 수집"""
        mock_df = pd.DataFrame({
            "mksc_shrn_iscd": ["005930", "000660", "035720"],
            "hts_kor_isnm": ["삼성전자", "SK하이닉스", "카카오"],
            "acml_tr_pbmn": [
                str(800 * 100_000_000),
                str(600 * 100_000_000),
                str(300 * 100_000_000),
            ],
        })

        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            new_callable=AsyncMock,
            return_value=mock_df,
        ) as mock_thread:
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._fetch_volume_candidates()

        # 500억 이상인 2개만 선정
        assert len(result) == 2
        symbols = {r.symbol for r in result}
        assert "005930" in symbols
        assert "000660" in symbols
        assert all(r.volume_pass for r in result)

    @pytest.mark.asyncio
    async def test_fetch_volume_candidates_empty_df(self, screener):
        """빈 DataFrame 반환 시 빈 리스트"""
        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            new_callable=AsyncMock,
            return_value=pd.DataFrame(),
        ):
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._fetch_volume_candidates()

        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_fetch_volume_candidates_dedup(self, screener):
        """중복 종목코드 제거"""
        mock_df = pd.DataFrame({
            "mksc_shrn_iscd": ["005930", "005930"],
            "hts_kor_isnm": ["삼성전자", "삼성전자"],
            "acml_tr_pbmn": [
                str(800 * 100_000_000),
                str(900 * 100_000_000),
            ],
        })

        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            new_callable=AsyncMock,
            return_value=mock_df,
        ):
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._fetch_volume_candidates()

        assert len(result) == 1

    @pytest.mark.asyncio
    async def test_fetch_volume_candidates_exception(self, screener):
        """API 호출 실패 시 빈 리스트 반환 (예외 흡수)"""
        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            new_callable=AsyncMock,
            side_effect=Exception("API Error"),
        ):
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._fetch_volume_candidates()

        assert len(result) == 0


# ============================================
# Test Suite: StockScreener - Supply/Demand
# ============================================


class TestCheckSupplyDemand:
    """수급 조건 필터 테스트"""

    @pytest.fixture
    def screener(self):
        return StockScreener(ScreeningConfig())

    def _make_candidates(self, symbols: list[str]) -> list[ScreeningScore]:
        return [
            ScreeningScore(symbol=s, volume_pass=True, max_daily_turnover=600.0)
            for s in symbols
        ]

    @pytest.mark.asyncio
    async def test_dual_buy_pass(self, screener):
        """외국인+기관 쌍끌이 -> supply_pass=True"""
        candidates = self._make_candidates(["005930", "000660", "035720"])

        df_foreign = pd.DataFrame({
            "mksc_shrn_iscd": ["005930", "000660"],
            "ntby_qty": ["1000", "500"],
        })
        df_inst = pd.DataFrame({
            "mksc_shrn_iscd": ["005930", "035720"],
            "ntby_qty": ["800", "300"],
        })

        call_count = [0]

        async def mock_to_thread(func, *args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return df_foreign
            return df_inst

        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            side_effect=mock_to_thread,
        ):
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._check_supply_demand(candidates)

        s005930 = next(c for c in result if c.symbol == "005930")
        assert s005930.supply_pass is True
        assert s005930.inst_foreign_buy_days >= 3

        s000660 = next(c for c in result if c.symbol == "000660")
        assert s000660.supply_pass is False
        assert s000660.inst_foreign_buy_days == 1

    @pytest.mark.asyncio
    async def test_supply_demand_api_failure(self, screener):
        """API 실패 시 전원 통과 (안전 장치)"""
        candidates = self._make_candidates(["005930", "000660"])

        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            new_callable=AsyncMock,
            side_effect=Exception("Connection Error"),
        ):
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._check_supply_demand(candidates)

        assert all(c.supply_pass for c in result)


# ============================================
# Test Suite: StockScreener - Earnings Check
# ============================================


class TestCheckEarnings:
    """실적 조건 필터 테스트"""

    @pytest.fixture
    def screener(self):
        return StockScreener(ScreeningConfig(min_earnings_growth_pct=15.0))

    @pytest.mark.asyncio
    async def test_earnings_pass(self, screener):
        """영업이익 증가율 15% 이상 -> earnings_pass=True"""
        candidates = [
            ScreeningScore(symbol="005930", supply_pass=True),
        ]

        df_growth = pd.DataFrame({
            "bsop_prfi_grth": ["25.0"],
        })
        df_profit = pd.DataFrame({
            "roe_val": ["18.5"],
        })

        call_count = [0]

        async def mock_to_thread(func, *args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return df_growth
            return df_profit

        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            side_effect=mock_to_thread,
        ):
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._check_earnings(candidates)

        assert result[0].earnings_pass is True
        assert result[0].earnings_growth_pct == 25.0

    @pytest.mark.asyncio
    async def test_earnings_fail(self, screener):
        """영업이익 증가율 15% 미만 -> earnings_pass=False"""
        candidates = [
            ScreeningScore(symbol="005930", supply_pass=True),
        ]

        df_growth = pd.DataFrame({
            "bsop_prfi_grth": ["10.0"],
        })
        df_profit = pd.DataFrame({
            "roe_val": ["8.0"],
        })

        call_count = [0]

        async def mock_to_thread(func, *args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return df_growth
            return df_profit

        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            side_effect=mock_to_thread,
        ):
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._check_earnings(candidates)

        assert result[0].earnings_pass is False
        assert result[0].earnings_growth_pct == 10.0

    @pytest.mark.asyncio
    async def test_skip_non_supply_pass(self, screener):
        """supply_pass=False 종목은 실적 조회 생략"""
        candidates = [
            ScreeningScore(symbol="005930", supply_pass=False),
        ]

        with patch(
            "shared.analysis.screening_conditions.asyncio.to_thread",
            new_callable=AsyncMock,
        ) as mock_thread:
            with patch(
                "shared.clients.kis.functions.kis_auth.smart_sleep"
            ):
                result = await screener._check_earnings(candidates)

        # API 호출 안 함
        mock_thread.assert_not_called()
        assert result[0].earnings_pass is False


# ============================================
# Test Suite: StockScreener - Run Full Screening
# ============================================


class TestRunFullScreening:
    """전체 스크리닝 워크플로우 통합 테스트"""

    @pytest.mark.asyncio
    async def test_full_screening_pipeline(self):
        """전체 스크리닝 파이프라인 정상 동작"""
        screener = StockScreener(ScreeningConfig(max_results=5))

        mock_candidates = [
            ScreeningScore(
                symbol="005930", name="삼성전자", market="KOSPI",
                volume_pass=True, max_daily_turnover=800.0,
                supply_pass=True, inst_foreign_buy_days=4,
                earnings_pass=True, earnings_growth_pct=30.0,
                trend_pass=True, ma_alignment="정배열",
                disparity_pass=True, disparity_20=101.0,
            ),
            ScreeningScore(
                symbol="000660", name="SK하이닉스", market="KOSPI",
                volume_pass=True, max_daily_turnover=600.0,
                supply_pass=True, inst_foreign_buy_days=3,
                earnings_pass=True, earnings_growth_pct=20.0,
                trend_pass=True, ma_alignment="정배열(초기)",
                disparity_pass=True, disparity_20=104.0,
            ),
        ]

        # run_full_screening calls module-level functions, so patch them there
        with patch(
            "shared.analysis.stock_screener.fetch_volume_candidates",
            new_callable=AsyncMock, return_value=mock_candidates,
        ), patch(
            "shared.analysis.stock_screener.check_supply_demand",
            new_callable=AsyncMock, return_value=mock_candidates,
        ), patch(
            "shared.analysis.stock_screener.check_earnings",
            new_callable=AsyncMock, return_value=mock_candidates,
        ), patch(
            "shared.analysis.stock_screener.check_trend_and_disparity",
            new_callable=AsyncMock, return_value=mock_candidates,
        ):
            result = await screener.run_full_screening()

        assert len(result) <= 5
        assert len(result) == 2
        # 첫 번째(삼성전자)가 점수가 더 높아야 함
        assert result[0].total_score >= result[1].total_score
        assert result[0].symbol == "005930"

    @pytest.mark.asyncio
    async def test_full_screening_exception(self):
        """스크리닝 중 예외 발생 시 raise"""
        screener = StockScreener()

        # Patch the module-level function to raise directly
        with patch(
            "shared.analysis.stock_screener.fetch_volume_candidates",
            new_callable=AsyncMock,
            side_effect=RuntimeError("API Down"),
        ):
            with pytest.raises(RuntimeError, match="API Down"):
                await screener.run_full_screening()


# ============================================
# Test Suite: Progressive Relaxation
# ============================================


class TestProgressiveRelaxation:
    """점진적 조건 완화 테스트 -- 30개를 항상 채움"""

    def _make_candidates(self, count: int, conditions_met: int) -> list[ScreeningScore]:
        """주어진 조건 충족 수를 가진 후보 생성.

        5개 조건: volume, earnings, supply, trend, disparity 순서로 할당.
        """
        candidates = []
        # 5개 조건 flags를 정확히 conditions_met개만 True로 설정
        flags = [True] * conditions_met + [False] * (5 - conditions_met)
        for i in range(count):
            c = ScreeningScore(
                symbol=f"{i:06d}",
                name=f"종목{i}",
                volume_pass=flags[0],
                max_daily_turnover=600.0 if flags[0] else 0.0,
                earnings_pass=flags[1],
                supply_pass=flags[2],
                trend_pass=flags[3],
                disparity_pass=flags[4] if len(flags) > 4 else False,
                total_score=80.0 - i,
            )
            candidates.append(c)
        return candidates

    def test_all_5_conditions_enough(self):
        """5/5 조건 종목이 30개 이상이면 추가 완화 없음"""
        config = ScreeningConfig(max_results=30, enable_progressive_relaxation=True)
        screener = StockScreener(config)

        # 40개 전부 5/5
        candidates = self._make_candidates(40, 5)
        scored = screener._calculate_scores(candidates)
        result = screener._select_with_progressive_relaxation(scored)

        assert len(result) == 30
        # 모두 5조건 충족 (volume_pass는 이미 True이므로 총 5개)
        assert all(c.conditions_met_count == 5 for c in result)

    def test_relaxation_fills_30(self):
        """5/5가 10개, 4/5가 10개, 3/5가 15개 -> 30개 채워짐"""
        config = ScreeningConfig(max_results=30, enable_progressive_relaxation=True)
        screener = StockScreener(config)

        group5 = self._make_candidates(10, 5)  # 5조건
        group4 = self._make_candidates(10, 4)  # 4조건
        group3 = self._make_candidates(15, 3)  # 3조건

        # 심볼 중복 방지
        for i, c in enumerate(group4):
            c.symbol = f"4{i:05d}"
        for i, c in enumerate(group3):
            c.symbol = f"3{i:05d}"

        all_candidates = group5 + group4 + group3
        scored = screener._calculate_scores(all_candidates)
        result = screener._select_with_progressive_relaxation(scored)

        assert len(result) == 30

    def test_relaxation_down_to_2_conditions(self):
        """5/5가 0개일 때 2조건까지 완화"""
        config = ScreeningConfig(
            max_results=10,
            enable_progressive_relaxation=True,
            relaxation_min_conditions=2,
        )
        screener = StockScreener(config)

        # 2조건 충족 종목 15개
        candidates = self._make_candidates(15, 2)
        scored = screener._calculate_scores(candidates)
        result = screener._select_with_progressive_relaxation(scored)

        assert len(result) == 10

    def test_relaxation_fills_with_remaining(self):
        """조건 충족 종목이 전체적으로 부족하면 점수순으로 채움"""
        config = ScreeningConfig(
            max_results=10,
            enable_progressive_relaxation=True,
            relaxation_min_conditions=2,
        )
        screener = StockScreener(config)

        # 1조건만 충족하는 종목 20개 (relaxation_min=2이므로 1조건은 tier에 안 잡힘)
        candidates = self._make_candidates(20, 1)
        scored = screener._calculate_scores(candidates)
        result = screener._select_with_progressive_relaxation(scored)

        # remaining에서 점수순으로 채워짐
        assert len(result) == 10

    def test_relaxation_disabled(self):
        """완화 비활성화 시 엄격 AND만 적용"""
        config = ScreeningConfig(
            max_results=30,
            enable_progressive_relaxation=False,
        )
        screener = StockScreener(config)

        # 5/5: 3개, 4/5: 10개
        group5 = self._make_candidates(3, 5)
        group4 = self._make_candidates(10, 4)
        for i, c in enumerate(group4):
            c.symbol = f"4{i:05d}"

        all_candidates = group5 + group4
        scored = screener._calculate_scores(all_candidates)
        result = screener._select_with_progressive_relaxation(scored)

        # 엄격 모드: 5/5만 선정
        assert len(result) == 3
        assert all(c.all_conditions_met for c in result)

    def test_relaxation_priority_order(self):
        """완화 시 5조건 종목이 4조건 종목보다 먼저 선정됨"""
        config = ScreeningConfig(max_results=5, enable_progressive_relaxation=True)
        screener = StockScreener(config)

        # 5조건 2개 + 4조건 5개
        group5 = self._make_candidates(2, 5)
        group4 = self._make_candidates(5, 4)
        for i, c in enumerate(group4):
            c.symbol = f"4{i:05d}"
            c.total_score = 90.0  # 4조건이 점수는 더 높게 설정

        all_candidates = group5 + group4
        scored = screener._calculate_scores(all_candidates)
        result = screener._select_with_progressive_relaxation(scored)

        assert len(result) == 5
        # 처음 2개는 5조건 (threshold 5가 먼저)
        assert result[0].conditions_met_count == 5
        assert result[1].conditions_met_count == 5

    def test_no_candidates_returns_empty(self):
        """후보가 아예 없으면 빈 리스트"""
        config = ScreeningConfig(max_results=30, enable_progressive_relaxation=True)
        screener = StockScreener(config)

        result = screener._select_with_progressive_relaxation([])
        assert len(result) == 0

    def test_fewer_than_max_returns_all(self):
        """후보가 max_results보다 적으면 전부 반환"""
        config = ScreeningConfig(max_results=30, enable_progressive_relaxation=True)
        screener = StockScreener(config)

        candidates = self._make_candidates(5, 3)
        scored = screener._calculate_scores(candidates)
        result = screener._select_with_progressive_relaxation(scored)

        assert len(result) == 5


# ============================================
# Test Suite: StockScreener - Utility Methods
# ============================================


class TestScreenerUtilities:
    """유틸리티 메서드 테스트"""

    def test_get_top_n(self):
        """상위 N개 종목"""
        screener = StockScreener()
        screener._candidates = [
            ScreeningScore(symbol=f"00{i:04d}", total_score=100 - i)
            for i in range(10)
        ]
        top3 = screener.get_top_n(3)
        assert len(top3) == 3
        assert top3[0].total_score == 100

    def test_get_symbols(self):
        """종목코드 리스트 추출"""
        screener = StockScreener()
        screener._candidates = [
            ScreeningScore(symbol="005930"),
            ScreeningScore(symbol="000660"),
        ]
        assert screener.get_symbols() == ["005930", "000660"]

    def test_to_dataframe(self):
        """DataFrame 변환"""
        screener = StockScreener()
        screener._candidates = [
            ScreeningScore(
                symbol="005930", name="삼성전자", market="KOSPI",
                total_score=85.0, supply_pass=True, earnings_pass=True,
                trend_pass=True, volume_pass=True, disparity_pass=True,
            ),
        ]
        df = screener.to_dataframe()
        assert len(df) == 1
        assert df.iloc[0]["종목코드"] == "005930"
        assert df.iloc[0]["종목명"] == "삼성전자"

    def test_to_dataframe_empty(self):
        """빈 캔디데이트 시 빈 DataFrame"""
        screener = StockScreener()
        df = screener.to_dataframe()
        assert df.empty

    def test_summary(self):
        """요약 문자열 생성"""
        screener = StockScreener()
        screener._candidates = [
            ScreeningScore(
                symbol="005930", name="삼성전자",
                total_score=85.0,
                supply_pass=True, earnings_pass=True,
                trend_pass=True, volume_pass=True, disparity_pass=True,
            ),
        ]
        text = screener.summary()
        assert "005930" in text
        assert "삼성전자" in text
        assert "*" in text  # all_conditions_met

    def test_summary_empty(self):
        """빈 결과 요약"""
        screener = StockScreener()
        assert "없음" in screener.summary()
