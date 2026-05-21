"""
Daily Screener Scheduler Tests

DailyWatchlistScheduler 모듈의 단위 테스트 스위트
일일 워크플로우, 종목 우선순위 확정, DB 업데이트, 유틸리티 테스트
"""

import pytest
from datetime import datetime, time, timedelta, date
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock
from dataclasses import dataclass
import pandas as pd

from tradingbot.app.services.daily_screener_scheduler import (
    SchedulerConfig,
    DailyWatchlistScheduler,
)


# ============================================
# Test Suite: SchedulerConfig
# ============================================


class TestSchedulerConfig:
    """SchedulerConfig 설정값 테스트"""

    def test_default_values(self):
        """기본 설정"""
        config = SchedulerConfig()
        assert config.screening_time == time(8, 30)
        assert config.monitor_start_time == time(8, 50)
        assert config.monitor_end_time == time(15, 40)
        assert config.max_watchlist_size == 30
        assert config.watchlist_name == "AI일일관심종목"
        assert config.use_llm is False

    def test_custom_values(self):
        """커스텀 설정"""
        config = SchedulerConfig(
            screening_time=time(8, 0),
            max_watchlist_size=20,
            use_llm=False,
        )
        assert config.screening_time == time(8, 0)
        assert config.max_watchlist_size == 20
        assert config.use_llm is False


# ============================================
# Test Suite: DailyWatchlistScheduler - Init
# ============================================


class TestSchedulerInit:
    """초기화 테스트"""

    def test_default_initialization(self):
        """기본 초기화"""
        scheduler = DailyWatchlistScheduler()
        assert scheduler.config.max_watchlist_size == 30
        assert scheduler._is_running is False
        assert scheduler._current_watchlist == []

    def test_custom_config_initialization(self):
        """커스텀 설정으로 초기화"""
        config = SchedulerConfig(max_watchlist_size=20, use_llm=False)
        scheduler = DailyWatchlistScheduler(config=config)
        assert scheduler.config.max_watchlist_size == 20
        assert scheduler.config.use_llm is False


# ============================================
# Test Suite: DailyWatchlistScheduler - Finalize Watchlist
# ============================================


