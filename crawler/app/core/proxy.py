"""
Proxy Rotation Manager

Rotates proxy IPs to avoid rate limiting and IP blocks when crawling.

Features:
- Multiple proxy providers (ScraperAPI, Bright Data, ProxyMesh, etc.)
- Automatic proxy rotation
- Health checking and blacklisting
- Session persistence
- Fallback to direct connection

Usage:
    proxy_manager = ProxyManager(provider="scraperapi", api_key="...")
    
    async with aiohttp.ClientSession() as session:
        proxy_url = await proxy_manager.get_proxy()
        async with session.get(url, proxy=proxy_url) as response:
            ...
"""

import asyncio
import random
from typing import Optional, List, Dict, Any
from enum import Enum
from dataclasses import dataclass
from datetime import datetime, timedelta
from redis.asyncio import Redis
from shared.core.logger import get_logger

logger = get_logger(__name__)


class ProxyProvider(str, Enum):
    """Supported proxy providers"""
    SCRAPERAPI = "scraperapi"
    BRIGHTDATA = "brightdata"
    PROXYMESH = "proxymesh"
    SMARTPROXY = "smartproxy"
    ROTATING_PROXIES = "rotating"  # Custom rotating proxy list
    DIRECT = "direct"  # No proxy


@dataclass
class ProxyConfig:
    """Proxy configuration"""
    provider: ProxyProvider
    api_key: Optional[str] = None
    proxy_list: Optional[List[str]] = None  # For ROTATING_PROXIES
    
    # Health check settings
    health_check_interval: int = 300  # 5 minutes
    max_failures: int = 3
    failure_timeout: int = 600  # 10 minutes
    
    # Rate limiting
    requests_per_proxy: int = 100
    reset_interval: int = 3600  # 1 hour


