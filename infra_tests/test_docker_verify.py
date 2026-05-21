#!/usr/bin/env python3
"""
Docker Build & Health Verification
====================================

Validates that all Docker Compose services:
1. Build successfully (backend, crawler, tradingbot images)
2. Run with healthy status
3. Respond on their health endpoints

Prerequisites:
    - Docker Desktop running
    - ``docker compose up -d`` already executed (or services running)

Usage:
    # From project root
    pytest infra_tests/test_docker_verify.py -v

    # Or standalone
    python infra_tests/test_docker_verify.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.error import URLError
from urllib.request import Request, urlopen

try:
    import pytest

    _parametrize = pytest.mark.parametrize
    _skip = pytest.skip
    _fail = pytest.fail
except ImportError:  # standalone execution without pytest
    pytest = None  # type: ignore[assignment]

    def _parametrize(*a, **kw):  # type: ignore[misc]
        """No-op decorator when pytest is absent."""
        return lambda fn: fn

    def _skip(msg: str = "") -> None:
        print(f"  SKIP: {msg}")

    def _fail(msg: str = "") -> None:
        raise AssertionError(msg)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# .env 에서 포트를 읽어온다 (없으면 docker-compose.yml 기본값 사용)
def _load_env_ports() -> Dict[str, int]:
    """Parse .env file for *_PORT variables."""
    defaults = {
        "API_PORT": 28001,
        "CRAWLER_PORT": 28002,
        "TRADINGBOT_PORT": 28003,
        "FRONTEND_PORT": 30001,
        "ES_PORT": 9200,
        "REDIS_PORT": 6379,
        "DB_PORT": 5432,
    }
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key in defaults and val.isdigit():
                    defaults[key] = int(val)
    return defaults


PORTS = _load_env_ports()

# 서비스별 (container_name, host_port, health_path)
SERVICES: List[Tuple[str, int, str]] = [
    ("trading_backend",  PORTS["API_PORT"],        "/health"),
    ("trading_crawler",  PORTS["CRAWLER_PORT"],     "/health"),
    ("trading_bot",      PORTS["TRADINGBOT_PORT"],  "/health"),
    ("trading_frontend", PORTS["FRONTEND_PORT"],    "/"),
]

# 빌드 대상 서비스 (docker compose service name)
BUILD_SERVICES = ["backend", "crawler", "trading-bot"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _docker(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    """Run a docker CLI command and return the result."""
    cmd = ["docker", *args]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(PROJECT_ROOT),
    )


def _compose(*args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    """Run a docker compose CLI command."""
    cmd = ["docker", "compose", *args]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(PROJECT_ROOT),
    )


def _http_get(url: str, timeout: int = 10) -> Tuple[int, str]:
    """Simple HTTP GET -- returns (status_code, body)."""
    req = Request(url, method="GET")
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except URLError as exc:
        if hasattr(exc, "code"):
            return exc.code, str(exc.reason)         # type: ignore[union-attr]
        raise


def _get_container_health(container_name: str) -> Optional[str]:
    """Return Docker health status string: 'healthy', 'unhealthy', 'starting', or None."""
    result = _docker(
        "inspect",
        "--format", "{{.State.Health.Status}}",
        container_name,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDockerBuild:
    """Docker 이미지 빌드 검증"""

    @_parametrize("service", BUILD_SERVICES)
    def test_image_builds_successfully(self, service: str) -> None:
        """각 서비스 Dockerfile이 에러 없이 빌드되는지 확인"""
        result = _compose("build", "--quiet", service, timeout=600)
        assert result.returncode == 0, (
            f"{service} build failed:\n"
            f"STDOUT: {result.stdout[-500:]}\n"
            f"STDERR: {result.stderr[-500:]}"
        )

    @_parametrize("service", BUILD_SERVICES)
    def test_image_uses_nonroot_user(self, service: str) -> None:
        """런타임 이미지가 non-root(UID != 0)로 실행되는지 확인"""
        # docker compose의 서비스 이름에서 이미지명 추론
        image_name = f"pystest23123-{service}:latest"
        result = _docker("run", "--rm", "--entrypoint", "id", image_name, "-u")
        if result.returncode != 0:
            _skip(f"Could not run image {image_name}: {result.stderr}")
        uid = result.stdout.strip()
        assert uid != "0", f"{service} runs as root (UID=0)"

    @_parametrize("service", BUILD_SERVICES)
    def test_image_has_venv(self, service: str) -> None:
        """런타임 이미지에 /app/.venv Python venv가 존재하는지 확인"""
        image_name = f"pystest23123-{service}:latest"
        result = _docker(
            "run", "--rm", "--entrypoint", "test",
            image_name, "-f", "/app/.venv/bin/python",
        )
        assert result.returncode == 0, f"{service} image missing /app/.venv/bin/python"

    @_parametrize("service", BUILD_SERVICES)
    def test_image_excludes_build_tools(self, service: str) -> None:
        """런타임 이미지에 gcc 등 빌드 도구가 포함되지 않았는지 확인"""
        image_name = f"pystest23123-{service}:latest"
        result = _docker(
            "run", "--rm", "--entrypoint", "which",
            image_name, "gcc",
        )
        assert result.returncode != 0, f"{service} runtime image contains gcc (build tool leak)"


class TestDockerHealth:
    """실행 중인 Docker 컨테이너 헬스체크 검증"""

    @_parametrize(
        "container_name,port,path",
        SERVICES,
        ids=[s[0] for s in SERVICES],
    )
    def test_container_is_healthy(
        self, container_name: str, port: int, path: str,
    ) -> None:
        """컨테이너의 Docker 헬스 상태가 'healthy'인지 확인"""
        status = _get_container_health(container_name)
        assert status is not None, f"Container {container_name} not found or not running"
        assert status == "healthy", (
            f"Container {container_name} health={status} (expected healthy)"
        )

    @_parametrize(
        "container_name,port,path",
        SERVICES,
        ids=[s[0] for s in SERVICES],
    )
    def test_health_endpoint_responds(
        self, container_name: str, port: int, path: str,
    ) -> None:
        """호스트에서 서비스 헬스 엔드포인트에 HTTP 200 응답을 받는지 확인"""
        url = f"http://localhost:{port}{path}"
        try:
            status_code, body = _http_get(url)
        except Exception as exc:
            _fail(f"{container_name} health endpoint unreachable: {url} -- {exc}")

        assert status_code == 200, (
            f"{container_name} {url} returned {status_code}"
        )

    def test_all_expected_containers_running(self) -> None:
        """docker ps에 모든 주요 컨테이너가 표시되는지 확인"""
        result = _docker("ps", "--format", "{{.Names}}")
        assert result.returncode == 0, "docker ps failed"
        running = set(result.stdout.strip().splitlines())

        expected = {
            "trading_backend",
            "trading_bot",
            "trading_crawler",
            "trading_frontend",
            "trading_db",
            "trading_redis",
            "trading_elasticsearch",
            "trading_kibana",
        }
        missing = expected - running
        assert not missing, f"Missing containers: {missing}"


class TestDockerInfra:
    """인프라 서비스(DB, Redis, ES) 접근 검증"""

    def test_postgres_accepts_connections(self) -> None:
        """PostgreSQL 컨테이너가 연결을 수락하는지 확인"""
        result = _docker(
            "exec", "trading_db",
            "pg_isready", "-U", "postgres",
        )
        assert result.returncode == 0, f"PostgreSQL not ready: {result.stderr}"

    def test_redis_responds_to_ping(self) -> None:
        """Redis 컨테이너가 PING에 PONG 응답하는지 확인"""
        # Redis requires AUTH -- use -a flag with password from env
        env_file = PROJECT_ROOT / ".env"
        redis_pw = ""
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("REDIS_PASSWORD="):
                    redis_pw = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
        cmd_args = ["exec", "trading_redis", "redis-cli"]
        if redis_pw:
            cmd_args.extend(["-a", redis_pw, "--no-auth-warning"])
        cmd_args.append("ping")
        result = _docker(*cmd_args)
        assert result.returncode == 0, f"Redis ping failed: {result.stderr}"
        assert "PONG" in result.stdout, f"Unexpected Redis response: {result.stdout}"

    def test_elasticsearch_cluster_health(self) -> None:
        """Elasticsearch 클러스터 헬스가 green 또는 yellow인지 확인"""
        url = f"http://localhost:{PORTS.get('ES_PORT', 9200)}/_cluster/health"
        try:
            status_code, body = _http_get(url)
        except Exception:
            _skip("Elasticsearch not reachable on host")

        assert status_code == 200, f"ES cluster health returned {status_code}"
        try:
            data = json.loads(body)
            assert data.get("status") in ("green", "yellow"), (
                f"ES cluster status={data.get('status')}"
            )
        except json.JSONDecodeError:
            _fail(f"ES cluster health response is not JSON: {body[:200]}")


# ---------------------------------------------------------------------------
# Standalone runner
# ---------------------------------------------------------------------------

def main() -> None:
    """Run all checks as a standalone script with human-readable output."""
    print("=" * 60)
    print("Docker Build & Health Verification")
    print("=" * 60)
    print()

    passed = 0
    failed = 0

    # --- Container health ---
    print("[1/3] Container Health")
    print("-" * 40)
    for name, port, path in SERVICES:
        status = _get_container_health(name)
        if status == "healthy":
            print(f"  [OK] {name}: {status}")
            passed += 1
        else:
            print(f"  [FAIL] {name}: {status or 'NOT FOUND'}")
            failed += 1

    print()

    # --- Health endpoints ---
    print("[2/3] Health Endpoints")
    print("-" * 40)
    for name, port, path in SERVICES:
        url = f"http://localhost:{port}{path}"
        try:
            code, _ = _http_get(url, timeout=5)
            if code == 200:
                print(f"  [OK] {url} -> {code}")
                passed += 1
            else:
                print(f"  [FAIL] {url} -> {code}")
                failed += 1
        except Exception as exc:
            print(f"  [FAIL] {url} -> {exc}")
            failed += 1

    print()

    # --- Infrastructure ---
    print("[3/3] Infrastructure")
    print("-" * 40)

    pg = _docker("exec", "trading_db", "pg_isready", "-U", "postgres")
    if pg.returncode == 0:
        print("  [OK] PostgreSQL accepting connections")
        passed += 1
    else:
        print("  [FAIL] PostgreSQL not ready")
        failed += 1

    # Redis with AUTH
    env_file = PROJECT_ROOT / ".env"
    redis_pw = ""
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("REDIS_PASSWORD="):
                redis_pw = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    rd_cmd = ["exec", "trading_redis", "redis-cli"]
    if redis_pw:
        rd_cmd.extend(["-a", redis_pw, "--no-auth-warning"])
    rd_cmd.append("ping")
    rd = _docker(*rd_cmd)
    if rd.returncode == 0 and "PONG" in rd.stdout:
        print("  [OK] Redis PONG")
        passed += 1
    else:
        print("  [FAIL] Redis not responding")
        failed += 1

    try:
        es_code, es_body = _http_get(
            f"http://localhost:{PORTS.get('ES_PORT', 9200)}/_cluster/health", timeout=5,
        )
        es_data = json.loads(es_body)
        es_status = es_data.get("status", "unknown")
        if es_status in ("green", "yellow"):
            print(f"  [OK] Elasticsearch cluster: {es_status}")
            passed += 1
        else:
            print(f"  [FAIL] Elasticsearch cluster: {es_status}")
            failed += 1
    except Exception as exc:
        print(f"  [FAIL] Elasticsearch: {exc}")
        failed += 1

    print()
    print("=" * 60)
    total = passed + failed
    print(f"Results: {passed}/{total} passed, {failed}/{total} failed")
    if failed:
        print("STATUS: FAIL")
        sys.exit(1)
    else:
        print("STATUS: PASS")
        sys.exit(0)


if __name__ == "__main__":
    main()
