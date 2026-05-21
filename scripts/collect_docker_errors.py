#!/usr/bin/env python3
"""
============================================================================
Docker Services Error Log Collector
============================================================================
Purpose: Collect and categorize error logs from all Docker services,
         saving them to dated files in the logs/ directory.

Usage:
    # Collect errors from the last hour (default)
    python scripts/collect_docker_errors.py

    # Collect errors from the last 30 minutes
    python scripts/collect_docker_errors.py --since 30m

    # Collect all errors since container start
    python scripts/collect_docker_errors.py --since all

    # Run in watch mode (continuous monitoring every 5 minutes)
    python scripts/collect_docker_errors.py --watch

    # Custom watch interval (every 2 minutes)
    python scripts/collect_docker_errors.py --watch --interval 120

Author: PySTest23123 Architecture Team
Date: 2026-02-22
============================================================================
"""

import subprocess
import re
import json
import os
import sys
import time
import argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from zoneinfo import ZoneInfo

# KST timezone -- inline to avoid dependency on shared module in Docker container
KST = ZoneInfo("Asia/Seoul")


# ============================================================================
# Configuration
# ============================================================================

PROJECT_ROOT = Path(__file__).parent.parent
LOGS_DIR = Path(os.environ.get("ERROR_LOG_DIR", str(PROJECT_ROOT / "logs")))

# Docker service names to monitor
DOCKER_SERVICES = [
    "trading_backend",
    "trading_frontend",
    "trading_kibana",
    "trading_crawler",
    "trading_bot",
    "trading_db",
    "trading_redis",
    "trading_elasticsearch",
]

# Service display names
SERVICE_LABELS = {
    "trading_backend": "Backend API (FastAPI)",
    "trading_frontend": "Frontend (Next.js)",
    "trading_kibana": "Kibana Dashboard",
    "trading_crawler": "News Crawler Service",
    "trading_bot": "Trading Bot Service",
    "trading_db": "PostgreSQL/TimescaleDB",
    "trading_redis": "Redis Cache",
    "trading_elasticsearch": "Elasticsearch",
}

# Error patterns to match (case-insensitive)
ERROR_PATTERNS = [
    r"\berror\b",
    r"\bexception\b",
    r"\bfatal\b",
    r"\bcritical\b",
    r"\btraceback\b",
    r"\bfailed\b",
    r"\bpanic\b",
    r"HTTP/[\d.]+ [5]\d{2}",  # HTTP 5xx
]

# Patterns to exclude (false positives)
EXCLUDE_PATTERNS = [
    r"error_handlers",
    r"handler_count",
    r"error_count=0",
    r"NoKeySetOptimization",
    r"ExitOnOutOfMemoryError",
    r"HeapDumpOnOutOfMemoryError",
    r"OmitStackTraceInFastThrow",
    r"ErrorFile",
    r"Error file logging enabled",  # structlog file handler init message
    r"HeapDumpPath",
    r"log4j",
    r"gc\.log",
    r"NativeCommandError",
    r"CategoryInfo",
    r"FullyQualifiedError",
    r"error_page",          # Next.js error page route
    r"_error\.js",          # Next.js error component
    r"errorOverlay",        # Next.js dev overlay
    r"errors\.ts",          # TypeScript error type files
    r'"level":\s*"info"',   # structlog info-level JSON logs
    r"0 failed",            # success messages (e.g. '7 succeeded, 0 failed')
    r"Unclosed client session",  # Python ResourceWarning (not a real error)
    r"ES sync completed",   # info-level summary
]

# Severity classification patterns
SEVERITY_PATTERNS = {
    "CRITICAL": [
        r"\bcritical\b",
        r"\bfatal\b",
        r"\bpanic\b",
        r"out of memory",
        r"segmentation fault",
        r"killed",
    ],
    "ERROR": [
        r"\[error\s*\]",
        r"\berror\b",
        r"\bexception\b",
        r"HTTP/[\d.]+ [5]\d{2}",
        r"status[_: ]+5\d{2}",
    ],
    "WARNING": [
        r"\[warning\s*\]",
        r"\bwarning\b",
        r"\bwarn\b",
    ],
}


# ============================================================================
# Data Classes
# ============================================================================

class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


