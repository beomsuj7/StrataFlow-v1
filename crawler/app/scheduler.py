"""
Crawler Scheduler
================

Advanced scheduling system with APScheduler for cron-like task management.

Features:
- ??APScheduler integration for flexible scheduling (cron, interval, date)
- ??Adaptive crawling: adjust frequency based on market activity
- ??Task queue with priorities
- ??Retry logic with exponential backoff
- ??Task status monitoring and health checks
- ??Timezone-aware scheduling (KST for market hours)

Architecture:
- Uses AsyncIOScheduler for non-blocking execution
- Supports multiple trigger types: CronTrigger, IntervalTrigger
- Integration with existing crawler collectors
"""
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List, Callable
from dataclasses import dataclass, field
from enum import Enum
from shared.core.timezone import KST

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    from apscheduler.triggers.date import DateTrigger
    from apscheduler.job import Job
    APSCHEDULER_AVAILABLE = True
except ImportError:
    APSCHEDULER_AVAILABLE = False
    AsyncIOScheduler = None
    CronTrigger = None
    IntervalTrigger = None

import time

from shared.core.logger import get_logger

# Prometheus metrics -- soft import (available when backend metrics module is on path)
try:
    from backend.app.infrastructure.monitoring.prometheus_metrics import (
        crawler_requests_total,
        crawler_articles_scraped_total,
    )
    _PROM_AVAILABLE = True
except ImportError:
    _PROM_AVAILABLE = False


logger = get_logger(__name__)


class SchedulerMode(str, Enum):
    """Scheduler operation modes"""
    SIMPLE = "simple"  # Basic asyncio scheduler (fallback)
    APSCHEDULER = "apscheduler"  # Advanced APScheduler (production)


class TaskPriority(int, Enum):
    """Task priority levels"""
    LOW = 1
    NORMAL = 5
    HIGH = 10
    CRITICAL = 20


class TaskStatus(str, Enum):
    """Task execution status"""
    IDLE = "idle"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PAUSED = "paused"


@dataclass
class CrawlerTask:
    """
    Represents a scheduled crawler task with APScheduler support
    """
    task_id: str
    task_type: str  # 'news', 'financial', 'dart', 'social'
    interval_seconds: int
    callback: Optional[Callable] = None
    priority: TaskPriority = TaskPriority.NORMAL
    
    # Scheduling
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    cron_expr: Optional[str] = None  # e.g., "0 9 * * MON-FRI" for weekday 9AM
    
    # State
    status: TaskStatus = TaskStatus.IDLE
    is_running: bool = False
    error_count: int = 0
    success_count: int = 0
    max_errors: int = 3
    
    # Adaptive crawling parameters
    min_interval: int = 60  # Min interval in seconds
    max_interval: int = 3600  # Max interval in seconds
    adaptive_enabled: bool = False
    market_hours_only: bool = False  # Only run during KST market hours (9:00-15:30)
    
    # APScheduler job reference
    job_id: Optional[str] = None
    
    def should_run(self) -> bool:
        """Check if task should run now (for simple scheduler)"""
        if self.is_running:
            return False
        if self.status == TaskStatus.PAUSED:
            return False
        if self.next_run is None:
            return True
        return datetime.now(KST) >= self.next_run
    
    def mark_started(self):
        """Mark task as running"""
        self.is_running = True
        self.status = TaskStatus.RUNNING
        self.last_run = datetime.now(KST)
        
    def mark_completed(self):
        """Mark task as completed"""
        self.is_running = False
        self.status = TaskStatus.SUCCESS
        self.success_count += 1
        self.next_run = datetime.now(KST) + timedelta(seconds=self.interval_seconds)
        self.error_count = 0  # Reset error count on success
        
    def mark_failed(self):
        """Mark task as failed with exponential backoff"""
        self.is_running = False
        self.status = TaskStatus.FAILED
        self.error_count += 1
        # Exponential backoff on errors
        backoff_seconds = self.interval_seconds * (2 ** min(self.error_count, 5))
        self.next_run = datetime.now(KST) + timedelta(seconds=backoff_seconds)
        logger.warning(
            f"Task {self.task_id} failed (attempt {self.error_count}/{self.max_errors}). "
            f"Next retry in {backoff_seconds}s."
        )
    
    def should_disable(self) -> bool:
        """Check if task should be disabled due to repeated failures"""
        return self.error_count >= self.max_errors
    
    def adjust_interval_adaptive(self, activity_score: float):
        """
        Adjust interval based on market activity score (0.0 - 1.0)
        High activity ??shorter interval (more frequent checks)
        Low activity ??longer interval (save resources)
        """
        if not self.adaptive_enabled:
            return
        
        # Interpolate between min and max interval
        # activity_score=1.0 ??min_interval, activity_score=0.0 ??max_interval
        new_interval = int(self.max_interval - (self.max_interval - self.min_interval) * activity_score)
        new_interval = max(self.min_interval, min(new_interval, self.max_interval))
        
        if new_interval != self.interval_seconds:
            logger.info(
                f"Task {self.task_id} adaptive interval: {self.interval_seconds}s ??{new_interval}s "
                f"(activity: {activity_score:.2f})"
            )
            self.interval_seconds = new_interval


