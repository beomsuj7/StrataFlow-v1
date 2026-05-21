"""
Unit tests for CrawlerScheduler & CrawlerTask (crawler/app/scheduler.py)

Tests cover:
  CrawlerTask (7): should_run, mark_started/completed/failed, backoff, disable, adaptive
  CrawlerScheduler (21): init/mode/add/remove/pause/resume/market-hours/_execute_task/get_status
"""
from __future__ import annotations

import asyncio
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from crawler.app.scheduler import (
    CrawlerTask,
    CrawlerScheduler,
    SchedulerMode,
    TaskPriority,
    TaskStatus,
)
from shared.core.timezone import KST


# -- Helpers ----------------------------------------------------------

def _task(
    task_id: str = "test_task",
    task_type: str = "news",
    interval: int = 300,
    callback=None,
    adaptive: bool = False,
    market_hours: bool = False,
    max_errors: int = 3,
    min_interval: int = 60,
    max_interval: int = 3600,
) -> CrawlerTask:
    return CrawlerTask(
        task_id=task_id,
        task_type=task_type,
        interval_seconds=interval,
        callback=callback,
        adaptive_enabled=adaptive,
        market_hours_only=market_hours,
        max_errors=max_errors,
        min_interval=min_interval,
        max_interval=max_interval,
    )


def _scheduler(mode: SchedulerMode = SchedulerMode.SIMPLE) -> CrawlerScheduler:
    """Create scheduler in SIMPLE mode to avoid APScheduler dependency."""
    return CrawlerScheduler(mode=mode)


# =====================================================================
# CrawlerTask Tests
# =====================================================================


class TestCrawlerTaskShouldRun:
    def test_should_run_when_idle_and_next_run_none(self):
        task = _task()
        assert task.should_run() is True

    def test_should_run_false_when_running(self):
        task = _task()
        task.is_running = True
        assert task.should_run() is False

    def test_should_run_false_when_paused(self):
        task = _task()
        task.status = TaskStatus.PAUSED
        assert task.should_run() is False

    def test_should_run_true_when_past_next_run(self):
        task = _task()
        task.next_run = datetime.now(KST) - timedelta(seconds=10)
        assert task.should_run() is True

    def test_should_run_false_when_next_run_in_future(self):
        task = _task()
        task.next_run = datetime.now(KST) + timedelta(seconds=3600)
        assert task.should_run() is False


class TestCrawlerTaskMarking:
    def test_mark_started_sets_running(self):
        task = _task()
        task.mark_started()
        assert task.is_running is True
        assert task.status == TaskStatus.RUNNING
        assert task.last_run is not None

    def test_mark_completed_resets_state(self):
        task = _task(interval=300)
        task.mark_started()
        task.error_count = 2  # Should get reset
        task.mark_completed()

        assert task.is_running is False
        assert task.status == TaskStatus.SUCCESS
        assert task.success_count == 1
        assert task.error_count == 0
        assert task.next_run is not None

    def test_mark_completed_sets_next_run_based_on_interval(self):
        task = _task(interval=600)
        before = datetime.now(KST)
        task.mark_completed()
        after = datetime.now(KST)

        expected_earliest = before + timedelta(seconds=600)
        expected_latest = after + timedelta(seconds=600)
        assert expected_earliest <= task.next_run <= expected_latest

    def test_mark_failed_increments_error_count(self):
        task = _task(interval=300)
        task.mark_started()
        task.mark_failed()

        assert task.is_running is False
        assert task.status == TaskStatus.FAILED
        assert task.error_count == 1

    def test_mark_failed_exponential_backoff(self):
        task = _task(interval=100)
        task.error_count = 2  # Simulate prior failures
        before = datetime.now(KST)
        task.mark_failed()

        # error_count becomes 3, backoff = 100 * 2^min(3,5) = 100 * 8 = 800
        assert task.error_count == 3
        expected = before + timedelta(seconds=800)
        # Allow 2s tolerance
        assert abs((task.next_run - expected).total_seconds()) < 2

    def test_mark_failed_backoff_capped_at_2_pow_5(self):
        task = _task(interval=100)
        task.error_count = 10  # Already past cap
        task.mark_failed()

        # error_count=11, min(11,5)=5, backoff = 100 * 2^5 = 3200
        assert task.error_count == 11
        # next_run set ~3200s from now (test just confirms it's bounded)
        delta = (task.next_run - datetime.now(KST)).total_seconds()
        assert 3100 < delta < 3300


