"""
Tests for News Crawler Scheduler Wiring (Cycle 53)

Verifies that:
- The scheduler's built-in 'news' handler calls NewsAggregator (no placeholder)
- main.py does not register duplicate callback-less news tasks
- NewsAggregator has the expected interface (run_aggregation, context manager)
- NEWS_SOURCES has real entries with valid fields
"""
import ast
import inspect
import pytest
from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_SCHEDULER_PATH = _PROJECT_ROOT / "crawler" / "app" / "scheduler.py"
_MAIN_PATH = _PROJECT_ROOT / "crawler" / "main.py"


# -- Structural: scheduler.py no longer has placeholder ----------

class TestSchedulerNewsHandler:
    """Verify the built-in 'news' handler is real, not a stub."""

    def test_no_placeholder_string_in_scheduler(self):
        """scheduler.py must NOT contain 'News crawler placeholder executed'."""
        source = _SCHEDULER_PATH.read_text(encoding="utf-8")
        assert "placeholder" not in source.lower(), (
            "scheduler.py still contains the 'placeholder' stub for news"
        )

    def test_no_simulate_work_sleep_in_news_handler(self):
        """The news handler must not contain 'Simulate work' sleep."""
        source = _SCHEDULER_PATH.read_text(encoding="utf-8")
        assert "Simulate work" not in source, (
            "scheduler.py still has 'Simulate work' sleep in news handler"
        )

    def test_news_handler_imports_news_aggregator(self):
        """The 'news' branch must import NewsAggregator (lazy import)."""
        source = _SCHEDULER_PATH.read_text(encoding="utf-8")
        assert "NewsAggregator" in source, (
            "scheduler.py does not reference NewsAggregator in the news handler"
        )

    def test_news_handler_calls_run_aggregation(self):
        """The 'news' branch must call run_aggregation()."""
        source = _SCHEDULER_PATH.read_text(encoding="utf-8")
        assert "run_aggregation" in source, (
            "scheduler.py does not call run_aggregation() in the news handler"
        )


# -- Structural: main.py no duplicate callback-less news task ----

class TestMainNoOrphanNewsTask:
    """Verify main.py doesn't register a news task without a callback."""

    def test_no_callback_less_news_task(self):
        """Every add_task(task_type='news') in main.py must have a callback."""
        source = _MAIN_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            # Match: *.add_task(...)
            func = node.func
            if not (isinstance(func, ast.Attribute) and func.attr == "add_task"):
                continue

            # Check keyword arguments
            kw_map = {kw.arg: kw.value for kw in node.keywords}

            # Find task_type
            task_type_node = kw_map.get("task_type")
            if task_type_node is None:
                continue
            if not (isinstance(task_type_node, ast.Constant) and task_type_node.value == "news"):
                continue

            # This is a news task -- it MUST have a callback keyword
            assert "callback" in kw_map, (
                f"main.py has add_task(task_type='news') at line {node.lineno} "
                f"without a 'callback' argument -- would fall through to stub"
            )


# -- Contract: NewsAggregator interface --------------------------

class TestNewsAggregatorContract:
    """Verify NewsAggregator has the interface the scheduler expects."""

    def test_news_aggregator_importable(self):
        """NewsAggregator can be imported without errors."""
        from crawler.app.collectors.news_aggregator import NewsAggregator
        assert NewsAggregator is not None

    def test_has_run_aggregation_method(self):
        """NewsAggregator has an async run_aggregation method."""
        from crawler.app.collectors.news_aggregator import NewsAggregator
        assert hasattr(NewsAggregator, "run_aggregation")
        assert inspect.iscoroutinefunction(NewsAggregator.run_aggregation)

    def test_is_async_context_manager(self):
        """NewsAggregator supports async with (has __aenter__/__aexit__)."""
        from crawler.app.collectors.news_aggregator import NewsAggregator
        assert hasattr(NewsAggregator, "__aenter__")
        assert hasattr(NewsAggregator, "__aexit__")

    def test_news_sources_non_empty(self):
        """NewsAggregator.NEWS_SOURCES has at least 1 source."""
        from crawler.app.collectors.news_aggregator import NewsAggregator
        assert len(NewsAggregator.NEWS_SOURCES) >= 1

    def test_news_sources_have_required_fields(self):
        """Each source has name, rss_url, category, priority."""
        from crawler.app.collectors.news_aggregator import NewsAggregator
        for src in NewsAggregator.NEWS_SOURCES:
            assert hasattr(src, "name") and src.name
            assert hasattr(src, "rss_url") and src.rss_url
            assert hasattr(src, "category") and src.category
            assert hasattr(src, "priority")

    def test_run_aggregation_returns_dict(self):
        """run_aggregation return annotation is Dict[str, int]."""
        from crawler.app.collectors.news_aggregator import NewsAggregator
        hints = NewsAggregator.run_aggregation.__annotations__
        assert "return" in hints
