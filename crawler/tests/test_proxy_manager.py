"""
Tests for Proxy Manager

프록시 관리자 테스트
"""

import asyncio
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from crawler.app.core.proxy_manager import (
    ProxyProtocol,
    RotationStrategy,
    ProxyConfig,
    ProxyPoolConfig,
    ProxyPool,
    ProxySession,
    create_proxy_pool,
)
from shared.core.timezone import KST


# ============================================================================
# Test: ProxyProtocol Enum
# ============================================================================

def test_proxy_protocol_values():
    """프록시 프로토콜 값 확인"""
    assert ProxyProtocol.HTTP.value == "http"
    assert ProxyProtocol.HTTPS.value == "https"
    assert ProxyProtocol.SOCKS4.value == "socks4"
    assert ProxyProtocol.SOCKS5.value == "socks5"


# ============================================================================
# Test: RotationStrategy Enum
# ============================================================================

def test_rotation_strategy_values():
    """회전 전략 값 확인"""
    assert RotationStrategy.ROUND_ROBIN.value == "round_robin"
    assert RotationStrategy.RANDOM.value == "random"
    assert RotationStrategy.LEAST_USED.value == "least_used"


# ============================================================================
# Test: ProxyConfig
# ============================================================================

def test_proxy_config_initialization():
    """프록시 설정 초기화"""
    proxy = ProxyConfig(
        host="proxy1.example.com",
        port=8080,
        protocol=ProxyProtocol.HTTP,
    )
    
    assert proxy.host == "proxy1.example.com"
    assert proxy.port == 8080
    assert proxy.protocol == ProxyProtocol.HTTP
    assert proxy.is_healthy is True
    assert proxy.total_requests == 0
    assert proxy.consecutive_failures == 0


def test_proxy_config_get_proxy_url_simple():
    """프록시 URL 생성 (인증 없음)"""
    proxy = ProxyConfig(
        host="proxy1.example.com",
        port=8080,
        protocol=ProxyProtocol.HTTP,
    )
    
    assert proxy.get_proxy_url() == "http://proxy1.example.com:8080"


def test_proxy_config_get_proxy_url_with_auth():
    """프록시 URL 생성 (인증 있음)"""
    proxy = ProxyConfig(
        host="proxy1.example.com",
        port=8080,
        protocol=ProxyProtocol.HTTP,
        username="user",
        password="pass",
    )
    
    assert proxy.get_proxy_url() == "http://user:pass@proxy1.example.com:8080"


def test_proxy_config_record_success():
    """성공 기록"""
    proxy = ProxyConfig(host="proxy1.example.com", port=8080)
    
    proxy.record_success()
    
    assert proxy.total_requests == 1
    assert proxy.successful_requests == 1
    assert proxy.failed_requests == 0
    assert proxy.consecutive_failures == 0
    assert proxy.is_healthy is True
    assert proxy.last_used_at is not None


def test_proxy_config_record_failure():
    """실패 기록"""
    proxy = ProxyConfig(host="proxy1.example.com", port=8080)
    
    proxy.record_failure()
    
    assert proxy.total_requests == 1
    assert proxy.successful_requests == 0
    assert proxy.failed_requests == 1
    assert proxy.consecutive_failures == 1
    assert proxy.last_failure_at is not None


def test_proxy_config_success_rate():
    """성공률 계산"""
    proxy = ProxyConfig(host="proxy1.example.com", port=8080)
    
    # 초기 성공률
    assert proxy.success_rate == 0.0
    
    # 성공 2번
    proxy.record_success()
    proxy.record_success()
    
    # 실패 1번
    proxy.record_failure()
    
    # 성공률: 2/3 = 0.666...
    assert abs(proxy.success_rate - 0.6666) < 0.01


def test_proxy_config_consecutive_failures_reset():
    """연속 실패 초기화"""
    proxy = ProxyConfig(host="proxy1.example.com", port=8080)
    
    # 실패 3번
    proxy.record_failure()
    proxy.record_failure()
    proxy.record_failure()
    
    assert proxy.consecutive_failures == 3
    
    # 성공하면 초기화
    proxy.record_success()
    
    assert proxy.consecutive_failures == 0


