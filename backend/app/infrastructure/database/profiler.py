"""
N+1 Query Detection Middleware
Detects N+1 query problems in development environment

N+1 Query Problem:
    for order in orders:  # 1 query
        print(order.user.name)  # N queries (1 per order)
    
    Solution: Use eager loading with joinedload/selectinload

Usage:
    # Enable in development only
    if settings.environment == "development":
        from app.infrastructure.database.profiler import QueryProfilerMiddleware
        app.add_middleware(QueryProfilerMiddleware, threshold=10)
"""
import contextvars
import time
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
from contextlib import contextmanager

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import event
from sqlalchemy.engine import Engine

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)

# Per-request profiler isolation via contextvars
_current_profiler: contextvars.ContextVar[Optional["QueryProfiler"]] = contextvars.ContextVar(
    "_current_profiler", default=None
)


class QueryProfiler:
    """
    Query profiler to track database queries within a request
    
    Detects:
    - N+1 query patterns (same query executed multiple times)
    - Slow queries (execution time > threshold)
    - Total query count per request
    """
    
    def __init__(self):
        self.queries: List[Tuple[str, float, Dict]] = []
        self._start_time: float = 0
        self._enabled: bool = False
    
    def start(self):
        """Start profiling"""
        self.queries = []
        self._start_time = time.time()
        self._enabled = True
    
    def stop(self) -> Dict:
        """
        Stop profiling and return statistics
        
        Returns:
            Dictionary with query statistics
        """
        self._enabled = False
        
        if not self.queries:
            return {
                "total_queries": 0,
                "total_time_ms": 0,
                "duplicate_queries": [],
                "slow_queries": []
            }
        
        # Calculate total time
        total_time = time.time() - self._start_time
        
        # Detect duplicate queries (N+1 pattern)
        query_counts = defaultdict(list)
        for query, duration, metadata in self.queries:
            # Normalize query (remove parameter values)
            normalized = self._normalize_query(query)
            query_counts[normalized].append({
                "query": query,
                "duration_ms": duration * 1000,
                "metadata": metadata
            })
        
        # Find duplicates (queries executed > 3 times)
        duplicate_queries = []
        for normalized_query, executions in query_counts.items():
            if len(executions) > 3:
                duplicate_queries.append({
                    "query": normalized_query,
                    "count": len(executions),
                    "total_time_ms": sum(e["duration_ms"] for e in executions),
                    "avg_time_ms": sum(e["duration_ms"] for e in executions) / len(executions),
                    "executions": executions[:10]  # Limit to first 10
                })
        
        # Find slow queries (> 100ms)
        slow_queries = []
        for query, duration, metadata in self.queries:
            duration_ms = duration * 1000
            if duration_ms > 100:
                slow_queries.append({
                    "query": query[:500],  # Truncate long queries
                    "duration_ms": duration_ms,
                    "metadata": metadata
                })
        
        return {
            "total_queries": len(self.queries),
            "total_time_ms": total_time * 1000,
            "duplicate_queries": sorted(duplicate_queries, key=lambda x: x["count"], reverse=True),
            "slow_queries": sorted(slow_queries, key=lambda x: x["duration_ms"], reverse=True)
        }
    
    def record_query(self, query: str, duration: float, metadata: Dict):
        """Record a query execution"""
        if self._enabled:
            self.queries.append((query, duration, metadata))
    
    @staticmethod
    def _normalize_query(query: str) -> str:
        """
        Normalize query by removing parameter values
        
        "SELECT * FROM users WHERE id = 1" -> "SELECT * FROM users WHERE id = ?"
        "SELECT * FROM users WHERE id = 2" -> "SELECT * FROM users WHERE id = ?"
        
        This helps detect N+1 patterns where same query structure runs multiple times
        """
        import re
        
        # Remove specific values in WHERE clauses
        normalized = re.sub(r"= \d+", "= ?", query)
        normalized = re.sub(r"= '[^']*'", "= ?", normalized)
        normalized = re.sub(r'= "[^"]*"', "= ?", normalized)
        
        # Remove IN clause values
        normalized = re.sub(r"IN \([^)]+\)", "IN (?)", normalized)
        
        return normalized


