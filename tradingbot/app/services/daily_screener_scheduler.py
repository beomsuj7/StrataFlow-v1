"""
Daily Watchlist Scheduler -- 매일 30종목 관심리스트 자동 갱신 + WebSocket 감시

매일 장 시작 전(08:00~08:50) 자동으로:
1. StockScreener로 조건검색 (수급/실적/추세/거래대금/이격도)
2. LLMStockRecommender로 AI 분석 + 테마 매칭
3. 최종 30종목 워치리스트 확정
4. WatchlistMonitor (KIS WebSocket) 연결하여 실시간 감시 시작
5. DB 워치리스트 테이블 업데이트

사용법:
    # 독립 실행
    python -m tradingbot.app.services.daily_screener_scheduler

    # 코드에서 사용
    scheduler = DailyWatchlistScheduler()
    await scheduler.run_daily_cycle()
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Optional, Any

import pandas as pd

from shared.core.logger import get_logger

logger = get_logger(__name__)

# ------------------------------------------------------------------------------
# 설정
# ------------------------------------------------------------------------------


@dataclass
class SchedulerConfig:
    """스케줄러 설정"""

    # 스크리닝 실행 시간 (장 시작 전)
    screening_time: time = field(default_factory=lambda: time(8, 30))

    # WebSocket 감시 시작 시간 (장 시작)
    monitor_start_time: time = field(default_factory=lambda: time(8, 50))

    # 감시 종료 시간 (장 마감 후)
    monitor_end_time: time = field(default_factory=lambda: time(15, 40))

    # 알림 리셋 시간 (매일 장 시작 전)
    alert_reset_time: time = field(default_factory=lambda: time(8, 45))

    # 최대 종목 수
    max_watchlist_size: int = 30

    # DB 워치리스트 이름
    watchlist_name: str = "AI일일관심종목"

    # 자동 반복 여부
    auto_loop: bool = True

    # LLM 사용 여부 (기본값: False -- 명시적 호출 시에만 LLM 사용)
    use_llm: bool = False

    # 시장 상황 소스 (뉴스 API가 있으면 활용)
    market_context_source: str = "auto"  # auto / manual / none


# ------------------------------------------------------------------------------
# Daily Watchlist Scheduler
# ------------------------------------------------------------------------------


class DailyWatchlistScheduler:
    """
    매일 30종목 관심리스트를 자동 갱신하고 KIS WebSocket 감시를 연결하는 스케줄러.
    
    워크플로우:
    1. 08:30 -- 조건검색 (StockScreener) 실행
    2. 08:35 -- LLM 분석 + 추천 (LLMStockRecommender) 
    3. 08:40 -- 최종 30종목 확정 + DB 업데이트
    4. 08:45 -- 알림 상태 초기화
    5. 08:50 -- KIS WebSocket 감시 시작 (WatchlistMonitor)
    6. 15:40 -- 감시 종료 + 일일 리포트
    """

    def __init__(self, config: Optional[SchedulerConfig] = None):
        self.config = config or SchedulerConfig()
        self._screener = None
        self._recommender = None
        self._monitor = None
        self._current_watchlist: list[dict] = []
        self._is_running = False
        self._daily_report: dict = {}

    # ----------------------------------------------------------------------
    # Core Workflow
    # ----------------------------------------------------------------------

    async def run_daily_cycle(self) -> dict:
        """
        일일 워크플로우 전체를 한 번 실행합니다.
        
        Returns:
            일일 리포트 딕셔너리
        """
        logger.info("=" * 60)
        logger.info("Starting daily watchlist cycle -- %s", datetime.now().strftime("%Y-%m-%d %H:%M"))
        logger.info("=" * 60)

        report = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "started_at": datetime.now().isoformat(),
            "screening": {},
            "llm_analysis": {},
            "watchlist": {},
            "monitoring": {},
        }

        try:
            # Step 1: 조건검색
            screening_result = await self._run_screening()

            # Step 1.5: KIS 시장 데이터로 후보 강화
            screening_result = await self._enrich_with_kis(screening_result)

            report["screening"] = {
                "total_candidates": len(screening_result),
                "top5": [
                    {"symbol": s["symbol"], "name": s["name"], "score": s["score"]}
                    for s in screening_result[:5]
                ],
            }

            # Step 2: LLM 분석
            llm_result = None
            if self.config.use_llm:
                llm_result = await self._run_llm_analysis(screening_result)
                report["llm_analysis"] = {
                    "themes": llm_result.get("themes", []),
                    "sentiment": llm_result.get("sentiment", "N/A"),
                    "recommendation_count": llm_result.get("count", 0),
                }

            # Step 3: 최종 종목 확정
            final_watchlist = await self._finalize_watchlist(screening_result, llm_result)
            report["watchlist"] = {
                "size": len(final_watchlist),
                "symbols": [w["symbol"] for w in final_watchlist],
            }

            # Step 4: DB 업데이트
            await self._update_db_watchlist(final_watchlist)

            # Step 5: 모니터 시작 (비동기 -- 장 종료까지 계속 실행)
            report["monitoring"] = {"status": "started"}
            self._daily_report = report

            logger.info(
                "Daily cycle setup complete. Watchlist: %d stocks. Starting monitor...",
                len(final_watchlist),
            )

            # 모니터 시작 (이 시점부터 장 종료까지 blocking)
            await self._start_monitoring(final_watchlist)

            report["monitoring"]["status"] = "completed"
            report["completed_at"] = datetime.now().isoformat()

        except Exception as e:
            logger.error("Daily cycle failed: %s", str(e), exc_info=True)
            report["error"] = str(e)

        self._daily_report = report
        return report

    async def run_continuous(self) -> None:
        """
        매일 자동으로 반복 실행합니다.
        
        장 시작 전 스크리닝 -> 장중 감시 -> 장 종료 -> 다음 날 대기 루프
        """
        logger.info("Starting continuous daily watchlist scheduler...")
        self._is_running = True

        while self._is_running:
            try:
                now = datetime.now()

                # 오늘 스크리닝 시간까지 대기
                screening_dt = datetime.combine(now.date(), self.config.screening_time)
                if now > screening_dt:
                    # 이미 스크리닝 시간이 지났으면 내일로
                    screening_dt += timedelta(days=1)

                wait_seconds = (screening_dt - now).total_seconds()
                logger.info(
                    "Next screening at %s (in %.0f minutes)",
                    screening_dt.strftime("%Y-%m-%d %H:%M"),
                    wait_seconds / 60,
                )
                await asyncio.sleep(wait_seconds)

                # 주말/공휴일 체크
                if await self._is_market_closed():
                    logger.info("Market is closed today. Skipping...")
                    continue

                # 일일 사이클 실행
                await self.run_daily_cycle()

            except asyncio.CancelledError:
                logger.info("Scheduler cancelled.")
                break
            except Exception as e:
                logger.error("Scheduler error: %s. Retrying tomorrow...", str(e))
                await asyncio.sleep(3600)  # 1시간 후 재시도

        logger.info("Continuous scheduler stopped.")

    def stop(self) -> None:
        """스케줄러 중지"""
        self._is_running = False
        if self._monitor:
            self._monitor.stop()
        logger.info("Scheduler stop requested.")

    # ----------------------------------------------------------------------
    # Step 1.5: KIS 데이터 강화
    # ----------------------------------------------------------------------

    async def _enrich_with_kis(self, candidates: list[dict]) -> list[dict]:
        """Enrich screening candidates with KIS market_cap and near_new_highlow data."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            # Fetch market-wide ranking data (single API call)
            mc_df = await asyncio.to_thread(dsf.market_cap)
            ka.smart_sleep()
            mc_map: dict = {}
            if mc_df is not None and not mc_df.empty:
                for _, row in mc_df.iterrows():
                    sym = row.get("mksc_shrn_iscd", row.get("pdno", ""))
                    mc_map[sym] = {
                        "market_cap": row.get("stck_avls", 0),
                        "market_cap_rank": row.get("data_rank", 0),
                    }

            nh_df = await asyncio.to_thread(dsf.near_new_highlow)
            ka.smart_sleep()
            nh_map: dict = {}
            if nh_df is not None and not nh_df.empty:
                for _, row in nh_df.iterrows():
                    sym = row.get("mksc_shrn_iscd", row.get("pdno", ""))
                    nh_map[sym] = {
                        "near_high": True,
                    }

            for cand in candidates:
                sym = cand.get("symbol", "")
                if sym in mc_map:
                    cand.update(mc_map[sym])
                if sym in nh_map:
                    cand["near_new_high"] = True

            logger.info("[Step 1.5] KIS enrichment: market_cap=%d, near_highlow=%d entries", len(mc_map), len(nh_map))
        except Exception as exc:
            logger.warning("[Step 1.5] KIS enrichment failed (non-fatal): %s", exc)

        return candidates

    # ----------------------------------------------------------------------
    # Step 1: 조건검색
    # ----------------------------------------------------------------------

    async def _run_screening(self) -> list[dict]:
        """StockScreener를 실행하여 기술적 조건검색 수행."""
        from shared.analysis.stock_screener import StockScreener
        from shared.analysis.screening_types import ScreeningConfig

        logger.info("[Step 1] Running stock screener...")

        config = ScreeningConfig(max_results=50)  # 여유분 포함 50개
        self._screener = StockScreener(config)

        results = await self._screener.run_full_screening()

        # dict 리스트로 변환
        candidates = []
        for r in results:
            candidates.append({
                "symbol": r.symbol,
                "name": r.name,
                "market": r.market,
                "score": r.total_score,
                "conditions_met": r.conditions_met_count,
                "earnings_growth_pct": r.earnings_growth_pct,
                "roe": r.roe,
                "ma_alignment": r.ma_alignment,
                "disparity_20": r.disparity_20,
                "max_daily_turnover": r.max_daily_turnover,
                "supply_pass": r.supply_pass,
                "earnings_pass": r.earnings_pass,
                "trend_pass": r.trend_pass,
                "volume_pass": r.volume_pass,
                "disparity_pass": r.disparity_pass,
                "current_price": r.current_price,
                "high_52w": r.high_52w,
                "near_52w_high": r.near_52w_high,
            })

        logger.info("[Step 1] Screener found %d candidates", len(candidates))
        return candidates

    # ----------------------------------------------------------------------
    # Step 2: LLM 분석
    # ----------------------------------------------------------------------

    async def _run_llm_analysis(self, candidates: list[dict]) -> dict:
        """LLM으로 시장 테마 분석 및 종목 추천"""
        from shared.analysis.llm_stock_recommender import LLMStockRecommender

        logger.info("[Step 2] Running LLM analysis...")

        self._recommender = LLMStockRecommender()

        # 시장 컨텍스트 수집
        market_context = await self._gather_market_context()

        result = await self._recommender.recommend(
            screener_candidates=candidates,
            market_context=market_context,
            target_count=self.config.max_watchlist_size,
        )

        return {
            "themes": result.analysis.leading_themes,
            "sentiment": result.analysis.market_sentiment,
            "count": len(result.recommendations),
            "recommendations": result.recommendations,
            "excluded": result.excluded_symbols,
        }

    async def _gather_market_context(self) -> str:
        """시장 상황 정보를 수집합니다. (지수 데이터 + 최근 고감성 뉴스)"""
        context_lines = []
        context_lines.append(f"데이터 수집 시각: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

        # 1. KOSPI/KOSDAQ 지수 via PriceProvider
        try:
            from shared.clients.price_provider import PriceProvider
            pp = PriceProvider(max_staleness_sec=600.0)
            for idx_sym, idx_name in [("0001", "KOSPI"), ("2001", "KOSDAQ")]:
                try:
                    result = await pp.get_price(idx_sym)
                    if result:
                        context_lines.append(f"- {idx_name} 지수: {result.price:,.0f} (source: {result.source.value})")
                except Exception:
                    pass
        except Exception as e:
            logger.debug("PriceProvider unavailable for index: %s", e)

        # 2. 최근 고감성 뉴스 (DB 기반)
        try:
            from shared.database.session import get_session_factory
            from sqlalchemy import text as sa_text
            sf = get_session_factory()
            async with sf() as sess:
                rows = (await sess.execute(sa_text(
                    "SELECT title, source, sentiment_score "
                    "FROM news "
                    "WHERE published_at >= NOW() - INTERVAL '24 hours' "
                    "  AND sentiment_score IS NOT NULL "
                    "ORDER BY sentiment_score DESC "
                    "LIMIT 10"
                ))).fetchall()
                if rows:
                    context_lines.append("\n최근 24시간 주요 긍정 뉴스:")
                    for r in rows:
                        context_lines.append(f"  - [{r[1]}] {r[0]} (감성:{r[2]:.2f})")
        except Exception as e:
            logger.debug("Failed to fetch recent news for context: %s", e)

        if len(context_lines) <= 1:
            context_lines.append("시장 상황 데이터 수집 실패. 일반적인 분석 요망.")

        return "\n".join(context_lines)

    # ----------------------------------------------------------------------
    # Step 3: 최종 종목 확정
    # ----------------------------------------------------------------------

    async def _finalize_watchlist(
        self, screening_result: list[dict], llm_result: Optional[dict]
    ) -> list[dict]:
        """
        스크리닝 결과 + LLM 추천을 결합하여 최종 30종목을 확정합니다.
        
        우선순위:
        1. 스크리너 + LLM 모두 추천 = 최우선
        2. 스크리너 상위 (5조건 모두 충족) = 높은 우선
        3. LLM만 추천 (시장 테마 부합) = 중간 우선
        4. 나머지 스크리너 상위 종목으로 채움
        """
        logger.info("[Step 3] Finalizing watchlist...")

        final: list[dict] = []
        seen_symbols: set[str] = set()

        # LLM 추천 종목 리스트
        llm_symbols: set[str] = set()
        llm_recs: dict[str, Any] = {}
        if llm_result and "recommendations" in llm_result:
            for rec in llm_result["recommendations"]:
                sym = rec.symbol if hasattr(rec, "symbol") else rec.get("symbol", "")
                llm_symbols.add(sym)
                llm_recs[sym] = rec

        # LLM 제외 종목
        excluded_symbols: set[str] = set()
        if llm_result and "excluded" in llm_result:
            for ex in llm_result["excluded"]:
                sym = ex.get("symbol", "")
                if sym:
                    excluded_symbols.add(sym)

        # Pass 1: 스크리너 + LLM 동시 추천 (최고 우선)
        for c in screening_result:
            if c["symbol"] in llm_symbols and c["symbol"] not in excluded_symbols:
                c["priority"] = "high"
                c["llm_recommended"] = True
                if c["symbol"] not in seen_symbols:
                    final.append(c)
                    seen_symbols.add(c["symbol"])

        # Pass 2: 스크리너 5조건 모두 충족
        for c in screening_result:
            if c["conditions_met"] == 5 and c["symbol"] not in seen_symbols and c["symbol"] not in excluded_symbols:
                c["priority"] = "high"
                c["llm_recommended"] = c["symbol"] in llm_symbols
                final.append(c)
                seen_symbols.add(c["symbol"])

        # Pass 3: LLM만 추천 (스크리너에 없는 종목)
        for sym, rec in llm_recs.items():
            if sym not in seen_symbols and sym not in excluded_symbols:
                name = rec.name if hasattr(rec, "name") else rec.get("name", "")
                theme = rec.theme if hasattr(rec, "theme") else rec.get("theme", "")
                reason = rec.reason if hasattr(rec, "reason") else rec.get("reason", "")
                final.append({
                    "symbol": sym,
                    "name": name,
                    "market": "",
                    "score": 50.0,  # 기본 점수
                    "conditions_met": 0,
                    "priority": "medium",
                    "llm_recommended": True,
                    "llm_theme": theme,
                    "llm_reason": reason,
                })
                seen_symbols.add(sym)

        # Pass 4: 남은 스크리너 상위 종목으로 채움
        for c in screening_result:
            if len(final) >= self.config.max_watchlist_size:
                break
            if c["symbol"] not in seen_symbols and c["symbol"] not in excluded_symbols:
                c["priority"] = "low"
                c["llm_recommended"] = False
                final.append(c)
                seen_symbols.add(c["symbol"])

        # 최대 30개로 제한 (점수순 정렬)
        final.sort(key=lambda x: x.get("score", 0), reverse=True)
        final = final[: self.config.max_watchlist_size]

        self._current_watchlist = final

        logger.info(
            "[Step 3] Final watchlist: %d stocks (LLM recommended: %d)",
            len(final),
            sum(1 for f in final if f.get("llm_recommended", False)),
        )

        return final

    # ----------------------------------------------------------------------
    # Step 4: DB 워치리스트 업데이트
    # ----------------------------------------------------------------------

    async def _update_db_watchlist(self, watchlist: list[dict]) -> None:
        """DB의 워치리스트 테이블을 업데이트합니다."""
        logger.info("[Step 4] Updating DB watchlist...")

        try:
            from shared.database.session import get_session
            from shared.database.models.watchlist import Watchlist, watchlist_items
            from sqlalchemy import select, delete

            async with get_session() as session:
                # 기존 AI 워치리스트 조회 (user_id=0 = 시스템)
                stmt = select(Watchlist).where(
                    Watchlist.name == self.config.watchlist_name
                )
                result = await session.execute(stmt)
                existing = result.scalar_one_or_none()

                if existing:
                    # 기존 종목 모두 삭제
                    await session.execute(
                        delete(watchlist_items).where(
                            watchlist_items.c.watchlist_id == existing.watchlist_id
                        )
                    )
                    wl_id = existing.watchlist_id
                else:
                    # 새로 생성
                    new_wl = Watchlist(
                        user_id=0,  # 시스템 워치리스트
                        name=self.config.watchlist_name,
                        description=f"AI 자동 스크리닝 ({datetime.now().strftime('%Y-%m-%d')})",
                        color="#FF6B35",
                        is_default=False,
                    )
                    session.add(new_wl)
                    await session.flush()
                    wl_id = new_wl.watchlist_id

                # 새 종목 추가 (bulk insert -- N+1 제거)
                if watchlist:
                    await session.execute(
                        watchlist_items.insert(),
                        [
                            {
                                "watchlist_id": wl_id,
                                "symbol": stock["symbol"],
                                "sort_order": i,
                            }
                            for i, stock in enumerate(watchlist)
                        ],
                    )

                await session.commit()

            logger.info("[Step 4] DB watchlist updated: %d symbols", len(watchlist))

        except Exception as e:
            logger.warning(
                "[Step 4] DB update failed (non-critical): %s. "
                "Monitor will still proceed with in-memory watchlist.",
                str(e),
            )

    # ----------------------------------------------------------------------
    # Step 5: 모니터링 시작
    # ----------------------------------------------------------------------

    async def _start_monitoring(self, watchlist: list[dict]) -> None:
        """WatchlistMonitor를 시작하여 실시간 감시를 수행한다."""
        from tradingbot.app.services.watchlist_monitor import WatchlistMonitor
        from tradingbot.app.services.monitor_types import (
            MonitorConfig,
            SymbolMonitorConfig,
        )

        logger.info("[Step 5] Starting WebSocket monitoring...")

        monitor_config = MonitorConfig(
            volume_surge_ratio=0.5,
            price_change_threshold_pct=3.0,
            support_touch_range_pct=0.5,
            alert_cooldown_seconds=300,
        )

        self._monitor = WatchlistMonitor(
            config=monitor_config,
            alert_callback=self._on_alert,
        )

        # 종목별 감시 설정 생성
        symbol_configs = []
        for stock in watchlist:
            symbol_configs.append(
                SymbolMonitorConfig(
                    symbol=stock["symbol"],
                    name=stock.get("name", ""),
                )
            )

        self._monitor.set_watchlist(symbol_configs)

        # 비동기 감시 시작 (장 종료까지 blocking)
        try:
            await self._monitor.start_async()
        except Exception as e:
            logger.error("Monitoring error: %s", str(e))

    async def _on_alert(self, alert) -> None:
        """알림 콜백 -- Slack/Telegram 등 설정된 채널로 전파"""
        logger.info("[ALERT] Daily Scheduler Alert: %s", str(alert))

        try:
            from shared.core.config import settings
            from shared.clients.notification import NotificationClient

            if not getattr(settings, "notification_enabled", False):
                return

            client = NotificationClient(
                slack_webhook_url=getattr(settings, "slack_webhook_url", None),
                telegram_bot_token=getattr(settings, "telegram_bot_token", None),
                telegram_chat_id=getattr(settings, "telegram_chat_id", None),
                timeout_seconds=getattr(settings, "notification_timeout_seconds", 10),
                max_retries=getattr(settings, "notification_max_retries", 2),
            )

            async with client:
                results = await client.send_all(str(alert))
                for r in results:
                    if r.success:
                        logger.info("Alert sent to %s", r.channel.value)
                    else:
                        logger.warning(
                            "Alert failed for %s: %s", r.channel.value, r.error
                        )
        except Exception as e:
            logger.error("Notification dispatch error: %s", str(e))

    # ----------------------------------------------------------------------
    # 유틸리티
    # ----------------------------------------------------------------------

    async def _is_market_closed(self) -> bool:
        """오늘이 휴장일(주말/공휴일)인지 확인합니다."""
        today = datetime.now()

        # 주말 체크
        if today.weekday() >= 5:
            return True

        # KIS API 휴장일 체크
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf

            df = await asyncio.to_thread(
                dsf.chk_holiday,
                bass_dt=today.strftime("%Y%m%d"),
            )

            if df is not None and not df.empty:
                for _, row in df.iterrows():
                    date_str = str(row.get("bass_dt", ""))
                    is_open = str(row.get("opnd_yn", "Y"))
                    if date_str == today.strftime("%Y%m%d") and is_open == "N":
                        return True

        except Exception as e:
            logger.warning("Holiday check failed: %s", str(e))

        return False

    def get_current_watchlist(self) -> list[dict]:
        """현재 워치리스트 반환"""
        return self._current_watchlist

    def get_daily_report(self) -> dict:
        """일일 리포트 반환"""
        return self._daily_report

    def print_watchlist(self) -> None:
        """현재 워치리스트를 출력합니다."""
        if not self._current_watchlist:
            print("워치리스트가 비어있습니다.")
            return

        print(f"\n{'='*70}")
        print(f"  AI Daily Watchlist -- {datetime.now().strftime('%Y-%m-%d')}")
        print(f"{'='*70}")

        for i, stock in enumerate(self._current_watchlist, 1):
            sym = stock.get("symbol", "")
            name = stock.get("name", "")
            score = stock.get("score", 0)
            cond = stock.get("conditions_met", 0)
            priority = stock.get("priority", "?")
            llm = "[AI]" if stock.get("llm_recommended") else "    "

            print(
                f"  {i:2d}. [{sym}] {name:10s}  "
                f"점수:{score:5.1f}  조건:{cond}/5  "
                f"우선:{priority:6s}  {llm}"
            )

        print(f"{'='*70}")
        print(f"  총 {len(self._current_watchlist)}개 종목")
        print()


# ------------------------------------------------------------------------------
# CLI Entry Point
# ------------------------------------------------------------------------------


async def main():
    """CLI 진입점 -- 한 번 실행 또는 연속 실행"""
    import argparse

    parser = argparse.ArgumentParser(description="Daily Watchlist Scheduler")
    parser.add_argument(
        "--mode",
        choices=["once", "continuous"],
        default="once",
        help="once: 한 번 실행, continuous: 매일 자동 반복",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="LLM 분석 비활성화 (스크리너 결과만 사용)",
    )
    parser.add_argument(
        "--max-stocks",
        type=int,
        default=30,
        help="최대 관심종목 수 (기본: 30)",
    )

    args = parser.parse_args()

    config = SchedulerConfig(
        use_llm=not args.no_llm,
        max_watchlist_size=args.max_stocks,
    )

    scheduler = DailyWatchlistScheduler(config)

    if args.mode == "once":
        report = await scheduler.run_daily_cycle()
        scheduler.print_watchlist()
        logger.info("Daily report: %s", report)
    else:
        await scheduler.run_continuous()


if __name__ == "__main__":
    asyncio.run(main())