# ============================================================================
# Test: ProxyPoolConfig
# ============================================================================

def test_proxy_pool_config_initialization():
    """프록시 풀 설정 초기화"""
    config = ProxyPoolConfig()
    
    assert config.rotation_strategy == RotationStrategy.ROUND_ROBIN
    assert config.health_check_enabled is True
    assert config.max_consecutive_failures == 3
    assert config.failure_cooldown_seconds == 300


def test_proxy_pool_config_custom():
    """커스텀 설정"""
    config = ProxyPoolConfig(
        rotation_strategy=RotationStrategy.RANDOM,
        health_check_enabled=False,
        max_consecutive_failures=5,
        failure_cooldown_seconds=600,
    )
    
    assert config.rotation_strategy == RotationStrategy.RANDOM
    assert config.health_check_enabled is False
    assert config.max_consecutive_failures == 5
    assert config.failure_cooldown_seconds == 600


# ============================================================================
# Test: ProxyPool
# ============================================================================

def test_proxy_pool_add_proxy():
    """프록시 추가"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    
    assert len(pool.proxies) == 2
    assert pool.proxies[0].host == "proxy1.example.com"
    assert pool.proxies[1].host == "proxy2.example.com"


def test_proxy_pool_remove_proxy():
    """프록시 제거"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    
    assert len(pool.proxies) == 2
    
    pool.remove_proxy("proxy1.example.com", 8080)
    
    assert len(pool.proxies) == 1
    assert pool.proxies[0].host == "proxy2.example.com"


def test_proxy_pool_round_robin():
    """Round-robin 회전"""
    config = ProxyPoolConfig(rotation_strategy=RotationStrategy.ROUND_ROBIN)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    pool.add_proxy("proxy3.example.com", 8082)
    
    # 순차 선택
    proxy1 = pool.get_next_proxy()
    assert proxy1.host == "proxy1.example.com"
    
    proxy2 = pool.get_next_proxy()
    assert proxy2.host == "proxy2.example.com"
    
    proxy3 = pool.get_next_proxy()
    assert proxy3.host == "proxy3.example.com"
    
    # 다시 처음으로
    proxy4 = pool.get_next_proxy()
    assert proxy4.host == "proxy1.example.com"


def test_proxy_pool_random():
    """랜덤 선택"""
    config = ProxyPoolConfig(rotation_strategy=RotationStrategy.RANDOM)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    pool.add_proxy("proxy3.example.com", 8082)
    
    # 10번 선택
    selected_hosts = set()
    for _ in range(10):
        proxy = pool.get_next_proxy()
        selected_hosts.add(proxy.host)
    
    # 3개 프록시 중 최소 2개는 선택됨 (확률적)
    assert len(selected_hosts) >= 2


def test_proxy_pool_least_used():
    """사용 빈도 낮은 것 우선"""
    config = ProxyPoolConfig(rotation_strategy=RotationStrategy.LEAST_USED)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    pool.add_proxy("proxy3.example.com", 8082)
    
    # proxy1 사용 3번
    pool.proxies[0].total_requests = 3
    
    # proxy2 사용 1번
    pool.proxies[1].total_requests = 1
    
    # proxy3 사용 5번
    pool.proxies[2].total_requests = 5
    
    # 가장 적게 사용된 proxy2 선택됨
    proxy = pool.get_next_proxy()
    assert proxy.host == "proxy2.example.com"