class QueryProfilerMiddleware(BaseHTTPMiddleware):
    """
    Middleware to profile database queries per request
    
    Only enabled in development environment to avoid performance overhead
    
    Features:
    - Detects N+1 query problems (duplicate queries)
    - Logs slow queries (> 100ms)
    - Warns when query count exceeds threshold
    
    Example output:
        [WARN] Potential N+1 Query Detected!
        Query: SELECT * FROM orders WHERE user_id = ?
        Executed: 50 times
        Total Time: 250ms
        Suggestion: Use eager loading - query.options(joinedload(Order.user))
    """
    
    def __init__(self, app, threshold: int = 10):
        """
        Initialize query profiler middleware
        
        Args:
            app: FastAPI application
            threshold: Query count threshold for warning (default: 10)
        """
        super().__init__(app)
        self.threshold = threshold
        
        # Only enable in development
        if settings.environment != "development":
            logger.info("QueryProfiler disabled (only runs in development environment)")
            return
        
        # Setup SQLAlchemy event listeners (uses contextvars for per-request isolation)
        self._setup_listeners()
        
        logger.info(
            "QueryProfiler middleware enabled (per-request isolation)",
            threshold=threshold,
            environment=settings.environment
        )
    
    def _setup_listeners(self):
        """Setup SQLAlchemy event listeners to track queries.
        
        Uses contextvars to route query events to the correct per-request
        profiler, preventing cross-contamination between concurrent requests.
        """
        
        @event.listens_for(Engine, "before_cursor_execute")
        def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
            """Record query start time"""
            context._query_start_time = time.time()
        
        @event.listens_for(Engine, "after_cursor_execute")
        def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
            """Record query end time and log to the current request's profiler"""
            duration = time.time() - context._query_start_time
            
            profiler = _current_profiler.get()
            if profiler is not None:
                profiler.record_query(
                    query=statement,
                    duration=duration,
                    metadata={
                        "parameters": str(parameters)[:200],
                        "executemany": executemany
                    }
                )
    
    async def dispatch(self, request: Request, call_next):
        """
        Profile queries for this request
        
        Args:
            request: FastAPI request
            call_next: Next middleware/route handler
            
        Returns:
            Response with profiling headers (if enabled)
        """
        # Skip profiling in production
        if settings.environment != "development":
            return await call_next(request)
        
        # Skip health check and static endpoints
        if request.url.path in ["/health", "/favicon.ico", "/docs", "/redoc", "/openapi.json"]:
            return await call_next(request)
        
        # Start profiling (per-request instance via contextvars)
        profiler = QueryProfiler()
        _current_profiler.set(profiler)
        profiler.start()
        
        # Execute request
        response = await call_next(request)
        
        # Stop profiling and analyze
        stats = profiler.stop()
        _current_profiler.set(None)
        
        # Add profiling headers to response
        response.headers["X-DB-Query-Count"] = str(stats["total_queries"])
        response.headers["X-DB-Query-Time"] = f"{stats['total_time_ms']:.2f}ms"
        
        # Log warnings for problematic queries
        if stats["total_queries"] > self.threshold:
            logger.warning(
                "[WARN] High query count detected",
                path=request.url.path,
                method=request.method,
                query_count=stats["total_queries"],
                threshold=self.threshold
            )
        
        # Log N+1 query warnings
        if stats["duplicate_queries"]:
            for dup in stats["duplicate_queries"]:
                logger.warning(
                    "[WARN] Potential N+1 Query Detected!",
                    path=request.url.path,
                    query=dup["query"][:200],
                    count=dup["count"],
                    total_time_ms=f"{dup['total_time_ms']:.2f}",
                    suggestion="Use eager loading: .options(joinedload(Model.relationship))"
                )
        
        # Log slow queries
        if stats["slow_queries"]:
            for slow in stats["slow_queries"][:5]:  # Top 5 slowest
                logger.warning(
                    "🐌 Slow Query Detected",
                    path=request.url.path,
                    query=slow["query"][:200],
                    duration_ms=f"{slow['duration_ms']:.2f}",
                    suggestion="Add index or optimize query"
                )
        
        return response


@contextmanager
def profile_queries():
    """
    Context manager to profile queries in a specific code block
    
    Usage:
        with profile_queries() as profiler:
            # Your code with DB queries
            users = session.query(User).all()
            for user in users:
                print(user.orders)  # Potential N+1
        
        stats = profiler.stop()
        print(f"Total queries: {stats['total_queries']}")
    """
    profiler = QueryProfiler()
    profiler.start()
    
    try:
        yield profiler
    finally:
        stats = profiler.stop()
        
        if stats["duplicate_queries"]:
            logger.warning("N+1 queries detected in code block", stats=stats)
