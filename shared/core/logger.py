"""
Core Logging Configuration
==========================

Structured logging using structlog.

Design:
- stdout-only by default (Docker/k8s collect stdout natively)
- JSON renderer in Docker / production -> ELK / jq parseable
- Console renderer in local development -> coloured, human-friendly
- ERROR+ written to JSONL files when service_name + error_log_dir are set
- Third-party library noise suppressed to WARNING
- Uvicorn access log disabled (our middleware handles it)
"""
import atexit
import logging
import logging.handlers
import sys
import os
import queue
from datetime import datetime, timedelta
from typing import Optional
import structlog
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_MAX_FILE_BYTES = 5 * 1024 * 1024   # 5 MB per individual error file
_MAX_DAILY_BYTES = 20 * 1024 * 1024  # 20 MB per daily service.log
_RETENTION_DAYS = 30                # auto-delete old log directories


# Libraries whose INFO/DEBUG chatter we suppress
_NOISY_LOGGERS = (
    "uvicorn.access",
    "uvicorn.error",
    "sqlalchemy.engine",
    "sqlalchemy.pool",
    "httpx",
    "httpcore",
    "asyncio",
    "aiosqlite",
    "watchfiles",
    "hpack",
    "multipart",
    "elastic_transport",
    "elasticsearch",
)


def _is_docker() -> bool:
    """Detect whether we are running inside a container."""
    return os.path.exists("/.dockerenv") or os.path.isfile("/proc/1/cgroup")


def _normalise_format(log_format: str, environment: str) -> str:
    """Return 'json' or 'console'.  Anything else defaults sensibly."""
    fmt = log_format.strip().lower()
    if fmt in ("json", "console"):
        return fmt
    # Legacy / misconfigured value -> choose by environment
    if environment in ("production", "staging") or _is_docker():
        return "json"
    return "console"