class CrawlerScheduler:
    """
    Advanced crawler scheduler with APScheduler integration
    
    Features:
    - ??Simple fallback mode (asyncio) if APScheduler not installed
    - ??APScheduler mode with cron/interval/date triggers
    - ??Adaptive crawling based on market activity
    - ??Task priorities and status tracking
    - ??Market hours awareness (KST 9:00-15:30)
    
    Usage:
        # APScheduler mode (recommended)
        scheduler = CrawlerScheduler(mode=SchedulerMode.APSCHEDULER)
        await scheduler.start()
        
        # Add interval task
        scheduler.add_task(
            task_id="news_crawler",
            task_type="news",
            interval_seconds=300,
            adaptive_enabled=True,
            min_interval=60,
            max_interval=600
        )
        
        # Add cron task (weekdays 9:00 AM KST)
        scheduler.add_cron_task(
            task_id="morning_report",
            task_type="financial",
            cron_expr="0 9 * * MON-FRI",
            callback=my_async_function
        )
        
        # Adjust adaptive intervals
        await scheduler.adjust_all_adaptive(activity_score=0.8)
        
        await scheduler.stop()
    """
    
    def __init__(self, mode: SchedulerMode = SchedulerMode.APSCHEDULER):
        self.mode = mode
        self.tasks: Dict[str, CrawlerTask] = {}
        self._running = False
        self._scheduler_task: Optional[asyncio.Task] = None
        
        # APScheduler instance
        self.apscheduler: Optional[AsyncIOScheduler] = None
        
        # Validate mode
        if mode == SchedulerMode.APSCHEDULER and not APSCHEDULER_AVAILABLE:
            logger.warning(
                "APScheduler not installed. Falling back to SIMPLE mode. "
                "Install with: pip install apscheduler"
            )
            self.mode = SchedulerMode.SIMPLE
        
        logger.info(f"CrawlerScheduler initialized in {self.mode.value.upper()} mode")
    
    async def start(self):
        """Start the scheduler"""
        if self._running:
            logger.warning("Scheduler already running")
            return
        
        self._running = True
        
        if self.mode == SchedulerMode.APSCHEDULER:
            await self._start_apscheduler()
        else:
            await self._start_simple_scheduler()
        
        logger.info("CrawlerScheduler started")
    
    async def stop(self):
        """Stop the scheduler and cleanup"""
        if not self._running:
            return
        
        self._running = False
        
        if self.mode == SchedulerMode.APSCHEDULER:
            await self._stop_apscheduler()
        else:
            await self._stop_simple_scheduler()
        
        logger.info("CrawlerScheduler stopped")

    async def force_stop(self):
        """Force stop the scheduler, cancelling all running tasks immediately"""
        self._running = False

        # Cancel the scheduler loop task if running
        if self._scheduler_task and not self._scheduler_task.done():
            self._scheduler_task.cancel()
            try:
                await self._scheduler_task
            except asyncio.CancelledError:
                pass
            self._scheduler_task = None

        # Force shutdown APScheduler without waiting
        if self.apscheduler:
            try:
                self.apscheduler.shutdown(wait=False)
            except Exception:
                logger.debug("APScheduler shutdown failed", exc_info=True)
            self.apscheduler = None

        # Cancel all running task futures
        cancelled_count = 0
        for task in self.tasks.values():
            if task.is_running and hasattr(task, '_current_future') and task._current_future:
                task._current_future.cancel()
                cancelled_count += 1
            task.is_running = False

        logger.warning(
            f"CrawlerScheduler force-stopped, cancelled {cancelled_count} running task(s)"
        )

    async def _start_apscheduler(self):
        """Start APScheduler"""
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        
        self.apscheduler = AsyncIOScheduler(timezone='Asia/Seoul')
        self.apscheduler.start()
        logger.info("APScheduler started in Asia/Seoul timezone")
        
        # Register tasks that were added before start() was called
        # (add_task() can't register APScheduler jobs when self.apscheduler is None)
        pending = [t for t in self.tasks.values() if not t.job_id]
        for task in pending:
            job = self.apscheduler.add_job(
                func=self._execute_task_apscheduler,
                trigger=IntervalTrigger(seconds=task.interval_seconds),
                args=[task],
                id=task.task_id,
                name=f"{task.task_type}_{task.task_id}",
                replace_existing=True,
            )
            task.job_id = job.id
            logger.info(
                "Retroactively registered APScheduler job: %s (interval=%ds)",
                task.task_id, task.interval_seconds,
            )
        if pending:
            logger.info("Registered %d pending task(s) with APScheduler", len(pending))
    
    async def _stop_apscheduler(self):
        """Stop APScheduler"""
        if self.apscheduler:
            self.apscheduler.shutdown(wait=False)
            self.apscheduler = None
    
    async def _start_simple_scheduler(self):
        """Start simple asyncio scheduler"""
        self._scheduler_task = asyncio.create_task(self._scheduler_loop())
    
    async def _stop_simple_scheduler(self):
        """Stop simple scheduler"""
        if self._scheduler_task:
            self._scheduler_task.cancel()
            try:
                await self._scheduler_task
            except asyncio.CancelledError:
                pass
            self._scheduler_task = None
        
        # Wait for running tasks to complete
        for task in self.tasks.values():
            if task.is_running:
                logger.info(f"Waiting for task {task.task_id} to complete...")
                # Give task 5 seconds to finish
                for _ in range(10):
                    if not task.is_running:
                        break
                    await asyncio.sleep(0.5)
        
    def add_task(
        self,
        task_id: str,
        task_type: str,
        interval_seconds: int = 300,
        callback: Optional[Callable] = None,
        priority: TaskPriority = TaskPriority.NORMAL,
        adaptive_enabled: bool = False,
        min_interval: int = 60,
        max_interval: int = 3600,
        market_hours_only: bool = False
    ):
        """
        Add an interval-based crawler task
        
        Args:
            task_id: Unique identifier
            task_type: Type ('news', 'financial', 'dart')
            interval_seconds: Run interval
            callback: Optional async callback function
            priority: Task priority
            adaptive_enabled: Enable adaptive interval adjustment
            min_interval: Minimum interval for adaptive mode
            max_interval: Maximum interval for adaptive mode
            market_hours_only: Only run during KST market hours (9:00-15:30)
        """
        task = CrawlerTask(
            task_id=task_id,
            task_type=task_type,
            interval_seconds=interval_seconds,
            callback=callback,
            priority=priority,
            adaptive_enabled=adaptive_enabled,
            min_interval=min_interval,
            max_interval=max_interval,
            market_hours_only=market_hours_only,
            next_run=datetime.now(KST)  # Run immediately on first start
        )
        self.tasks[task_id] = task
        
        # If APScheduler mode, add job to scheduler
        if self.mode == SchedulerMode.APSCHEDULER and self.apscheduler:
            job = self.apscheduler.add_job(
                func=self._execute_task_apscheduler,
                trigger=IntervalTrigger(seconds=interval_seconds),
                args=[task],
                id=task_id,
                name=f"{task_type}_{task_id}",
                replace_existing=True
            )
            task.job_id = job.id
            logger.info(f"APScheduler job added: {task_id} (interval={interval_seconds}s)")
        
        logger.info(
            f"Task added: {task_id} (type={task_type}, interval={interval_seconds}s, "
            f"adaptive={adaptive_enabled}, market_hours={market_hours_only})"
        )
    
    def add_cron_task(
        self,
        task_id: str,
        task_type: str,
        cron_expr: str,
        callback: Optional[Callable] = None,
        priority: TaskPriority = TaskPriority.NORMAL
    ):
        """
        Add a cron-based crawler task (APScheduler mode only)
        
        Args:
            task_id: Unique identifier
            task_type: Type ('news', 'financial', 'report')
            cron_expr: Cron expression (e.g., "0 9 * * MON-FRI")
            callback: Async callback function
            priority: Task priority
        
        Examples:
            - "0 9 * * MON-FRI": Weekdays at 9:00 AM
            - "30 15 * * MON-FRI": Weekdays at 3:30 PM (market close)
            - "0 */6 * * *": Every 6 hours
            - "0 0 * * *": Daily at midnight
        """
        if self.mode != SchedulerMode.APSCHEDULER:
            logger.warning(f"Cron tasks require APScheduler mode. Task {task_id} not added.")
            return
        
        if not self.apscheduler:
            logger.error("APScheduler not started. Call start() first.")
            return
        
        task = CrawlerTask(
            task_id=task_id,
            task_type=task_type,
            interval_seconds=0,  # Not used for cron tasks
            callback=callback,
            priority=priority,
            cron_expr=cron_expr
        )
        self.tasks[task_id] = task
        
        job = self.apscheduler.add_job(
            func=self._execute_task_apscheduler,
            trigger=CronTrigger.from_crontab(cron_expr, timezone='Asia/Seoul'),
            args=[task],
            id=task_id,
            name=f"{task_type}_{task_id}",
            replace_existing=True
        )
        task.job_id = job.id
        
        logger.info(f"Cron task added: {task_id} (type={task_type}, cron={cron_expr})")
        
    def remove_task(self, task_id: str):
        """Remove a task from scheduler"""
        if task_id not in self.tasks:
            logger.warning(f"Task {task_id} not found")
            return
        
        task = self.tasks[task_id]
        
        # Remove from APScheduler if needed
        if self.mode == SchedulerMode.APSCHEDULER and self.apscheduler and task.job_id:
            try:
                self.apscheduler.remove_job(task.job_id)
            except Exception as e:
                logger.warning(f"Failed to remove APScheduler job {task.job_id}: {e}")
        
        del self.tasks[task_id]
        logger.info(f"Task removed: {task_id}")
    
    def pause_task(self, task_id: str):
        """Pause a task"""
        if task_id not in self.tasks:
            logger.warning(f"Task {task_id} not found")
            return
        
        task = self.tasks[task_id]
        task.status = TaskStatus.PAUSED
        
        if self.mode == SchedulerMode.APSCHEDULER and self.apscheduler and task.job_id:
            self.apscheduler.pause_job(task.job_id)
        
        logger.info(f"Task paused: {task_id}")
    
    def resume_task(self, task_id: str):
        """Resume a paused task"""
        if task_id not in self.tasks:
            logger.warning(f"Task {task_id} not found")
            return
        
        task = self.tasks[task_id]
        task.status = TaskStatus.IDLE
        
        if self.mode == SchedulerMode.APSCHEDULER and self.apscheduler and task.job_id:
            self.apscheduler.resume_job(task.job_id)
        
        logger.info(f"Task resumed: {task_id}")
    
    async def adjust_all_adaptive(self, activity_score: float):
        """
        Adjust all adaptive tasks based on market activity
        
        Args:
            activity_score: Market activity (0.0 = low, 1.0 = high)
        """
        for task in self.tasks.values():
            if task.adaptive_enabled:
                old_interval = task.interval_seconds
                task.adjust_interval_adaptive(activity_score)
                
                # Update APScheduler job if interval changed
                if (self.mode == SchedulerMode.APSCHEDULER and 
                    self.apscheduler and 
                    task.job_id and 
                    old_interval != task.interval_seconds):
                    try:
                        self.apscheduler.reschedule_job(
                            job_id=task.job_id,
                            trigger=IntervalTrigger(seconds=task.interval_seconds)
                        )
                    except Exception as e:
                        logger.error(f"Failed to reschedule job {task.job_id}: {e}")
    
    async def _execute_task_apscheduler(self, task: CrawlerTask):
        """Execute task for APScheduler (wrapper)"""
        await self._execute_task(task)
            
    async def _execute_task(self, task: CrawlerTask):
        """
        Execute a crawler task
        
        Supports:
        - Custom callbacks
        - Built-in crawler types (news, financial, dart)
        - Market hours check
        """
        # Check if paused
        if task.status == TaskStatus.PAUSED:
            logger.debug(f"Task {task.task_id} is paused, skipping")
            return
        
        # Check market hours if enabled
        if task.market_hours_only and not self._is_market_hours():
            logger.debug(f"Task {task.task_id} skipped (outside market hours)")
            return
        
        try:
            task.mark_started()
            _task_start = time.monotonic()
            
            logger.info(
                f"Executing crawler task: {task.task_id} "
                f"(type={task.task_type}, priority={task.priority.value})"
            )
            
            # Execute custom callback if provided
            if task.callback:
                await task.callback()
                
            # Otherwise, execute built-in crawler
            elif task.task_type == 'news':
                from crawler.app.collectors.news_aggregator import NewsAggregator

                async with NewsAggregator() as aggregator:
                    stats = await aggregator.run_aggregation()
                    logger.info(
                        f"News crawl: {stats.get('total_saved', 0)} articles saved, "
                        f"{stats.get('total_fetched', 0)} fetched"
                    )
                    # Prometheus: record articles scraped
                    if _PROM_AVAILABLE:
                        crawler_articles_scraped_total.labels(
                            crawler='news_aggregator', category='news',
                        ).inc(stats.get('total_saved', 0))
                
            elif task.task_type == 'financial':
                from crawler.app.collectors.dart import DartCrawler
                
                async with DartCrawler() as crawler:
                    result = await crawler.crawl()
                    logger.info(f"Financial crawl: {result.get('report_count', 0)} reports")
                    if _PROM_AVAILABLE:
                        crawler_articles_scraped_total.labels(
                            crawler='dart', category='financial',
                        ).inc(result.get('report_count', 0))
                    
            elif task.task_type == 'dart':
                from crawler.app.collectors.dart import DartCrawler
                
                async with DartCrawler() as crawler:
                    result = await crawler.crawl()
                    logger.info(f"DART crawl: {result.get('report_count', 0)} reports")
                    if _PROM_AVAILABLE:
                        crawler_articles_scraped_total.labels(
                            crawler='dart', category='dart',
                        ).inc(result.get('report_count', 0))
                    
            else:
                logger.warning(f"Unknown task type: {task.task_type}")
            
            task.mark_completed()

            # Prometheus: record successful request
            if _PROM_AVAILABLE:
                crawler_requests_total.labels(
                    crawler=task.task_type, domain='scheduler', status='success',
                ).inc()

            _elapsed = time.monotonic() - _task_start
            logger.info(
                f"Task completed: {task.task_id} "
                f"(success_count={task.success_count}, "
                f"elapsed={_elapsed:.2f}s, "
                f"next_run={task.next_run.strftime('%H:%M:%S') if task.next_run else 'N/A'})"
            )
            
        except asyncio.CancelledError:
            logger.info(f"Task cancelled during shutdown: {task.task_id}")
            return
        except Exception as e:
            task.mark_failed()

            # Prometheus: record failed request
            if _PROM_AVAILABLE:
                crawler_requests_total.labels(
                    crawler=task.task_type, domain='scheduler', status='fail',
                ).inc()

            logger.error(
                f"Task failed: {task.task_id} - {str(e)} "
                f"(error_count={task.error_count}/{task.max_errors})"
            )
            
            # Disable task if max errors reached
            if task.should_disable():
                logger.error(
                    f"Task disabled after {task.max_errors} consecutive failures: {task.task_id}"
                )
                self.remove_task(task.task_id)
    
    def _is_market_hours(self) -> bool:
        """
        Check if currently within KST market hours (9:00 - 15:30, Mon-Fri)
        
        Returns:
            True if within market hours, False otherwise
        """
        from datetime import timezone
        from shared.core.timezone import KST
        
        # Get current time in KST (UTC+9)
        now_kst = datetime.now(KST)
        
        # Check weekday (0=Mon, 6=Sun)
        if now_kst.weekday() >= 5:  # Saturday or Sunday
            return False
        
        # Check time range (9:00:00 - 15:30:00)
        market_open = now_kst.replace(hour=9, minute=0, second=0, microsecond=0)
        market_close = now_kst.replace(hour=15, minute=30, second=0, microsecond=0)
        
        return market_open <= now_kst <= market_close
                
    async def _scheduler_loop(self):
        """Main scheduler loop (simple mode only)"""
        logger.info("Crawler scheduler loop started (SIMPLE mode)")
        
        while self._running:
            try:
                # Check all tasks
                for task in list(self.tasks.values()):
                    if task.should_run():
                        # Execute task in background
                        asyncio.create_task(self._execute_task(task))
                
                # Sleep before next check
                await asyncio.sleep(10)  # Check every 10 seconds
                
            except asyncio.CancelledError:
                logger.info("Scheduler loop cancelled")
                break
            except Exception as e:
                logger.error(f"Scheduler loop error: {e}")
                await asyncio.sleep(30)  # Backoff on error
                
        logger.info("Crawler scheduler loop stopped")
    
    def get_status(self) -> Dict:
        """
        Get scheduler status
        
        Returns:
            Dictionary with scheduler and task status
        """
        apscheduler_jobs = []
        if self.mode == SchedulerMode.APSCHEDULER and self.apscheduler:
            apscheduler_jobs = [
                {
                    "id": job.id,
                    "name": job.name,
                    "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
                }
                for job in self.apscheduler.get_jobs()
            ]
        
        return {
            "running": self._running,
            "mode": self.mode.value,
            "task_count": len(self.tasks),
            "apscheduler_available": APSCHEDULER_AVAILABLE,
            "apscheduler_running": self.apscheduler is not None and self.apscheduler.running,
            "apscheduler_jobs": apscheduler_jobs,
            "tasks": [
                {
                    "task_id": task.task_id,
                    "task_type": task.task_type,
                    "status": task.status.value,
                    "priority": task.priority.value,
                    "is_running": task.is_running,
                    "interval_seconds": task.interval_seconds,
                    "cron_expr": task.cron_expr,
                    "adaptive_enabled": task.adaptive_enabled,
                    "market_hours_only": task.market_hours_only,
                    "last_run": task.last_run.isoformat() if task.last_run else None,
                    "next_run": task.next_run.isoformat() if task.next_run else None,
                    "error_count": task.error_count,
                    "success_count": task.success_count,
                    "job_id": task.job_id,
                }
                for task in self.tasks.values()
            ]
        }