@dataclass
class ErrorEntry:
    """Single error log entry"""
    timestamp: str
    severity: Severity
    message: str
    raw_lines: List[str] = field(default_factory=list)
    module: str = ""
    traceback: Optional[str] = None


@dataclass
class ServiceErrors:
    """Error collection for a single service"""
    service_name: str
    display_name: str
    errors: List[ErrorEntry] = field(default_factory=list)
    is_running: bool = True
    container_status: str = "unknown"

    @property
    def error_count(self) -> int:
        return len(self.errors)

    @property
    def critical_count(self) -> int:
        return sum(1 for e in self.errors if e.severity == Severity.CRITICAL)

    @property
    def error_only_count(self) -> int:
        return sum(1 for e in self.errors if e.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for e in self.errors if e.severity == Severity.WARNING)


# ============================================================================
# Core Logic
# ============================================================================

class DockerErrorCollector:
    """Collects and categorizes error logs from Docker services"""

    def __init__(self, since: str = "1h"):
        """
        Args:
            since: Time filter for docker logs (e.g., "1h", "30m", "all")
        """
        self.since = since
        self._compiled_error = re.compile(
            "|".join(ERROR_PATTERNS), re.IGNORECASE
        )
        self._compiled_exclude = re.compile(
            "|".join(EXCLUDE_PATTERNS), re.IGNORECASE
        )
        self._compiled_severity = {
            sev: re.compile("|".join(pats), re.IGNORECASE)
            for sev, pats in SEVERITY_PATTERNS.items()
        }
        # Timestamp patterns for various log formats
        self._ts_patterns = [
            # ISO 8601: 2026-02-22T08:56:04.926212Z
            re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[\.\d]*Z?)"),
            # Common: 2026-02-22 08:56:04
            re.compile(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})"),
            # PostgreSQL: 2026-02-22 08:43:33.220 UTC
            re.compile(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d+ \w+)"),
            # ES JSON @timestamp
            re.compile(r'"@timestamp"\s*:\s*"([^"]+)"'),
        ]

        # Try to use Docker SDK (python docker library), fallback to CLI
        self._docker_client = None
        try:
            import docker
            self._docker_client = docker.from_env()
            self._docker_client.ping()
        except Exception:
            self._docker_client = None

    def _run_docker_cmd(self, args: List[str]) -> Tuple[str, int]:
        """Execute docker CLI command and return (stdout, returncode)"""
        try:
            result = subprocess.run(
                ["docker"] + args,
                capture_output=True,
                text=True,
                timeout=30,
                encoding="utf-8",
                errors="replace",
            )
            combined = result.stdout + result.stderr
            return combined, result.returncode
        except subprocess.TimeoutExpired:
            return "[TIMEOUT] Docker command timed out", 1
        except FileNotFoundError:
            return "[ERROR] Docker not found in PATH", 1

    def get_container_status(self, service: str) -> Tuple[bool, str]:
        """Check if container is running"""
        if self._docker_client:
            try:
                container = self._docker_client.containers.get(service)
                status = container.status
                return status == "running", status
            except Exception:
                return False, "not_found"
        else:
            out, rc = self._run_docker_cmd([
                "inspect", "--format", "{{.State.Status}}", service
            ])
            status = out.strip()
            return status == "running", status

    def get_service_logs(self, service: str) -> str:
        """Get logs from a Docker service"""
        if self._docker_client:
            try:
                container = self._docker_client.containers.get(service)
                kwargs = {"stdout": True, "stderr": True, "timestamps": True}
                if self.since and self.since != "all":
                    kwargs["since"] = self._parse_since(self.since)
                logs = container.logs(**kwargs)
                if isinstance(logs, bytes):
                    return logs.decode("utf-8", errors="replace")
                return str(logs)
            except Exception as e:
                return f"[ERROR] Failed to get logs via SDK: {e}"
        else:
            args = ["logs", "--timestamps", service]
            if self.since and self.since != "all":
                args.extend(["--since", self.since])
            out, _ = self._run_docker_cmd(args)
            return out

    @staticmethod
    def _parse_since(since_str: str) -> int:
        """Parse 'since' string (e.g., '1h', '30m') to seconds ago for SDK"""
        import calendar
        now = int(time.time())
        match = re.match(r"(\d+)([smhd])", since_str)
        if match:
            value = int(match.group(1))
            unit = match.group(2)
            multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400}
            return now - (value * multipliers.get(unit, 60))
        return now - 3600  # Default 1 hour

    def _extract_timestamp(self, line: str) -> str:
        """Extract timestamp from a log line"""
        for pattern in self._ts_patterns:
            match = pattern.search(line)
            if match:
                return match.group(1)
        return ""

    def _classify_severity(self, line: str) -> Severity:
        """Classify the severity of an error line"""
        # Priority 1: Parse structlog JSON "level" field
        level_match = re.search(r'"level":\s*"(\w+)"', line)
        if level_match:
            level_str = level_match.group(1).lower()
            level_map = {
                "critical": Severity.CRITICAL,
                "fatal": Severity.CRITICAL,
                "error": Severity.ERROR,
                "warning": Severity.WARNING,
                "warn": Severity.WARNING,
                "info": Severity.INFO,
                "debug": Severity.INFO,
            }
            if level_str in level_map:
                return level_map[level_str]
        # Priority 2: Keyword-based classification
        for sev_name, pattern in self._compiled_severity.items():
            if pattern.search(line):
                return Severity(sev_name)
        return Severity.WARNING

    def _extract_module(self, line: str) -> str:
        """Extract module/logger name from log line"""
        # structlog format: [module.name]
        match = re.search(r"\[([a-zA-Z_][a-zA-Z0-9_.]+)\]", line)
        if match:
            return match.group(1)
        # Python logger format: module.name -
        match = re.search(r"(\w+\.\w+[\.\w]*)\s*[-:]", line)
        if match:
            return match.group(1)
        return ""

    def _is_error_line(self, line: str) -> bool:
        """Check if a line contains an error pattern"""
        if not line.strip():
            return False
        if self._compiled_exclude.search(line):
            return False
        return bool(self._compiled_error.search(line))

    def _is_traceback_line(self, line: str) -> bool:
        """Check if line is part of a Python traceback"""
        stripped = line.strip()
        return (
            stripped.startswith("Traceback (most recent call last):")
            or stripped.startswith("File ")
            or stripped.startswith("  File ")
            or re.match(r"^\s+\w+Error:", stripped) is not None
            or re.match(r"^\s+\w+Exception:", stripped) is not None
            or stripped.startswith("raise ")
            or stripped.startswith("    raise ")
            or stripped.startswith("During handling of")
        )

    def _parse_errors(self, logs: str) -> List[ErrorEntry]:
        """Parse log text into structured error entries"""
        errors: List[ErrorEntry] = []
        lines = logs.split("\n")
        i = 0

        while i < len(lines):
            line = lines[i]

            if self._is_error_line(line):
                timestamp = self._extract_timestamp(line)
                severity = self._classify_severity(line)
                module = self._extract_module(line)
                raw_lines = [line.rstrip()]

                # Collect traceback if present
                traceback_lines = []
                j = i + 1
                while j < len(lines) and self._is_traceback_line(lines[j]):
                    traceback_lines.append(lines[j].rstrip())
                    raw_lines.append(lines[j].rstrip())
                    j += 1

                # Also check for continuation of the same error (indented lines)
                while j < len(lines) and lines[j].startswith("  ") and not self._is_error_line(lines[j]):
                    raw_lines.append(lines[j].rstrip())
                    j += 1

                entry = ErrorEntry(
                    timestamp=timestamp or "unknown",
                    severity=severity,
                    message=line.strip()[:300],  # Cap message length
                    raw_lines=raw_lines,
                    module=module,
                    traceback="\n".join(traceback_lines) if traceback_lines else None,
                )
                errors.append(entry)
                i = j
            else:
                i += 1

        return errors

    def _deduplicate_errors(self, errors: List[ErrorEntry]) -> List[ErrorEntry]:
        """Remove duplicate errors (same message)"""
        seen = set()
        unique = []
        for err in errors:
            # Normalize for dedup: strip timestamps and variable parts
            key = re.sub(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}[.\d]*Z?", "", err.message)
            key = re.sub(r"\d+\.\d+\.\d+\.\d+", "IP", key)  # Normalize IPs
            key = key.strip()
            if key not in seen:
                seen.add(key)
                unique.append(err)
        return unique

    def collect_service(self, service: str) -> ServiceErrors:
        """Collect errors for a single service"""
        display = SERVICE_LABELS.get(service, service)
        result = ServiceErrors(
            service_name=service,
            display_name=display,
        )

        # Check container status
        is_running, status = self.get_container_status(service)
        result.is_running = is_running
        result.container_status = status

        if not is_running:
            result.errors.append(ErrorEntry(
                timestamp=datetime.now(KST).isoformat(),
                severity=Severity.CRITICAL,
                message=f"Container is not running (status: {status})",
                raw_lines=[f"Container {service} status: {status}"],
            ))
            return result

        # Get and parse logs
        logs = self.get_service_logs(service)
        errors = self._parse_errors(logs)
        result.errors = self._deduplicate_errors(errors)

        return result

    def collect_all(self) -> List[ServiceErrors]:
        """Collect errors from all services"""
        results = []
        for service in DOCKER_SERVICES:
            results.append(self.collect_service(service))
        return results