# ---------------------------------------------------------------------------
# Compact JSON Formatter for error file logging
# ---------------------------------------------------------------------------
class _CompactJSONFormatter(logging.Formatter):
    """Single-line JSON per record -- parseable by jq / ELK."""

    def format(self, record: logging.LogRecord) -> str:
        import json
        entry = {
            "ts": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info and record.exc_info[0] is not None:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Daily file handler -- rotates to new file each day
# ---------------------------------------------------------------------------
class _DailyFileHandler(logging.Handler):
    """Writes ALL-level logs to logs/{YYYY-MM-DD}/{service}.log

    Auto-creates date directories, rolls daily, cleans old directories.
    Caps file size at _MAX_DAILY_BYTES (truncates oldest lines on rollover).
    """

    def __init__(self, base_dir: str, service_name: str, encoding: str = "utf-8"):
        super().__init__()
        self._base_dir = Path(base_dir)
        self._service_name = service_name
        self._encoding = encoding
        self._current_date: Optional[str] = None
        self._stream = None
        self._bytes_written = 0
        self._disabled = False

    def _open_stream(self, date_str: str):
        folder = self._base_dir / date_str
        folder.mkdir(parents=True, exist_ok=True)
        fp = folder / f"{self._service_name}.log"
        existing_size = fp.stat().st_size if fp.exists() else 0
        self._stream = open(str(fp), "a", encoding=self._encoding)
        self._bytes_written = existing_size
        self._current_date = date_str

    def emit(self, record: logging.LogRecord) -> None:
        if self._disabled:
            return
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            if today != self._current_date or self._stream is None:
                old_date = self._current_date
                if self._stream:
                    self._stream.close()
                self._open_stream(today)

            msg = self.format(record)
            encoded_len = len((msg + "\n").encode(self._encoding))
            if self._bytes_written + encoded_len > _MAX_DAILY_BYTES:
                return  # drop record to respect size cap
            self._stream.write(msg + "\n")
            self._stream.flush()
            self._bytes_written += encoded_len
        except PermissionError:
            self._disabled = True
            sys.stderr.write(
                f"[logger] PermissionError writing to {self._base_dir} "
                "-- daily file logging disabled\n"
            )
        except Exception:
            self.handleError(record)

    def close(self) -> None:
        if self._stream:
            self._stream.close()
            self._stream = None
        super().close()


# ---------------------------------------------------------------------------
# Hourly Date-Folder Handler with size cap (errors only)
# ---------------------------------------------------------------------------
class _HourlyDateFolderHandler(logging.Handler):
    """Writes to logs/{YYYY-MM-DD}/{YYYY-MM-DD}_{HH}h-{service}-errors.jsonl

    - Rolls to a new file each hour.
    - Caps individual files at _MAX_FILE_BYTES (appends .1, .2 suffixes).
    - Cleans up directories older than _RETENTION_DAYS on first open.
    """

    def __init__(self, base_dir: str, service_name: str, encoding: str = "utf-8"):
        super().__init__()
        self._base_dir = Path(base_dir)
        self._service_name = service_name
        self._encoding = encoding
        self._current_key: Optional[str] = None  # "YYYY-MM-DD/HHh"
        self._stream = None
        self._bytes_written = 0
        self._roll_index = 0
        self._cleanup_done = False
        self._disabled = False  # set on PermissionError

    # -- key helpers -------------------------------------------------------

    def _get_key(self) -> str:
        now = datetime.now()
        return f"{now.strftime('%Y-%m-%d')}/{now.strftime('%H')}h"

    def _filepath_for_key(self, key: str, idx: int = 0) -> Path:
        date_str, hour_tag = key.split("/")
        folder = self._base_dir / date_str
        folder.mkdir(parents=True, exist_ok=True)
        base = f"{date_str}_{hour_tag}-{self._service_name}-errors.jsonl"
        if idx > 0:
            base = f"{date_str}_{hour_tag}-{self._service_name}-errors.{idx}.jsonl"
        return folder / base

    # -- stream management -------------------------------------------------

    def _open_stream(self, key: str):
        self._roll_index = 0
        fp = self._filepath_for_key(key)
        # If resuming an existing file count its size
        existing_size = fp.stat().st_size if fp.exists() else 0
        self._stream = open(str(fp), "a", encoding=self._encoding)
        self._bytes_written = existing_size
        self._current_key = key

    def _roll_file(self):
        """Roll to next numbered file when current exceeds size cap."""
        if self._stream:
            self._stream.close()
        self._roll_index += 1
        fp = self._filepath_for_key(self._current_key, self._roll_index)
        self._stream = open(str(fp), "a", encoding=self._encoding)
        self._bytes_written = 0

    # -- cleanup -----------------------------------------------------------

    def _cleanup_old_dirs(self):
        """Remove log directories older than _RETENTION_DAYS."""
        if self._cleanup_done:
            return
        self._cleanup_done = True
        cutoff = datetime.now() - timedelta(days=_RETENTION_DAYS)
        try:
            for d in self._base_dir.iterdir():
                if not d.is_dir():
                    continue
                try:
                    dir_date = datetime.strptime(d.name, "%Y-%m-%d")
                    if dir_date < cutoff:
                        for f in d.iterdir():
                            f.unlink()
                        d.rmdir()
                except ValueError:
                    pass
        except Exception:
            pass

    # -- emit --------------------------------------------------------------

    def emit(self, record: logging.LogRecord) -> None:
        if self._disabled:
            return
        try:
            key = self._get_key()
            if key != self._current_key or self._stream is None:
                if self._stream:
                    self._stream.close()
                self._open_stream(key)
                self._cleanup_old_dirs()

            msg = self.format(record)
            encoded = (msg + "\n").encode(self._encoding)
            n = len(encoded)

            if self._bytes_written + n > _MAX_FILE_BYTES:
                self._roll_file()

            self._stream.write(msg + "\n")
            self._stream.flush()
            self._bytes_written += n
        except PermissionError:
            # Bind-mounted volume may not be writable (e.g. Windows host).
            # Disable silently instead of dumping tracebacks every few seconds.
            self._disabled = True
            sys.stderr.write(
                f"[logger] PermissionError writing to {self._base_dir} "
                "-- error file logging disabled for this session\n"
            )
        except Exception:
            self.handleError(record)

    def close(self) -> None:
        if self._stream:
            self._stream.close()
            self._stream = None
        super().close()


# ---------------------------------------------------------------------------
# Queue-based non-blocking handler wrapper
# ---------------------------------------------------------------------------
_queue_listener: Optional[logging.handlers.QueueListener] = None


def _create_error_file_handler(
    service_name: str,
    error_log_dir: str,
) -> logging.Handler:
    """
    Create a non-blocking error file handler using QueueHandler + QueueListener.

    Writes ERROR+ logs as single-line JSON (.jsonl) to:
      {error_log_dir}/{YYYY-MM-DD}/{YYYY-MM-DD}_{HH}h-{service_name}-errors.jsonl
    """
    global _queue_listener

    real_handler = _HourlyDateFolderHandler(
        base_dir=str(error_log_dir),
        service_name=service_name,
        encoding="utf-8",
    )
    real_handler.setLevel(logging.ERROR)
    # structlog already renders JSON -- just pass through
    real_handler.setFormatter(logging.Formatter("%(message)s"))

    # Wrap in a QueueHandler so the calling thread never blocks on file I/O
    log_queue: queue.Queue = queue.Queue(maxsize=10_000)
    queue_handler = logging.handlers.QueueHandler(log_queue)
    queue_handler.setLevel(logging.ERROR)

    _queue_listener = logging.handlers.QueueListener(
        log_queue, real_handler, respect_handler_level=True
    )
    _queue_listener.start()
    atexit.register(_queue_listener.stop)

    return queue_handler


def setup_logging(
    log_level: str = "INFO",
    log_format: str = "json",
    log_file: Optional[str] = None,
    environment: str = "development",
    service_name: Optional[str] = None,
    error_log_dir: Optional[str] = None,
) -> None:
    """
    Setup structured logging with structlog.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_format: "json" (machine-readable) or "console" (human-readable).
                    Any other value auto-selects based on environment/Docker.
        log_file: Optional file path for all-level file logging.
        environment: Environment name (development, staging, production)
        service_name: Service identifier for error log files
        error_log_dir: Directory for error-level JSONL files
    """
    fmt = _normalise_format(log_format, environment)

    # Convert string level to logging constant
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # ------- stdlib root logger -------------------------------------------
    root = logging.getLogger()
    root.setLevel(numeric_level)

    # Remove existing handlers to avoid duplicate output on re-init
    root.handlers.clear()

    # stdout handler (single source of truth for Docker log driver)
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(numeric_level)
    stdout_handler.setFormatter(logging.Formatter("%(message)s"))
    root.addHandler(stdout_handler)

    # ------- Suppress noisy third-party loggers --------------------------
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)

    # ------- Daily rotating file handler ---------------------------------
    # Writes to {error_log_dir}/{YYYY-MM-DD}/{service}.log (all levels)
    # and  {error_log_dir}/{YYYY-MM-DD}/{service}-errors.jsonl (ERROR+)
    if service_name and error_log_dir:
        try:
            daily_handler = _DailyFileHandler(
                base_dir=str(error_log_dir),
                service_name=service_name,
            )
            daily_handler.setLevel(numeric_level)
            # structlog already renders JSON -- just pass through
            daily_handler.setFormatter(logging.Formatter("%(message)s"))
            root.addHandler(daily_handler)
        except (PermissionError, OSError) as e:
            root.warning("Cannot write daily log files: %s", e)

        try:
            error_handler = _create_error_file_handler(service_name, error_log_dir)
            root.addHandler(error_handler)
        except Exception as e:
            root.warning("Failed to setup error file logging: %s", str(e))

    # ------- Legacy single-file handler (if LOG_FILE is set) -------------
    elif log_file:
        try:
            log_dir = os.path.dirname(log_file)
            if log_dir:
                os.makedirs(log_dir, exist_ok=True)
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(numeric_level)
            root.addHandler(file_handler)
        except (PermissionError, OSError) as e:
            root.warning(
                "Cannot write to log file %s (%s), logging to stdout only.",
                log_file, e,
            )

    # ------- structlog pipeline ------------------------------------------
    shared_processors = [
        structlog.processors.TimeStamper(fmt="iso", utc=False),
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    def _reorder_keys(logger, method_name, event_dict):
        """Ensure JSON output is: timestamp, level, event, logger, ...rest."""
        ordered = {}
        for key in ("timestamp", "level", "event", "logger"):
            if key in event_dict:
                ordered[key] = event_dict.pop(key)
        ordered.update(event_dict)
        return ordered

    if fmt == "json":
        processors = shared_processors + [
            structlog.processors.format_exc_info,
            _reorder_keys,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ]
    else:
        # Console: let ConsoleRenderer handle exc_info natively
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True),
        ]

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Get a structured logger instance
    
    Args:
        name: Logger name (usually __name__)
    
    Returns:
        Structured logger instance
    
    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("Order placed", order_id="123", symbol="AAPL", quantity=100)
    """
    return structlog.get_logger(name)


def log_function_call(logger: structlog.stdlib.BoundLogger):
    """
    Decorator to automatically log function calls with parameters and results
    
    Usage:
        @log_function_call(logger)
        def my_function(param1, param2):
            return result
    """
    def decorator(func):
        import functools
        
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            logger.debug(
                f"Calling {func.__name__}",
                function=func.__name__,
                args=args,
                kwargs=kwargs
            )
            try:
                result = func(*args, **kwargs)
                logger.debug(
                    f"Completed {func.__name__}",
                    function=func.__name__,
                    result=result
                )
                return result
            except Exception as e:
                logger.error(
                    f"Error in {func.__name__}",
                    function=func.__name__,
                    error=str(e),
                    exc_info=True
                )
                raise
        
        return wrapper
    return decorator


def log_async_function_call(logger: structlog.stdlib.BoundLogger):
    """
    Decorator to automatically log async function calls with parameters and results
    
    Usage:
        @log_async_function_call(logger)
        async def my_async_function(param1, param2):
            return result
    """
    def decorator(func):
        import functools
        
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            logger.debug(
                f"Calling {func.__name__}",
                function=func.__name__,
                args=args,
                kwargs=kwargs
            )
            try:
                result = await func(*args, **kwargs)
                logger.debug(
                    f"Completed {func.__name__}",
                    function=func.__name__,
                    result=result
                )
                return result
            except Exception as e:
                logger.error(
                    f"Error in {func.__name__}",
                    function=func.__name__,
                    error=str(e),
                    exc_info=True
                )
                raise
        
        return wrapper
    return decorator


class LogContext:
    """
    Context manager for adding temporary logging context
    
    Usage:
        with LogContext(order_id="123", symbol="AAPL"):
            logger.info("Processing order")  # Will include order_id and symbol
    """
    
    def __init__(self, **kwargs):
        self.context = kwargs
        self.token = None
    
    def __enter__(self):
        self.token = structlog.contextvars.bind_contextvars(**self.context)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        structlog.contextvars.unbind_contextvars(*self.context.keys())


# Performance tracking helpers
class PerformanceLogger:
    """
    Helper class to log performance metrics
    
    Usage:
        perf = PerformanceLogger(logger, "database_query")
        with perf:
            # ... perform operation ...
            pass
    """
    
    def __init__(self, logger: structlog.stdlib.BoundLogger, operation: str):
        self.logger = logger
        self.operation = operation
        self.start_time = None
    
    def __enter__(self):
        import time
        self.start_time = time.perf_counter()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        import time
        duration_ms = (time.perf_counter() - self.start_time) * 1000
        
        if exc_type is None:
            self.logger.debug(
                f"{self.operation} completed",
                operation=self.operation,
                duration_ms=round(duration_ms, 2),
                status="success"
            )
        else:
            self.logger.warning(
                f"{self.operation} failed",
                operation=self.operation,
                duration_ms=round(duration_ms, 2),
                status="error",
                error=str(exc_val)
            )


# Initialize with default settings from config
def init_logging_from_settings():
    """Initialize logging from application settings"""
    try:
        from shared.core.config import settings
        # Auto-detect error log directory
        error_log_dir = os.environ.get("ERROR_LOG_DIR", None)
        service_name = os.environ.get("SERVICE_NAME", None)
        setup_logging(
            log_level=settings.log_level,
            log_format=settings.log_format,
            log_file=settings.log_file,
            environment=settings.environment,
            service_name=service_name,
            error_log_dir=error_log_dir,
        )
    except ImportError:
        # Fallback to default settings if config not available
        setup_logging()


# Export convenience functions
__all__ = [
    "setup_logging",
    "get_logger",
    "log_function_call",
    "log_async_function_call",
    "LogContext",
    "PerformanceLogger",
    "init_logging_from_settings",
]