# ============================================================================
# Usage Examples
# ============================================================================

async def example_basic_usage():
    """Example: Basic scheduler usage with APScheduler"""
    from shared.core.logger import get_logger
    
    logger = get_logger("example")
    
    # Initialize scheduler (APScheduler mode by default)
    scheduler = CrawlerScheduler(mode=SchedulerMode.APSCHEDULER)
    await scheduler.start()
    
    # Add interval-based task
    scheduler.add_task(
        task_id="news_crawler",
        task_type="news",
        interval_seconds=300,  # Every 5 minutes
        priority=TaskPriority.HIGH
    )
    
    # Add cron-based task (weekdays 9 AM)
    scheduler.add_cron_task(
        task_id="morning_financial",
        task_type="financial",
        cron_expr="0 9 * * MON-FRI",
        priority=TaskPriority.CRITICAL
    )
    
    logger.info("Scheduler running. Press Ctrl+C to stop.")
    
    try:
        # Keep running
        while True:
            await asyncio.sleep(60)
            
            # Print status every minute
            status = scheduler.get_status()
            logger.info(f"Active tasks: {status['task_count']}")
            
    except KeyboardInterrupt:
        logger.info("Stopping scheduler...")
        await scheduler.stop()


async def example_adaptive_crawling():
    """Example: Adaptive crawling based on market activity"""
    from shared.core.logger import get_logger
    
    logger = get_logger("example_adaptive")
    
    scheduler = CrawlerScheduler(mode=SchedulerMode.APSCHEDULER)
    await scheduler.start()
    
    # Add adaptive task (adjusts interval based on activity)
    scheduler.add_task(
        task_id="adaptive_news",
        task_type="news",
        interval_seconds=180,  # Initial: 3 minutes
        adaptive_enabled=True,
        min_interval=60,  # Min: 1 minute (high activity)
        max_interval=600,  # Max: 10 minutes (low activity)
        market_hours_only=True  # Only during KST market hours
    )
    
    # Simulate activity-based adjustments
    for _ in range(10):
        await asyncio.sleep(30)
        
        # Example: Calculate activity score from market data
        # activity_score = calculate_market_activity()  # 0.0 - 1.0
        activity_score = 0.7  # High activity
        
        # Adjust all adaptive tasks
        await scheduler.adjust_all_adaptive(activity_score)
        logger.info(f"Adjusted intervals (activity={activity_score})")
    
    await scheduler.stop()


async def example_custom_callback():
    """Example: Custom async callback function"""
    
    async def my_custom_crawler():
        """Custom crawler function"""
        logger = get_logger("custom")
        logger.info("Custom crawler executing...")
        
        # Your custom crawling logic here
        await asyncio.sleep(2)
        
        logger.info("Custom crawler completed!")
    
    scheduler = CrawlerScheduler(mode=SchedulerMode.APSCHEDULER)
    await scheduler.start()
    
    # Add task with custom callback
    scheduler.add_task(
        task_id="custom_crawler",
        task_type="custom",
        interval_seconds=120,
        callback=my_custom_crawler,
        priority=TaskPriority.NORMAL
    )
    
    await asyncio.sleep(300)
    await scheduler.stop()


if __name__ == "__main__":
    # Run example
    asyncio.run(example_basic_usage())