# ============================================================================
# Report Formatters
# ============================================================================

class ErrorReportFormatter:
    """Format error reports for output"""

    @staticmethod
    def format_text_report(
        services: List[ServiceErrors],
        generated_at: Optional[datetime] = None,
        since: str = "1h",
    ) -> str:
        """Format a human-readable text report"""
        now = generated_at or datetime.now()
        lines = []
        sep_thick = "=" * 80
        sep_thin = "-" * 60

        lines.append(sep_thick)
        lines.append("Docker Services Error Log Report")
        lines.append(f"Generated: {now.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Time range: last {since}" if since != "all" else "Time range: all (since container start)")
        lines.append(sep_thick)
        lines.append("")

        total_errors = 0
        total_critical = 0
        total_warnings = 0
        services_with_errors = []

        for svc in services:
            lines.append(sep_thin)
            lines.append(f"[{svc.service_name}] - {svc.display_name}")
            lines.append(sep_thin)

            if not svc.is_running:
                lines.append(f"  *** CONTAINER NOT RUNNING (status: {svc.container_status}) ***")
                lines.append("")
                total_critical += 1
                services_with_errors.append(svc.service_name)
                continue

            if svc.error_count == 0:
                lines.append("  (No errors found)")
            else:
                services_with_errors.append(svc.service_name)
                lines.append(f"  Total entries: {svc.error_count}")
                if svc.critical_count > 0:
                    lines.append(f"  Critical: {svc.critical_count}")
                if svc.error_only_count > 0:
                    lines.append(f"  Errors: {svc.error_only_count}")
                if svc.warning_count > 0:
                    lines.append(f"  Warnings: {svc.warning_count}")
                lines.append("")

                for idx, err in enumerate(svc.errors, 1):
                    lines.append(f"  [{err.severity.value} {idx}]")
                    lines.append(f"    Timestamp: {err.timestamp}")
                    if err.module:
                        lines.append(f"    Module: {err.module}")
                    lines.append(f"    Message: {err.message}")
                    if err.traceback:
                        lines.append(f"    Traceback:")
                        for tb_line in err.traceback.split("\n")[:10]:
                            lines.append(f"      {tb_line.strip()}")
                    lines.append("")

            total_errors += svc.error_only_count
            total_critical += svc.critical_count
            total_warnings += svc.warning_count

        # Summary
        lines.append(sep_thick)
        lines.append("Summary")
        lines.append(sep_thick)
        clean_services = [
            s.service_name for s in services
            if s.error_count == 0 and s.is_running
        ]
        lines.append(f"  Total services scanned: {len(services)}")
        lines.append(f"  Services with errors: {len(services_with_errors)} ({', '.join(services_with_errors) if services_with_errors else 'none'})")
        lines.append(f"  Services clean: {len(clean_services)} ({', '.join(clean_services) if clean_services else 'none'})")
        lines.append(f"  Critical: {total_critical}  |  Errors: {total_errors}  |  Warnings: {total_warnings}")
        lines.append(sep_thick)
        lines.append("End of Report")
        lines.append(sep_thick)

        return "\n".join(lines)

    @staticmethod
    def format_json_report(
        services: List[ServiceErrors],
        generated_at: Optional[datetime] = None,
        since: str = "1h",
    ) -> str:
        """Format a JSON report for programmatic consumption"""
        now = generated_at or datetime.now()
        report = {
            "generated_at": now.isoformat(),
            "time_range": since,
            "services": {},
            "summary": {
                "total_services": len(services),
                "services_with_errors": 0,
                "total_critical": 0,
                "total_errors": 0,
                "total_warnings": 0,
            },
        }

        for svc in services:
            svc_data = {
                "display_name": svc.display_name,
                "is_running": svc.is_running,
                "container_status": svc.container_status,
                "error_count": svc.error_count,
                "critical_count": svc.critical_count,
                "error_only_count": svc.error_only_count,
                "warning_count": svc.warning_count,
                "errors": [],
            }
            for err in svc.errors:
                svc_data["errors"].append({
                    "timestamp": err.timestamp,
                    "severity": err.severity.value,
                    "module": err.module,
                    "message": err.message,
                    "has_traceback": err.traceback is not None,
                })

            report["services"][svc.service_name] = svc_data
            report["summary"]["total_critical"] += svc.critical_count
            report["summary"]["total_errors"] += svc.error_only_count
            report["summary"]["total_warnings"] += svc.warning_count
            if svc.error_count > 0:
                report["summary"]["services_with_errors"] += 1

        return json.dumps(report, indent=2, ensure_ascii=False)