class ProxyManager:
    """
    Manages proxy rotation and health checking
    """
    
    def __init__(
        self,
        redis: Redis,
        config: ProxyConfig,
    ):
        self.redis = redis
        self.config = config
        
        # Proxy health tracking
        self.proxy_failures: Dict[str, int] = {}
        self.proxy_blacklist: set = set()
        self.proxy_usage_count: Dict[str, int] = {}
        
        # Initialize proxy pool
        self.proxy_pool: List[str] = []
        self._initialize_proxy_pool()
    
    def _initialize_proxy_pool(self):
        """Initialize proxy pool based on provider"""
        if self.config.provider == ProxyProvider.ROTATING_PROXIES:
            if not self.config.proxy_list:
                raise ValueError("proxy_list required for ROTATING_PROXIES provider")
            self.proxy_pool = self.config.proxy_list
        
        elif self.config.provider in [
            ProxyProvider.SCRAPERAPI,
            ProxyProvider.BRIGHTDATA,
            ProxyProvider.PROXYMESH,
            ProxyProvider.SMARTPROXY,
        ]:
            # API-based proxies use single endpoint
            self.proxy_pool = [self._build_api_proxy_url()]
        
        logger.info(f"Initialized proxy pool with {len(self.proxy_pool)} proxies")
    
    def _build_api_proxy_url(self) -> str:
        """Build proxy URL for API-based providers"""
        if self.config.provider == ProxyProvider.SCRAPERAPI:
            return f"http://scraperapi:{self.config.api_key}@proxy-server.scraperapi.com:8001"
        
        elif self.config.provider == ProxyProvider.BRIGHTDATA:
            return f"http://brd-customer-{self.config.api_key}:@brd.superproxy.io:22225"
        
        elif self.config.provider == ProxyProvider.PROXYMESH:
            return f"http://{self.config.api_key}:@proxy.proxymesh.com:31280"
        
        elif self.config.provider == ProxyProvider.SMARTPROXY:
            return f"http://user-{self.config.api_key}:@gate.smartproxy.com:7000"
        
        return ""
    
    async def get_proxy(self, url: Optional[str] = None) -> Optional[str]:
        """
        Get next available proxy
        
        Args:
            url: Optional target URL (for provider-specific handling)
        
        Returns:
            Proxy URL or None for direct connection
        """
        if self.config.provider == ProxyProvider.DIRECT:
            return None
        
        # Get healthy proxies
        available_proxies = [
            proxy for proxy in self.proxy_pool
            if proxy not in self.proxy_blacklist
        ]
        
        if not available_proxies:
            logger.warning("No healthy proxies available, using direct connection")
            return None
        
        # Select proxy with least usage
        if self.config.provider == ProxyProvider.ROTATING_PROXIES:
            proxy = min(
                available_proxies,
                key=lambda p: self.proxy_usage_count.get(p, 0)
            )
        else:
            # API-based proxies handle rotation internally
            proxy = available_proxies[0]
        
        # Check usage limit
        if self.proxy_usage_count.get(proxy, 0) >= self.config.requests_per_proxy:
            logger.warning(f"Proxy {proxy} reached usage limit, resetting counter")
            self.proxy_usage_count[proxy] = 0
        
        # Increment usage
        self.proxy_usage_count[proxy] = self.proxy_usage_count.get(proxy, 0) + 1
        
        return proxy
    
    async def report_success(self, proxy: str):
        """
        Report successful proxy usage
        
        Args:
            proxy: Proxy URL that succeeded
        """
        # Reset failure count
        if proxy in self.proxy_failures:
            del self.proxy_failures[proxy]
        
        # Remove from blacklist if present
        if proxy in self.proxy_blacklist:
            self.proxy_blacklist.remove(proxy)
            logger.info(f"Proxy {proxy} restored to healthy pool")
    
    async def report_failure(self, proxy: str, error: str):
        """
        Report proxy failure
        
        Args:
            proxy: Proxy URL that failed
            error: Error message
        """
        # Increment failure count
        self.proxy_failures[proxy] = self.proxy_failures.get(proxy, 0) + 1
        
        logger.warning(f"Proxy {proxy} failed: {error} (failures: {self.proxy_failures[proxy]})")
        
        # Blacklist if max failures exceeded
        if self.proxy_failures[proxy] >= self.config.max_failures:
            self.proxy_blacklist.add(proxy)
            logger.error(f"Proxy {proxy} blacklisted after {self.proxy_failures[proxy]} failures")
            
            # Store blacklist in Redis with TTL
            await self.redis.sadd("proxy:blacklist", proxy)
            await self.redis.expire("proxy:blacklist", self.config.failure_timeout)
    
    async def health_check(self, test_url: str = "https://httpbin.org/ip"):
        """
        Perform health check on all proxies
        
        Args:
            test_url: URL to test proxy connectivity
        """
        logger.info("Starting proxy health check...")
        
        import aiohttp
        
        for proxy in self.proxy_pool:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        test_url,
                        proxy=proxy,
                        timeout=aiohttp.ClientTimeout(total=10)
                    ) as response:
                        if response.status == 200:
                            await self.report_success(proxy)
                        else:
                            await self.report_failure(proxy, f"Status {response.status}")
            
            except Exception as e:
                await self.report_failure(proxy, str(e))
        
        logger.info(f"Health check complete. Healthy: {len(self.proxy_pool) - len(self.proxy_blacklist)}")
    
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get proxy usage statistics
        
        Returns:
            Dictionary with proxy stats
        """
        return {
            "total_proxies": len(self.proxy_pool),
            "healthy_proxies": len(self.proxy_pool) - len(self.proxy_blacklist),
            "blacklisted_proxies": len(self.proxy_blacklist),
            "usage_counts": self.proxy_usage_count,
            "failure_counts": self.proxy_failures,
        }


async def health_check_worker(proxy_manager: ProxyManager, interval: int = 300):
    """
    Background worker for periodic proxy health checking
    
    Args:
        proxy_manager: ProxyManager instance
        interval: Check interval in seconds
    """
    logger.info("Proxy health check worker started")
    
    while True:
        try:
            await proxy_manager.health_check()
        except Exception as e:
            logger.error(f"Health check error: {e}")
        
        await asyncio.sleep(interval)