def test_proxy_pool_mark_success():
    """프록시 성공 기록"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    proxy = pool.proxies[0]
    
    pool.mark_success(proxy)
    
    assert proxy.successful_requests == 1
    assert proxy.consecutive_failures == 0
    assert proxy.is_healthy is True


def test_proxy_pool_mark_failure():
    """프록시 실패 기록"""
    config = ProxyPoolConfig(max_consecutive_failures=3)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    proxy = pool.proxies[0]
    
    # 실패 2번 (아직 블랙리스트 X)
    pool.mark_failure(proxy)
    pool.mark_failure(proxy)
    
    assert proxy.failed_requests == 2
    assert proxy.consecutive_failures == 2
    assert proxy.is_healthy is True
    assert proxy not in pool.blacklist


def test_proxy_pool_blacklist_on_max_failures():
    """최대 연속 실패 시 블랙리스트"""
    config = ProxyPoolConfig(max_consecutive_failures=3)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    proxy = pool.proxies[0]
    
    # 실패 3번 (블랙리스트)
    pool.mark_failure(proxy)
    pool.mark_failure(proxy)
    pool.mark_failure(proxy)
    
    assert proxy.consecutive_failures == 3
    assert proxy.is_healthy is False
    assert proxy in pool.blacklist


def test_proxy_pool_blacklist_recovery():
    """블랙리스트 복구"""
    config = ProxyPoolConfig(
        max_consecutive_failures=2,
        failure_cooldown_seconds=1,  # 1초
    )
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    proxy = pool.proxies[0]
    
    # 블랙리스트 추가
    pool.mark_failure(proxy)
    pool.mark_failure(proxy)
    
    assert proxy in pool.blacklist
    
    # 블랙리스트 시간 조작 (1초 전)
    pool.blacklist[proxy] = datetime.now(KST) - timedelta(seconds=2)
    
    # 사용 가능한 프록시 조회 시 복구
    available = pool._get_available_proxies()
    
    assert proxy not in pool.blacklist
    assert proxy.is_healthy is True
    assert proxy in available


def test_proxy_pool_no_available_proxies():
    """사용 가능한 프록시 없음"""
    config = ProxyPoolConfig(max_consecutive_failures=1)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    proxy = pool.proxies[0]
    
    # 블랙리스트
    pool.mark_failure(proxy)
    
    # 사용 가능한 프록시 없음
    next_proxy = pool.get_next_proxy()
    assert next_proxy is None


def test_proxy_pool_statistics():
    """통계"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    
    proxy1 = pool.proxies[0]
    proxy2 = pool.proxies[1]
    
    # proxy1: 성공 3번
    proxy1.record_success()
    proxy1.record_success()
    proxy1.record_success()
    
    # proxy2: 성공 2번, 실패 1번
    proxy2.record_success()
    proxy2.record_success()
    proxy2.record_failure()
    
    stats = pool.get_statistics()
    
    assert stats["total_proxies"] == 2
    assert stats["healthy_proxies"] == 2
    assert stats["total_requests"] == 6
    assert stats["successful_requests"] == 5
    assert abs(stats["success_rate"] - 5/6) < 0.01


# ============================================================================
# Test: ProxyPool Health Check
# ============================================================================

@pytest.mark.asyncio
async def test_proxy_pool_health_check_single_success():
    """단일 프록시 상태 체크 (성공)"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    proxy = pool.proxies[0]
    
    # Mock aiohttp 응답
    with patch("aiohttp.ClientSession") as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.__aenter__.return_value = mock_response
        
        mock_get = MagicMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.get = mock_get
        
        result = await pool._health_check_single(proxy)
        
        assert result is True
        assert proxy.is_healthy is True
        assert proxy.consecutive_failures == 0


@pytest.mark.asyncio
async def test_proxy_pool_health_check_single_failure():
    """단일 프록시 상태 체크 (실패)"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    proxy = pool.proxies[0]
    
    # Mock aiohttp 응답 (에러)
    with patch("aiohttp.ClientSession") as mock_session:
        mock_session.return_value.__aenter__.side_effect = Exception("Connection error")
        
        result = await pool._health_check_single(proxy)
        
        assert result is False
        assert proxy.is_healthy is False