class TestFinalizeWatchlist:
    """최종 종목 확정 (_finalize_watchlist) 우선순위 로직 테스트"""

    @pytest.fixture
    def scheduler(self):
        config = SchedulerConfig(max_watchlist_size=10)
        return DailyWatchlistScheduler(config=config)

    def _make_llm_rec(self, symbol: str, name: str = "", theme: str = "", reason: str = ""):
        """LLMRecommendation 모의 객체"""
        return MagicMock(symbol=symbol, name=name, theme=theme, reason=reason)

    @pytest.mark.asyncio
    async def test_priority_1_both_recommended(self, scheduler):
        """Pass 1: 스크리너 + LLM 모두 추천 -> 최우선"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
            {"symbol": "000660", "name": "SK하이닉스", "score": 80.0, "conditions_met": 4},
        ]
        llm_result = {
            "recommendations": [self._make_llm_rec("005930", "삼성전자")],
            "excluded": [],
        }

        result = await scheduler._finalize_watchlist(screening, llm_result)

        # 005930은 최우선 (스크리너 + LLM)
        sym_005930 = next(s for s in result if s["symbol"] == "005930")
        assert sym_005930["priority"] == "high"
        assert sym_005930["llm_recommended"] is True

    @pytest.mark.asyncio
    async def test_priority_2_screener_5_conditions(self, scheduler):
        """Pass 2: 스크리너 5조건 모두 충족 -> 높은 우선"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
            {"symbol": "000660", "name": "SK하이닉스", "score": 70.0, "conditions_met": 3},
        ]
        llm_result = {"recommendations": [], "excluded": []}

        result = await scheduler._finalize_watchlist(screening, llm_result)

        sym_005930 = next(s for s in result if s["symbol"] == "005930")
        assert sym_005930["priority"] == "high"

    @pytest.mark.asyncio
    async def test_priority_3_llm_only(self, scheduler):
        """Pass 3: LLM만 추천 (스크리너에 없는 종목)"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
        ]
        llm_result = {
            "recommendations": [
                self._make_llm_rec("068270", "셀트리온", "바이오", "FDA 승인"),
            ],
            "excluded": [],
        }

        result = await scheduler._finalize_watchlist(screening, llm_result)

        llm_only = next(s for s in result if s["symbol"] == "068270")
        assert llm_only["priority"] == "medium"
        assert llm_only["llm_recommended"] is True
        assert llm_only["score"] == 50.0  # 기본 점수

    @pytest.mark.asyncio
    async def test_priority_4_remaining_screener(self, scheduler):
        """Pass 4: 남은 스크리너 상위 종목으로 채움"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 4},
            {"symbol": "000660", "name": "SK하이닉스", "score": 80.0, "conditions_met": 3},
        ]
        llm_result = {"recommendations": [], "excluded": []}

        result = await scheduler._finalize_watchlist(screening, llm_result)

        # conditions_met < 5이므로 Pass 2 아님, Pass 4로 편입
        sym_000660 = next(s for s in result if s["symbol"] == "000660")
        assert sym_000660["priority"] == "low"

    @pytest.mark.asyncio
    async def test_excluded_symbols_filtered(self, scheduler):
        """LLM 제외 종목 -> 최종 리스트에서 제외"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
            {"symbol": "035720", "name": "카카오", "score": 70.0, "conditions_met": 4},
        ]
        llm_result = {
            "recommendations": [],
            "excluded": [{"symbol": "035720", "reason": "수급 악화"}],
        }

        result = await scheduler._finalize_watchlist(screening, llm_result)

        symbols = {s["symbol"] for s in result}
        assert "035720" not in symbols

    @pytest.mark.asyncio
    async def test_max_watchlist_size_enforced(self, scheduler):
        """max_watchlist_size 초과 시 잘림"""
        screening = [
            {"symbol": f"{i:06d}", "name": f"종목{i}", "score": 90 - i, "conditions_met": 5}
            for i in range(20)
        ]
        llm_result = {"recommendations": [], "excluded": []}

        result = await scheduler._finalize_watchlist(screening, llm_result)

        assert len(result) <= scheduler.config.max_watchlist_size
        assert len(result) == 10

    @pytest.mark.asyncio
    async def test_no_duplicates(self, scheduler):
        """중복 종목 없음"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
        ]
        llm_result = {
            "recommendations": [self._make_llm_rec("005930", "삼성전자")],
            "excluded": [],
        }

        result = await scheduler._finalize_watchlist(screening, llm_result)

        symbols = [s["symbol"] for s in result]
        assert len(symbols) == len(set(symbols))  # 중복 없음

    @pytest.mark.asyncio
    async def test_sorted_by_score_desc(self, scheduler):
        """결과가 점수 내림차순으로 정렬됨"""
        screening = [
            {"symbol": "000660", "name": "SK하이닉스", "score": 70.0, "conditions_met": 5},
            {"symbol": "005930", "name": "삼성전자", "score": 95.0, "conditions_met": 5},
        ]
        llm_result = {"recommendations": [], "excluded": []}

        result = await scheduler._finalize_watchlist(screening, llm_result)

        scores = [s["score"] for s in result]
        assert scores == sorted(scores, reverse=True)

    @pytest.mark.asyncio
    async def test_no_llm_result(self, scheduler):
        """LLM 미사용 (llm_result=None) -> 스크리너 결과만"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
            {"symbol": "000660", "name": "SK하이닉스", "score": 80.0, "conditions_met": 4},
        ]

        result = await scheduler._finalize_watchlist(screening, None)

        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_internal_state_updated(self, scheduler):
        """_current_watchlist 내부 상태 업데이트"""
        screening = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
        ]

        await scheduler._finalize_watchlist(screening, None)

        assert len(scheduler._current_watchlist) == 1
        assert scheduler._current_watchlist[0]["symbol"] == "005930"


# ============================================
# Test Suite: DailyWatchlistScheduler - Run Screening
# ============================================


class TestRunScreening:
    """_run_screening 메서드 테스트"""

    @pytest.mark.asyncio
    async def test_run_screening_converts_to_dicts(self):
        """스크리닝 결과를 dict 리스트로 변환"""
        scheduler = DailyWatchlistScheduler()

        mock_score = MagicMock()
        mock_score.symbol = "005930"
        mock_score.name = "삼성전자"
        mock_score.market = "KOSPI"
        mock_score.total_score = 85.0
        mock_score.conditions_met_count = 5
        mock_score.earnings_growth_pct = 25.0
        mock_score.roe = 15.0
        mock_score.ma_alignment = "정배열"
        mock_score.disparity_20 = 101.0
        mock_score.max_daily_turnover = 800.0
        mock_score.supply_pass = True
        mock_score.earnings_pass = True
        mock_score.trend_pass = True
        mock_score.volume_pass = True
        mock_score.disparity_pass = True
        mock_score.current_price = 72000
        mock_score.high_52w = 78000
        mock_score.near_52w_high = True

        mock_screener_cls = MagicMock()
        mock_screener_instance = mock_screener_cls.return_value
        mock_screener_instance.run_full_screening = AsyncMock(return_value=[mock_score])

        with patch.dict(
            "sys.modules",
            {"shared.analysis.stock_screener": MagicMock(
                StockScreener=mock_screener_cls,
                ScreeningConfig=MagicMock(),
            )},
        ):
            result = await scheduler._run_screening()

        assert len(result) == 1
        assert result[0]["symbol"] == "005930"
        assert result[0]["score"] == 85.0
        assert result[0]["conditions_met"] == 5


# ============================================
# Test Suite: DailyWatchlistScheduler - Run Daily Cycle
# ============================================


class TestRunDailyCycle:
    """run_daily_cycle 통합 테스트"""

    @pytest.mark.asyncio
    async def test_full_cycle_success(self):
        """전체 일일 워크플로우 정상 동작"""
        config = SchedulerConfig(use_llm=True, max_watchlist_size=10)
        scheduler = DailyWatchlistScheduler(config=config)

        screening_data = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
        ]

        llm_data = {
            "themes": ["AI"],
            "sentiment": "bullish",
            "count": 1,
            "recommendations": [],
            "excluded": [],
        }

        with patch.object(
            scheduler, "_run_screening", new_callable=AsyncMock, return_value=screening_data
        ), patch.object(
            scheduler, "_run_llm_analysis", new_callable=AsyncMock, return_value=llm_data
        ), patch.object(
            scheduler, "_update_db_watchlist", new_callable=AsyncMock
        ), patch.object(
            scheduler, "_start_monitoring", new_callable=AsyncMock
        ):
            report = await scheduler.run_daily_cycle()

        assert "screening" in report
        assert report["screening"]["total_candidates"] == 1
        assert "watchlist" in report
        assert report["monitoring"]["status"] == "completed"

    @pytest.mark.asyncio
    async def test_cycle_without_llm(self):
        """LLM 비활성화 시 Step 2 스킵"""
        config = SchedulerConfig(use_llm=False, max_watchlist_size=10)
        scheduler = DailyWatchlistScheduler(config=config)

        screening_data = [
            {"symbol": "005930", "name": "삼성전자", "score": 90.0, "conditions_met": 5},
        ]

        with patch.object(
            scheduler, "_run_screening", new_callable=AsyncMock, return_value=screening_data
        ), patch.object(
            scheduler, "_run_llm_analysis", new_callable=AsyncMock
        ) as mock_llm, patch.object(
            scheduler, "_update_db_watchlist", new_callable=AsyncMock
        ), patch.object(
            scheduler, "_start_monitoring", new_callable=AsyncMock
        ):
            report = await scheduler.run_daily_cycle()

        # LLM 비활성화 시 _run_llm_analysis 호출 안 됨
        mock_llm.assert_not_called()

    @pytest.mark.asyncio
    async def test_cycle_handles_exception(self):
        """워크플로우 중 예외 발생 시 report에 에러 기록"""
        scheduler = DailyWatchlistScheduler()

        with patch.object(
            scheduler, "_run_screening", new_callable=AsyncMock,
            side_effect=RuntimeError("API down"),
        ):
            report = await scheduler.run_daily_cycle()

        assert "error" in report
        assert "API down" in report["error"]


# ============================================
# Test Suite: DailyWatchlistScheduler - Market Closed
# ============================================


class TestIsMarketClosed:
    """휴장일 체크 테스트"""

    @pytest.mark.asyncio
    async def test_weekend_closed(self):
        """주말은 휴장"""
        scheduler = DailyWatchlistScheduler()

        # 토요일 (weekday=5)
        with patch(
            "tradingbot.app.services.daily_screener_scheduler.datetime"
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2025, 1, 18, 8, 30)  # Saturday
            result = await scheduler._is_market_closed()

        assert result is True

    @pytest.mark.asyncio
    async def test_weekday_open(self):
        """평일은 개장 (공휴일 API 확인 포함)"""
        scheduler = DailyWatchlistScheduler()

        with patch(
            "tradingbot.app.services.daily_screener_scheduler.datetime"
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2025, 1, 15, 8, 30)  # Wednesday
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)

            # chk_holiday API가 빈 DataFrame 반환 (공휴일 아님)
            with patch(
                "tradingbot.app.services.daily_screener_scheduler.asyncio.to_thread",
                new_callable=AsyncMock,
                return_value=pd.DataFrame(),
            ):
                result = await scheduler._is_market_closed()

        assert result is False

    @pytest.mark.asyncio
    async def test_holiday_api_exception(self):
        """공휴일 API 실패 시 개장으로 간주"""
        scheduler = DailyWatchlistScheduler()

        with patch(
            "tradingbot.app.services.daily_screener_scheduler.datetime"
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2025, 1, 15, 8, 30)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)

            with patch(
                "tradingbot.app.services.daily_screener_scheduler.asyncio.to_thread",
                new_callable=AsyncMock,
                side_effect=Exception("API Error"),
            ):
                result = await scheduler._is_market_closed()

        assert result is False


# ============================================
# Test Suite: DailyWatchlistScheduler - Control
# ============================================


class TestSchedulerControl:
    """스케줄러 제어 테스트"""

    def test_stop(self):
        """스케줄러 중지"""
        scheduler = DailyWatchlistScheduler()
        scheduler._is_running = True
        scheduler._monitor = MagicMock()

        scheduler.stop()

        assert scheduler._is_running is False
        scheduler._monitor.stop.assert_called_once()

    def test_get_current_watchlist(self):
        """현재 워치리스트 반환"""
        scheduler = DailyWatchlistScheduler()
        scheduler._current_watchlist = [{"symbol": "005930"}]
        assert scheduler.get_current_watchlist() == [{"symbol": "005930"}]

    def test_get_daily_report(self):
        """일일 리포트 반환"""
        scheduler = DailyWatchlistScheduler()
        scheduler._daily_report = {"date": "2025-01-15"}
        assert scheduler.get_daily_report()["date"] == "2025-01-15"


# ============================================
# Test Suite: DailyWatchlistScheduler - Print Watchlist
# ============================================


class TestPrintWatchlist:
    """워치리스트 출력 테스트"""

    def test_print_empty(self, capsys):
        """빈 워치리스트 출력"""
        scheduler = DailyWatchlistScheduler()
        scheduler.print_watchlist()
        captured = capsys.readouterr()
        assert "비어있습니다" in captured.out

    def test_print_with_data(self, capsys):
        """데이터 있는 워치리스트 출력"""
        scheduler = DailyWatchlistScheduler()
        scheduler._current_watchlist = [
            {
                "symbol": "005930",
                "name": "삼성전자",
                "score": 90.0,
                "conditions_met": 5,
                "priority": "high",
                "llm_recommended": True,
            },
        ]
        scheduler.print_watchlist()
        captured = capsys.readouterr()
        assert "005930" in captured.out
        assert "삼성전자" in captured.out
        assert "총 1개" in captured.out


# ============================================
# Test Suite: DailyWatchlistScheduler - DB Update
# ============================================


class TestUpdateDBWatchlist:
    """DB 업데이트 테스트 (non-critical 실패 허용)"""

    @pytest.mark.asyncio
    async def test_db_update_failure_non_critical(self):
        """DB 연결 실패 시 예외 흡수 (non-critical)"""
        scheduler = DailyWatchlistScheduler()
        watchlist = [{"symbol": "005930"}]

        # get_session is imported locally inside _update_db_watchlist,
        # patch the module it imports from
        mock_session_module = MagicMock()
        mock_session_module.get_session.side_effect = Exception("No DB")

        with patch.dict("sys.modules", {
            "shared.database.session": mock_session_module,
            "shared.database.models.watchlist": MagicMock(),
            "sqlalchemy": MagicMock(),
        }):
            # Should NOT raise -- DB failure is non-critical
            await scheduler._update_db_watchlist(watchlist)


# ============================================
# Test Suite: DailyWatchlistScheduler - Gather Market Context
# ============================================


class TestGatherMarketContext:
    """시장 상황 수집 테스트"""

    @pytest.mark.asyncio
    async def test_gather_market_context_returns_string(self):
        """시장 데이터 수집 결과는 문자열"""
        scheduler = DailyWatchlistScheduler()
        context = await scheduler._gather_market_context()
        assert isinstance(context, str)
        assert len(context) > 0