# ============================================================================
# File Writer
# ============================================================================

class LogFileWriter:
    """Write error reports to dated log files in date/hour folder structure.
    
    Layout: logs/{YYYY-MM-DD}/{YYYY-MM-DD}_{HH}h-docker-errors.{log,json}
    
    Features:
    - gzip compression of files older than 1 hour
    - Auto-cleanup of directories older than 14 days
    """

    _RETENTION_DAYS = 30

    def __init__(self, logs_dir: Path = LOGS_DIR):
        self.logs_dir = logs_dir
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    def _get_date_dir(self) -> Path:
        """Get or create today's date directory."""
        date_dir = self.logs_dir / datetime.now().strftime("%Y-%m-%d")
        date_dir.mkdir(parents=True, exist_ok=True)
        # Ensure other containers (running as non-root) can write to this dir
        try:
            date_dir.chmod(0o777)
        except OSError:
            pass
        return date_dir

    def _get_filepath(self, ext: str = "log") -> Path:
        """Get hourly filepath: logs/{YYYY-MM-DD}/{YYYY-MM-DD}_{HH}h-docker-errors.{ext}"""
        date_dir = self._get_date_dir()
        date_str = datetime.now().strftime("%Y-%m-%d")
        hour_str = datetime.now().strftime("%H")
        return date_dir / f"{date_str}_{hour_str}h-docker-errors.{ext}"

    def _compress_old_files(self):
        """Disabled: gzip compression of old log files.

        Previously compressed log/json files older than 1 hour.
        Disabled to keep logs in plain text for easier inspection.
        """
        pass

    def write_text_report(self, content: str) -> Path:
        """Write text report (overwrites - latest snapshot for this hour)"""
        filepath = self._get_filepath("log")
        self._compress_old_files()

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        return filepath

    def write_json_report(self, content: str) -> Path:
        """Write JSON report (overwrites - latest snapshot for this hour)"""
        filepath = self._get_filepath("json")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return filepath

    def cleanup_old_logs(self, keep_days: int = None):
        """Remove date directories older than keep_days"""
        keep_days = keep_days or self._RETENTION_DAYS
        cutoff = datetime.now() - timedelta(days=keep_days)
        removed = 0
        for d in self.logs_dir.iterdir():
            if d.is_dir():
                match = re.match(r"(\d{4}-\d{2}-\d{2})$", d.name)
                if match:
                    try:
                        dir_date = datetime.strptime(match.group(1), "%Y-%m-%d")
                        if dir_date < cutoff:
                            for f in d.iterdir():
                                f.unlink()
                            d.rmdir()
                            removed += 1
                    except ValueError:
                        pass
        # Clean legacy flat files
        for f in self.logs_dir.glob("*-docker-errors.*"):
            if f.is_file():
                match = re.match(r"(\d{4}-\d{2}-\d{2})", f.name)
                if match:
                    try:
                        file_date = datetime.strptime(match.group(1), "%Y-%m-%d")
                        if file_date < cutoff:
                            f.unlink()
                            removed += 1
                    except ValueError:
                        pass
        if removed:
            print(f"  Cleaned up {removed} old log file(s)/folder(s) (>{keep_days} days)")