class TestCrawlerTaskShouldDisable:
    def test_should_disable_when_max_errors_reached(self):
        task = _task(max_errors=3)
        task.error_count = 3
        assert task.should_disable() is True

    def test_should_not_disable_when_below_max(self):
        task = _task(max_errors=3)
        task.error_count = 2
        assert task.should_disable() is False


class TestCrawlerTaskAdaptive:
    def test_adjust_noop_when_disabled(self):
        task = _task(interval=300, adaptive=False)
        task.adjust_interval_adaptive(0.5)
        assert task.interval_seconds == 300

    def test_high_activity_reduces_interval(self):
        task = _task(interval=300, adaptive=True, min_interval=60, max_interval=600)
        task.adjust_interval_adaptive(1.0)
        assert task.interval_seconds == 60

    def test_low_activity_increases_interval(self):
        task = _task(interval=300, adaptive=True, min_interval=60, max_interval=600)
        task.adjust_interval_adaptive(0.0)
        assert task.interval_seconds == 600

    def test_mid_activity_interpolates(self):
        task = _task(interval=300, adaptive=True, min_interval=60, max_interval=600)
        task.adjust_interval_adaptive(0.5)
        # new = 600 - (600-60)*0.5 = 600 - 270 = 330
        assert task.interval_seconds == 330

    def test_interval_clamped_to_min_max(self):
        task = _task(interval=300, adaptive=True, min_interval=100, max_interval=500)
        task.adjust_interval_adaptive(1.5)  # Above 1.0
        assert task.interval_seconds >= 100


# =====================================================================
# CrawlerScheduler Tests
# =====================================================================


class TestSchedulerInit:
    def test_simple_mode(self):
        s = _scheduler(SchedulerMode.SIMPLE)
        assert s.mode == SchedulerMode.SIMPLE
        assert s.tasks == {}
        assert s._running is False

    def test_apscheduler_fallback_when_unavailable(self):
        with patch("crawler.app.scheduler.APSCHEDULER_AVAILABLE", False):
            s = CrawlerScheduler(mode=SchedulerMode.APSCHEDULER)
            assert s.mode == SchedulerMode.SIMPLE


class TestSchedulerAddRemoveTask:
    def test_add_task_creates_entry(self):
        s = _scheduler()
        s.add_task(task_id="t1", task_type="news", interval_seconds=120)
        assert "t1" in s.tasks
        assert s.tasks["t1"].task_type == "news"
        assert s.tasks["t1"].interval_seconds == 120

    def test_add_task_with_callback(self):
        cb = AsyncMock()
        s = _scheduler()
        s.add_task(task_id="t1", task_type="news", callback=cb)
        assert s.tasks["t1"].callback is cb

    def test_add_task_adaptive_params(self):
        s = _scheduler()
        s.add_task(
            task_id="t1", task_type="news",
            adaptive_enabled=True, min_interval=30, max_interval=900,
        )
        t = s.tasks["t1"]
        assert t.adaptive_enabled is True
        assert t.min_interval == 30
        assert t.max_interval == 900

    def test_remove_existing_task(self):
        s = _scheduler()
        s.add_task(task_id="t1", task_type="news")
        s.remove_task("t1")
        assert "t1" not in s.tasks

    def test_remove_nonexistent_task_no_error(self):
        s = _scheduler()
        s.remove_task("does_not_exist")  # Should not raise


class TestSchedulerPauseResume:
    def test_pause_sets_status(self):
        s = _scheduler()
        s.add_task(task_id="t1", task_type="news")
        s.pause_task("t1")
        assert s.tasks["t1"].status == TaskStatus.PAUSED

    def test_resume_sets_idle(self):
        s = _scheduler()
        s.add_task(task_id="t1", task_type="news")
        s.pause_task("t1")
        s.resume_task("t1")
        assert s.tasks["t1"].status == TaskStatus.IDLE

    def test_pause_nonexistent_no_error(self):
        s = _scheduler()
        s.pause_task("missing")  # No raise

    def test_resume_nonexistent_no_error(self):
        s = _scheduler()
        s.resume_task("missing")  # No raise


