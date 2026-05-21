"""
Proxy Manager

?록??? 관???동 ?전

기능:
- ?록???버 ? 관?
- ?동 ?전 (Round-robin, Random)
- ?록???태 체크
- ?패 ???동 ?환
- 블랙리스??관?
"""

import asyncio
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from enum import Enum
from shared.core.timezone import KST

try:
    import aiohttp
except ImportError:
    aiohttp = None

from shared.core.logger import get_logger

logger = get_logger(__name__)


class ProxyProtocol(Enum):
    """(docstring)"""
    HTTP = "http"
    HTTPS = "https"
    SOCKS4 = "socks4"
    SOCKS5 = "socks5"


class RotationStrategy(Enum):
    """(docstring)"""
    ROUND_ROBIN = "round_robin"  # ?차 ?전
    RANDOM = "random"  # ?덤 ?택
    LEAST_USED = "least_used"  # ?용 빈도 ??? ??선


@dataclass
class ProxyConfig:
    """(docstring)"""
    host: str
    port: int
    protocol: ProxyProtocol = ProxyProtocol.HTTP
    username: Optional[str] = None
    password: Optional[str] = None
    
    # ?계
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    last_used_at: Optional[datetime] = None
    last_failure_at: Optional[datetime] = None
    
    # ?태
    is_healthy: bool = True
    consecutive_failures: int = 0
    
    def get_proxy_url(self) -> str:
        """(docstring)"""
        if self.username and self.password:
            return f"{self.protocol.value}://{self.username}:{self.password}@{self.host}:{self.port}"
        return f"{self.protocol.value}://{self.host}:{self.port}"
    
    def record_success(self):
        """(docstring)"""
        self.total_requests += 1
        self.successful_requests += 1
        self.last_used_at = datetime.now(KST)
        self.consecutive_failures = 0
        self.is_healthy = True
    
    def record_failure(self):
        """(docstring)"""
        self.total_requests += 1
        self.failed_requests += 1
        self.last_used_at = datetime.now(KST)
        self.last_failure_at = datetime.now(KST)
        self.consecutive_failures += 1
    
    @property
    def success_rate(self) -> float:
        """(docstring)"""
        if self.total_requests == 0:
            return 0.0
        return self.successful_requests / self.total_requests
    
    def __hash__(self):
        return hash((self.host, self.port))


@dataclass
class ProxyPoolConfig:
    """(docstring)"""
    # ?전 ?략
    rotation_strategy: RotationStrategy = RotationStrategy.ROUND_ROBIN
    
    # ?태 체크
    health_check_enabled: bool = True
    health_check_url: str = "https://httpbin.org/ip"
    health_check_interval: int = 300  # 5?
    health_check_timeout: int = 10
    
    # ?패 처리
    max_consecutive_failures: int = 3
    failure_cooldown_seconds: int = 300  # 5?
    
    # ?시??
    max_retries_per_request: int = 3
    retry_delay: float = 1.0