# ============================================================================
# Console Output
# ============================================================================

class Colors:
    """ANSI color codes for terminal output"""
    RED = "\033[91m"
    YELLOW = "\033[93m"
    GREEN = "\033[92m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    @classmethod
    def disable(cls):
        cls.RED = cls.YELLOW = cls.GREEN = cls.BLUE = cls.BOLD = cls.RESET = ""


def print_summary(services: List[ServiceErrors]):
    """Print colorized summary to console"""
    print(f"\n{Colors.BOLD}Docker Error Log Collection Summary{Colors.RESET}")
    print("-" * 50)

    for svc in services:
        if not svc.is_running:
            status = f"{Colors.RED}DOWN{Colors.RESET}"
        elif svc.critical_count > 0:
            status = f"{Colors.RED}{svc.error_count} errors ({svc.critical_count} critical){Colors.RESET}"
        elif svc.error_count > 0:
            status = f"{Colors.YELLOW}{svc.error_count} errors{Colors.RESET}"
        else:
            status = f"{Colors.GREEN}clean{Colors.RESET}"

        print(f"  {svc.service_name:<30} {status}")

    total_errors = sum(s.error_count for s in services)
    not_running = sum(1 for s in services if not s.is_running)

    if not_running:
        print(f"\n{Colors.RED}** {not_running} service(s) not running! **{Colors.RESET}")
    if total_errors == 0:
        print(f"\n{Colors.GREEN}All services clean - no errors found.{Colors.RESET}")
    print()