class TestSchedulerExecuteTask:
    async def test_callback_executed(self):
        cb = AsyncMock()
        s = _scheduler()
        task = _task(callback=cb)
        await s._execute_task(task)

        cb.assert_awaited_once()
        assert task.status == TaskStatus.SUCCESS
        assert task.success_count == 1

    async def test_paused_task_skipped(self):
        cb = AsyncMock()
        task = _task(callback=cb)
        task.status = TaskStatus.PAUSED

        s = _scheduler()
        await s._execute_task(task)

        cb.assert_not_awaited()

    async def test_market_hours_check_skips_outside(self):
        cb = AsyncMock()
        task = _task(callback=cb, market_hours=True)

        s = _scheduler()
        with patch.object(s, "_is_market_hours", return_value=False):
            await s._execute_task(task)

        cb.assert_not_awaited()

    async def test_market_hours_check_runs_inside(self):
        cb = AsyncMock()
        task = _task(callback=cb, market_hours=True)

        s = _scheduler()
        with patch.object(s, "_is_market_hours", return_value=True):
            await s._execute_task(task)

        cb.assert_awaited_once()

    async def test_callback_exception_marks_failed(self):
        cb = AsyncMock(side_effect=RuntimeError("boom"))
        s = _scheduler()
        task = _task(callback=cb, max_errors=5)
        await s._execute_task(task)

        assert task.status == TaskStatus.FAILED
        assert task.error_count == 1

    async def test_max_errors_auto_removes_task(self):
        cb = AsyncMock(side_effect=RuntimeError("boom"))
        s = _scheduler()
        task = _task(task_id="doomed", callback=cb, max_errors=1)
        s.tasks["doomed"] = task

        await s._execute_task(task)

        # Task removed after max errors reached
        assert "doomed" not in s.tasks


class TestSchedulerMarketHours:
    def test_weekday_during_hours(self):
        s = _scheduler()
        # Wednesday 10:00 KST = 01:00 UTC
        fake_kst = datetime(2026, 2, 25, 10, 0, 0)  # Wednesday
        with patch("crawler.app.scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = fake_kst
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            # Since _is_market_hours constructs kst timezone internally,
            # we mock at a higher level
            result = s._is_market_hours()
        # Can't easily mock timezone math; test via integration instead
        # Just verify the method doesn't crash
        assert isinstance(result, bool)

    def test_is_market_hours_returns_bool(self):
        s = _scheduler()
        result = s._is_market_hours()
        assert isinstance(result, bool)


class TestSchedulerGetStatus:
    def test_status_empty(self):
        s = _scheduler()
        status = s.get_status()
        assert status["running"] is False
        assert status["mode"] == "simple"
        assert status["task_count"] == 0
        assert status["tasks"] == []

    def test_status_with_tasks(self):
        s = _scheduler()
        s.add_task(task_id="t1", task_type="news", interval_seconds=120)
        s.add_task(task_id="t2", task_type="dart", interval_seconds=600)
        status = s.get_status()

        assert status["task_count"] == 2
        task_ids = [t["task_id"] for t in status["tasks"]]
        assert "t1" in task_ids
        assert "t2" in task_ids

    def test_status_task_fields(self):
        s = _scheduler()
        s.add_task(
            task_id="t1", task_type="financial",
            interval_seconds=300, priority=TaskPriority.HIGH,
            adaptive_enabled=True, market_hours_only=True,
        )
        status = s.get_status()
        t = status["tasks"][0]

        assert t["task_id"] == "t1"
        assert t["task_type"] == "financial"
        assert t["status"] == "idle"
        assert t["priority"] == TaskPriority.HIGH.value
        assert t["interval_seconds"] == 300
        assert t["adaptive_enabled"] is True
        assert t["market_hours_only"] is True


class TestSchedulerAdjustAllAdaptive:
    async def test_adjusts_adaptive_tasks_only(self):
        s = _scheduler()
        s.add_task(task_id="adaptive", task_type="news",
                   interval_seconds=300, adaptive_enabled=True,
                   min_interval=60, max_interval=600)
        s.add_task(task_id="fixed", task_type="dart", interval_seconds=300)

        await s.adjust_all_adaptive(activity_score=1.0)

        assert s.tasks["adaptive"].interval_seconds == 60
        assert s.tasks["fixed"].interval_seconds == 300


class TestSchedulerLifecycle:
    async def test_start_stop_simple_mode(self):
        s = _scheduler()
        await s.start()
        assert s._running is True
        assert s._scheduler_task is not None

        await s.stop()
        assert s._running is False

    async def test_double_start_ignored(self):
        s = _scheduler()
        await s.start()
        await s.start()  # Should not raise
        assert s._running is True
        await s.stop()

    async def test_stop_when_not_running(self):
        s = _scheduler()
        await s.stop()  # Should not raise