class ProxyPool:
    """(docstring)"""
    
    def __init__(self, config: ProxyPoolConfig):
        """
        Args:
            config: ?정
        """
        if aiohttp is None:
            raise ImportError(
                "aiohttp required. Install with: pip install aiohttp"
            )
        
        self.config = config
        
        # ?록??목록
        self.proxies: List[ProxyConfig] = []
        
        # 블랙리스??(?시?으??용 불?)
        self.blacklist: Dict[ProxyConfig, datetime] = {}
        
        # ?전 ?덱??(Round-robin??
        self.current_index = 0
        
        # ?태 체크 ?스??
        self.health_check_task: Optional[asyncio.Task] = None
        
        # ?계
        self.total_proxy_switches = 0
    
    def add_proxy(
        self,
        host: str,
        port: int,
        protocol: ProxyProtocol = ProxyProtocol.HTTP,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        """
        ?록??추?
        
        Args:
            host: ?스??
            port: ?트
            protocol: ?로?콜
            username: ?용?명
            password: 비?번호
        """
        proxy = ProxyConfig(
            host=host,
            port=port,
            protocol=protocol,
            username=username,
            password=password,
        )
        
        self.proxies.append(proxy)
        
        logger.info(f"Proxy added: {proxy.get_proxy_url()}")
    
    def remove_proxy(self, host: str, port: int):
        """
        ?록???거
        
        Args:
            host: ?스??
            port: ?트
        """
        self.proxies = [
            p for p in self.proxies
            if not (p.host == host and p.port == port)
        ]
        
        logger.info(f"Proxy removed: {host}:{port}")
    
    def get_next_proxy(self) -> Optional[ProxyConfig]:
        """
        ?음 ?록???택
        
        Returns:
            ?록???정
        """
        available_proxies = self._get_available_proxies()
        
        if not available_proxies:
            logger.warning("No available proxies")
            return None
        
        # ?전 ?략???라 ?택
        if self.config.rotation_strategy == RotationStrategy.ROUND_ROBIN:
            proxy = self._round_robin_select(available_proxies)
        
        elif self.config.rotation_strategy == RotationStrategy.RANDOM:
            proxy = random.choice(available_proxies)
        
        elif self.config.rotation_strategy == RotationStrategy.LEAST_USED:
            proxy = min(available_proxies, key=lambda p: p.total_requests)
        
        else:
            proxy = available_proxies[0]
        
        self.total_proxy_switches += 1
        
        return proxy
    
    def _get_available_proxies(self) -> List[ProxyConfig]:
        """(docstring)"""
        now = datetime.now(KST)
        
        # 블랙리스?에??복구 가?한 ?록???인
        expired_blacklist = []
        for proxy, blacklist_time in self.blacklist.items():
            if now - blacklist_time > timedelta(seconds=self.config.failure_cooldown_seconds):
                expired_blacklist.append(proxy)
                proxy.consecutive_failures = 0
                proxy.is_healthy = True
        
        for proxy in expired_blacklist:
            del self.blacklist[proxy]
            logger.info(f"Proxy recovered from blacklist: {proxy.host}:{proxy.port}")
        
        # ?용 가?한 ?록???터?
        available = [
            p for p in self.proxies
            if p.is_healthy and p not in self.blacklist
        ]
        
        return available
    
    def _round_robin_select(self, proxies: List[ProxyConfig]) -> ProxyConfig:
        """(docstring)"""
        if not proxies:
            raise ValueError("No proxies available")
        
        proxy = proxies[self.current_index % len(proxies)]
        self.current_index = (self.current_index + 1) % len(proxies)
        
        return proxy
    
    def mark_success(self, proxy: ProxyConfig):
        """
        ?록???공 기록
        
        Args:
            proxy: ?록??
        """
        proxy.record_success()
        
        logger.debug(
            f"Proxy success: {proxy.host}:{proxy.port} "
            f"(rate: {proxy.success_rate:.2%})"
        )
    
    def mark_failure(self, proxy: ProxyConfig):
        """
        ?록???패 기록
        
        Args:
            proxy: ?록??
        """
        proxy.record_failure()
        
        logger.warning(
            f"Proxy failure: {proxy.host}:{proxy.port} "
            f"(consecutive: {proxy.consecutive_failures})"
        )
        
        # ?속 ?패 ??블랙리스??추?
        if proxy.consecutive_failures >= self.config.max_consecutive_failures:
            proxy.is_healthy = False
            self.blacklist[proxy] = datetime.now(KST)
            
            logger.error(f"Proxy blacklisted: {proxy.host}:{proxy.port}")
    
    async def health_check_all(self):
        """(docstring)"""
        if not self.config.health_check_enabled:
            return
        
        logger.info("Starting proxy health check")
        
        tasks = [
            self._health_check_single(proxy)
            for proxy in self.proxies
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        healthy_count = sum(1 for r in results if r is True)
        
        logger.info(
            f"Health check completed: {healthy_count}/{len(self.proxies)} healthy"
        )
    
    async def _health_check_single(self, proxy: ProxyConfig) -> bool:
        """(docstring)"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    self.config.health_check_url,
                    proxy=proxy.get_proxy_url(),
                    timeout=aiohttp.ClientTimeout(total=self.config.health_check_timeout),
                ) as response:
                    if response.status == 200:
                        proxy.is_healthy = True
                        proxy.consecutive_failures = 0
                        
                        # 블랙리스?에???거
                        if proxy in self.blacklist:
                            del self.blacklist[proxy]
                        
                        logger.debug(f"Proxy healthy: {proxy.host}:{proxy.port}")
                        
                        return True
                    else:
                        proxy.is_healthy = False
                        logger.warning(
                            f"Proxy unhealthy: {proxy.host}:{proxy.port} "
                            f"(status: {response.status})"
                        )
                        return False
        
        except Exception as e:
            proxy.is_healthy = False
            logger.warning(f"Health check failed for {proxy.host}:{proxy.port}: {e}")
            return False
    
    async def start_health_check_loop(self):
        """(docstring)"""
        if not self.config.health_check_enabled:
            return
        
        logger.info("Starting health check loop")
        
        while True:
            try:
                await self.health_check_all()
                await asyncio.sleep(self.config.health_check_interval)
            
            except asyncio.CancelledError:
                logger.info("Health check loop cancelled")
                break
            
            except Exception as e:
                logger.error(f"Health check loop error: {e}")
                await asyncio.sleep(60)
    
    def start_health_check(self):
        """(docstring)"""
        if self.health_check_task is None or self.health_check_task.done():
            self.health_check_task = asyncio.create_task(self.start_health_check_loop())
    
    def stop_health_check(self):
        """(docstring)"""
        if self.health_check_task and not self.health_check_task.done():
            self.health_check_task.cancel()
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        total_proxies = len(self.proxies)
        healthy_proxies = sum(1 for p in self.proxies if p.is_healthy)
        blacklisted_proxies = len(self.blacklist)
        
        total_requests = sum(p.total_requests for p in self.proxies)
        successful_requests = sum(p.successful_requests for p in self.proxies)
        
        return {
            "total_proxies": total_proxies,
            "healthy_proxies": healthy_proxies,
            "blacklisted_proxies": blacklisted_proxies,
            "total_requests": total_requests,
            "successful_requests": successful_requests,
            "success_rate": successful_requests / total_requests if total_requests > 0 else 0.0,
            "total_proxy_switches": self.total_proxy_switches,
        }


class ProxySession:
    """(docstring)"""
    
    def __init__(self, proxy_pool: ProxyPool):
        """
        Args:
            proxy_pool: ?록???
        """
        self.proxy_pool = proxy_pool
    
    async def request(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> aiohttp.ClientResponse:
        """
        ?록?? ?한 HTTP ?청
        
        Args:
            method: HTTP 메서??
            url: URL
            **kwargs: aiohttp ?션 ?라미터
        
        Returns:
            ?답
        """
        last_error = None
        
        for attempt in range(self.proxy_pool.config.max_retries_per_request):
            proxy = self.proxy_pool.get_next_proxy()
            
            if proxy is None:
                logger.error("No available proxy for request")
                if last_error:
                    raise last_error
                raise RuntimeError("No available proxy")
            
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.request(
                        method=method,
                        url=url,
                        proxy=proxy.get_proxy_url(),
                        **kwargs,
                    ) as response:
                        # ?공
                        self.proxy_pool.mark_success(proxy)
                        return response
            
            except Exception as e:
                last_error = e
                self.proxy_pool.mark_failure(proxy)
                
                logger.warning(
                    f"Request failed via {proxy.host}:{proxy.port} "
                    f"(attempt {attempt + 1}/{self.proxy_pool.config.max_retries_per_request}): {e}"
                )
                
                if attempt < self.proxy_pool.config.max_retries_per_request - 1:
                    await asyncio.sleep(self.proxy_pool.config.retry_delay)
        
        # 모든 ?시???패
        if last_error:
            raise last_error
        raise RuntimeError("All proxy requests failed")
    
    async def get(self, url: str, **kwargs) -> aiohttp.ClientResponse:
        """(docstring)"""
        return await self.request("GET", url, **kwargs)
    
    async def post(self, url: str, **kwargs) -> aiohttp.ClientResponse:
        """(docstring)"""
        return await self.request("POST", url, **kwargs)


def create_proxy_pool(
    proxies: List[Dict[str, Any]],
    rotation_strategy: RotationStrategy = RotationStrategy.ROUND_ROBIN,
    health_check_enabled: bool = True,
    max_consecutive_failures: int = 3,
) -> ProxyPool:
    """
    ?록??? ?성 (?토??수)
    
    Args:
        proxies: ?록??목록 [{"host": "...", "port": 8080, ...}, ...]
        rotation_strategy: ?전 ?략
        health_check_enabled: ?태 체크 ?성??
        max_consecutive_failures: 최? ?속 ?패 ?수
    
    Returns:
        ProxyPool
    """
    config = ProxyPoolConfig(
        rotation_strategy=rotation_strategy,
        health_check_enabled=health_check_enabled,
        max_consecutive_failures=max_consecutive_failures,
    )
    
    pool = ProxyPool(config)
    
    for proxy_dict in proxies:
        pool.add_proxy(
            host=proxy_dict["host"],
            port=proxy_dict["port"],
            protocol=ProxyProtocol(proxy_dict.get("protocol", "http")),
            username=proxy_dict.get("username"),
            password=proxy_dict.get("password"),
        )
    
    return pool