@pytest.mark.asyncio
async def test_proxy_pool_health_check_all():
    """모든 프록시 상태 체크"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    
    with patch.object(pool, "_health_check_single", new_callable=AsyncMock) as mock_check:
        # proxy1 성공, proxy2 실패
        mock_check.side_effect = [True, False]
        
        await pool.health_check_all()
        
        assert mock_check.call_count == 2


# ============================================================================
# Test: ProxySession
# ============================================================================

@pytest.mark.asyncio
async def test_proxy_session_request_success():
    """프록시 세션 요청 (성공)"""
    config = ProxyPoolConfig(max_retries_per_request=3)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    
    session = ProxySession(pool)
    
    # Mock aiohttp 응답
    with patch("aiohttp.ClientSession") as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.__aenter__.return_value = mock_response
        
        mock_request = MagicMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.request = mock_request
        
        response = await session.request("GET", "https://example.com")
        
        assert response.status == 200
        
        # 성공 기록 확인
        proxy = pool.proxies[0]
        assert proxy.successful_requests == 1


@pytest.mark.asyncio
async def test_proxy_session_request_retry():
    """프록시 세션 요청 (재시도)"""
    config = ProxyPoolConfig(
        max_retries_per_request=3,
        retry_delay=0.01,
    )
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    
    session = ProxySession(pool)
    
    # Mock aiohttp 응답
    with patch("aiohttp.ClientSession") as mock_session:
        # 첫 번째 요청 실패, 두 번째 요청 성공
        mock_response_fail = AsyncMock()
        mock_response_fail.__aenter__.side_effect = Exception("Connection error")
        
        mock_response_success = AsyncMock()
        mock_response_success.status = 200
        mock_response_success.__aenter__.return_value = mock_response_success
        
        mock_request = MagicMock(side_effect=[mock_response_fail, mock_response_success])
        mock_session.return_value.__aenter__.return_value.request = mock_request
        
        response = await session.request("GET", "https://example.com")
        
        assert response.status == 200
        
        # proxy1 실패, proxy2 성공
        assert pool.proxies[0].failed_requests == 1
        assert pool.proxies[1].successful_requests == 1


@pytest.mark.asyncio
async def test_proxy_session_request_all_fail():
    """프록시 세션 요청 (모두 실패)"""
    config = ProxyPoolConfig(
        max_retries_per_request=2,
        retry_delay=0.01,
    )
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    
    session = ProxySession(pool)
    
    # Mock aiohttp 응답 (모두 실패)
    with patch("aiohttp.ClientSession") as mock_session:
        # session.request() returns an async context manager
        mock_response = AsyncMock()
        mock_response.__aenter__ = AsyncMock(side_effect=Exception("Connection error"))
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_inner_session = AsyncMock()
        mock_inner_session.request = MagicMock(return_value=mock_response)

        mock_session.return_value.__aenter__.return_value = mock_inner_session
        
        # 모든 재시도 실패 시 예외 발생
        with pytest.raises(Exception):
            await session.request("GET", "https://example.com")


@pytest.mark.asyncio
async def test_proxy_session_get():
    """ProxySession GET 메서드"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    
    session = ProxySession(pool)
    
    with patch.object(session, "request", new_callable=AsyncMock) as mock_request:
        mock_request.return_value = AsyncMock(status=200)
        
        response = await session.get("https://example.com")
        
        assert response.status == 200
        mock_request.assert_called_once_with("GET", "https://example.com")