# ============================================================================
# Main
# ============================================================================

def run_collection(since: str = "1h", json_output: bool = False, quiet: bool = False):
    """Run a single collection cycle"""
    collector = DockerErrorCollector(since=since)
    writer = LogFileWriter()
    now = datetime.now()

    # Collect errors from all services
    if not quiet:
        print(f"Collecting Docker service errors (since: {since})...")

    services = collector.collect_all()

    # Generate and write reports
    text_report = ErrorReportFormatter.format_text_report(services, now, since)
    text_path = writer.write_text_report(text_report)

    if json_output:
        json_report = ErrorReportFormatter.format_json_report(services, now, since)
        json_path = writer.write_json_report(json_report)
        if not quiet:
            print(f"  JSON report: {json_path}")

    # Clean up old logs
    writer.cleanup_old_logs(keep_days=30)

    if not quiet:
        print_summary(services)
        print(f"  Log file: {text_path}")

    return services


def watch_mode(since: str = "5m", interval: int = 300, json_output: bool = False):
    """Continuously monitor Docker services at regular intervals"""
    print(f"{Colors.BOLD}Watch mode started{Colors.RESET} (interval: {interval}s, since: {since})")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            run_collection(since=since, json_output=json_output, quiet=False)
            print(f"Next check in {interval} seconds...\n")
            time.sleep(interval)
    except KeyboardInterrupt:
        print(f"\n{Colors.BOLD}Watch mode stopped.{Colors.RESET}")


def main():
    parser = argparse.ArgumentParser(
        description="Collect error logs from Docker services",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                      Collect errors from last 1 hour
  %(prog)s --since 30m          Collect errors from last 30 minutes
  %(prog)s --since all          Collect all errors since container start
  %(prog)s --watch              Watch mode (check every 5 minutes)
  %(prog)s --watch --interval 60  Watch mode (check every 1 minute)
  %(prog)s --json               Also generate JSON report
        """,
    )
    parser.add_argument(
        "--since",
        default="1h",
        help="Time filter for docker logs (e.g., 1h, 30m, 2h, all). Default: 1h",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Run in watch mode (continuous monitoring)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=300,
        help="Watch mode interval in seconds. Default: 300 (5 minutes)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Also generate JSON report alongside text",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colored output",
    )

    args = parser.parse_args()

    if args.no_color:
        Colors.disable()

    if args.watch:
        watch_mode(
            since=args.since if args.since != "1h" else "5m",
            interval=args.interval,
            json_output=args.json_output,
        )
    else:
        run_collection(since=args.since, json_output=args.json_output)


if __name__ == "__main__":
    main()