@pytest.mark.asyncio
async def test_proxy_session_post():
    """ProxySession POST 메서드"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    
    session = ProxySession(pool)
    
    with patch.object(session, "request", new_callable=AsyncMock) as mock_request:
        mock_request.return_value = AsyncMock(status=200)
        
        response = await session.post("https://example.com", json={"key": "value"})
        
        assert response.status == 200
        mock_request.assert_called_once_with("POST", "https://example.com", json={"key": "value"})


# ============================================================================
# Test: Integration
# ============================================================================

@pytest.mark.asyncio
async def test_realistic_proxy_rotation():
    """실전 프록시 회전"""
    config = ProxyPoolConfig(
        rotation_strategy=RotationStrategy.ROUND_ROBIN,
        max_consecutive_failures=2,
    )
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    pool.add_proxy("proxy3.example.com", 8082)
    
    session = ProxySession(pool)
    
    with patch("aiohttp.ClientSession") as mock_session:
        # proxy1 성공
        # proxy2 실패 2번 (블랙리스트)
        # proxy3 성공
        
        call_count = [0]
        
        def side_effect(*args, **kwargs):
            call_count[0] += 1
            
            # proxy2 실패
            if call_count[0] in [2, 3]:
                mock_response = AsyncMock()
                mock_response.__aenter__.side_effect = Exception("Connection error")
                return mock_response
            
            # 성공
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.__aenter__.return_value = mock_response
            return mock_response
        
        mock_request = MagicMock(side_effect=side_effect)
        mock_session.return_value.__aenter__.return_value.request = mock_request
        
        # 요청 1: proxy1 성공
        response1 = await session.get("https://example.com")
        assert response1.status == 200
        
        # 요청 2: proxy2 실패 -> proxy3도 실패 (call_count 3) -> proxy1 성공
        response2 = await session.get("https://example.com")
        assert response2.status == 200
        
        # round-robin에서 proxy2는 1번, proxy3도 1번 실패
        assert pool.proxies[1].consecutive_failures >= 1


def test_proxy_pool_with_multiple_strategies():
    """여러 회전 전략 테스트"""
    strategies = [
        RotationStrategy.ROUND_ROBIN,
        RotationStrategy.RANDOM,
        RotationStrategy.LEAST_USED,
    ]
    
    for strategy in strategies:
        config = ProxyPoolConfig(rotation_strategy=strategy)
        pool = ProxyPool(config)
        
        pool.add_proxy("proxy1.example.com", 8080)
        pool.add_proxy("proxy2.example.com", 8081)
        
        # 프록시 선택 가능
        proxy = pool.get_next_proxy()
        assert proxy is not None
        assert proxy.host in ["proxy1.example.com", "proxy2.example.com"]


# ============================================================================
# Test: Edge Cases
# ============================================================================

def test_empty_proxy_pool():
    """빈 프록시 풀"""
    config = ProxyPoolConfig()
    pool = ProxyPool(config)
    
    # 프록시 없음
    proxy = pool.get_next_proxy()
    assert proxy is None


def test_proxy_pool_all_blacklisted():
    """모든 프록시 블랙리스트"""
    config = ProxyPoolConfig(max_consecutive_failures=1)
    pool = ProxyPool(config)
    
    pool.add_proxy("proxy1.example.com", 8080)
    pool.add_proxy("proxy2.example.com", 8081)
    
    # 모두 블랙리스트
    for proxy in pool.proxies:
        pool.mark_failure(proxy)
    
    # 사용 가능한 프록시 없음
    next_proxy = pool.get_next_proxy()
    assert next_proxy is None


def test_proxy_config_hash():
    """ProxyConfig 해시"""
    proxy1 = ProxyConfig(host="proxy1.example.com", port=8080)
    proxy2 = ProxyConfig(host="proxy1.example.com", port=8080)
    proxy3 = ProxyConfig(host="proxy2.example.com", port=8080)
    
    # 같은 호스트/포트는 같은 해시
    assert hash(proxy1) == hash(proxy2)
    
    # 다른 호스트는 다른 해시
    assert hash(proxy1) != hash(proxy3)


# ============================================================================
# Test: Factory
# ============================================================================

def test_create_proxy_pool():
    """팩토리 함수"""
    proxies = [
        {"host": "proxy1.example.com", "port": 8080},
        {"host": "proxy2.example.com", "port": 8081, "protocol": "https"},
        {"host": "proxy3.example.com", "port": 8082, "username": "user", "password": "pass"},
    ]
    
    pool = create_proxy_pool(
        proxies=proxies,
        rotation_strategy=RotationStrategy.RANDOM,
        health_check_enabled=False,
        max_consecutive_failures=5,
    )
    
    assert len(pool.proxies) == 3
    assert pool.config.rotation_strategy == RotationStrategy.RANDOM
    assert pool.config.health_check_enabled is False
    assert pool.config.max_consecutive_failures == 5


def test_factory_defaults():
    """팩토리 기본값"""
    proxies = [
        {"host": "proxy1.example.com", "port": 8080},
    ]
    
    pool = create_proxy_pool(proxies=proxies)
    
    assert len(pool.proxies) == 1
    assert pool.config.rotation_strategy == RotationStrategy.ROUND_ROBIN
    assert pool.config.health_check_enabled is True
