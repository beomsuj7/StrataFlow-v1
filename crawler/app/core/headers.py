"""
Dynamic User-Agent Header Manager

Rotates User-Agent strings to avoid detection and blocking.

Features:
- Realistic browser User-Agents
- Device type selection (Desktop/Mobile/Tablet)
- Browser distribution (Chrome/Firefox/Safari/Edge)
- Operating system variation
- Random selection with weights
- Custom User-Agent lists

Usage:
    ua_manager = UserAgentManager()
    headers = ua_manager.get_headers(device="desktop", browser="chrome")
    
    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.get(url) as response:
            ...
"""

import random
from typing import Dict, List, Optional, Literal
from enum import Enum
from dataclasses import dataclass
from shared.core.logger import get_logger

logger = get_logger(__name__)


class DeviceType(str, Enum):
    """Device types"""
    DESKTOP = "desktop"
    MOBILE = "mobile"
    TABLET = "tablet"


class BrowserType(str, Enum):
    """Browser types"""
    CHROME = "chrome"
    FIREFOX = "firefox"
    SAFARI = "safari"
    EDGE = "edge"
    OPERA = "opera"


@dataclass
class UserAgentPool:
    """User-Agent pool with realistic distributions"""
    
    # Desktop User-Agents (Chrome, Firefox, Safari, Edge)
    desktop_chrome: List[str] = None
    desktop_firefox: List[str] = None
    desktop_safari: List[str] = None
    desktop_edge: List[str] = None
    
    # Mobile User-Agents (iOS, Android)
    mobile_chrome: List[str] = None
    mobile_safari: List[str] = None
    mobile_samsung: List[str] = None
    
    # Tablet User-Agents
    tablet_safari: List[str] = None
    tablet_chrome: List[str] = None
    
    def __post_init__(self):
        """Initialize default User-Agent pools"""
        if self.desktop_chrome is None:
            self.desktop_chrome = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            ]
        
        if self.desktop_firefox is None:
            self.desktop_firefox = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.1; rv:121.0) Gecko/20100101 Firefox/121.0",
                "Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0",
            ]
        
        if self.desktop_safari is None:
            self.desktop_safari = [
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
            ]
        
        if self.desktop_edge is None:
            self.desktop_edge = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
            ]
        
        if self.mobile_chrome is None:
            self.mobile_chrome = [
                "Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
                "Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            ]
        
        if self.mobile_safari is None:
            self.mobile_safari = [
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Mobile/15E148 Safari/604.1",
                "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            ]
        
        if self.mobile_samsung is None:
            self.mobile_samsung = [
                "Mozilla/5.0 (Linux; Android 13; SAMSUNG SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/23.0 Chrome/115.0.0.0 Mobile Safari/537.36",
            ]
        
        if self.tablet_safari is None:
            self.tablet_safari = [
                "Mozilla/5.0 (iPad; CPU OS 17_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Mobile/15E148 Safari/604.1",
            ]
        
        if self.tablet_chrome is None:
            self.tablet_chrome = [
                "Mozilla/5.0 (Linux; Android 12; SM-X906C) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            ]


class UserAgentManager:
    """
    Manages User-Agent rotation with realistic distribution
    """
    
    def __init__(
        self,
        ua_pool: Optional[UserAgentPool] = None,
        custom_ua_list: Optional[List[str]] = None,
    ):
        """
        Initialize User-Agent manager
        
        Args:
            ua_pool: Custom UserAgentPool (uses defaults if None)
            custom_ua_list: Custom User-Agent list (overrides ua_pool if provided)
        """
        self.ua_pool = ua_pool or UserAgentPool()
        self.custom_ua_list = custom_ua_list
        
        # Browser distribution weights (Chrome dominates market share)
        self.browser_weights = {
            BrowserType.CHROME: 0.65,
            BrowserType.FIREFOX: 0.15,
            BrowserType.SAFARI: 0.12,
            BrowserType.EDGE: 0.08,
        }
    
    def get_user_agent(
        self,
        device: Optional[DeviceType] = None,
        browser: Optional[BrowserType] = None,
    ) -> str:
        """
        Get a random User-Agent string
        
        Args:
            device: Target device type (random if None)
            browser: Target browser type (weighted random if None)
        
        Returns:
            User-Agent string
        """
        # Use custom list if provided
        if self.custom_ua_list:
            return random.choice(self.custom_ua_list)
        
        # Select device type
        if device is None:
            device = random.choices(
                [DeviceType.DESKTOP, DeviceType.MOBILE, DeviceType.TABLET],
                weights=[0.70, 0.25, 0.05],  # Desktop is most common
            )[0]
        
        # Select browser type
        if browser is None:
            browsers = list(self.browser_weights.keys())
            weights = list(self.browser_weights.values())
            browser = random.choices(browsers, weights=weights)[0]
        
        # Get User-Agent from pool
        ua_list = self._get_ua_list(device, browser)
        
        if not ua_list:
            logger.warning(f"No User-Agents found for {device}/{browser}, using default")
            return self._get_default_ua()
        
        return random.choice(ua_list)
    
    def _get_ua_list(
        self,
        device: DeviceType,
        browser: BrowserType,
    ) -> List[str]:
        """Get User-Agent list for device/browser combination"""
        
        if device == DeviceType.DESKTOP:
            if browser == BrowserType.CHROME:
                return self.ua_pool.desktop_chrome
            elif browser == BrowserType.FIREFOX:
                return self.ua_pool.desktop_firefox
            elif browser == BrowserType.SAFARI:
                return self.ua_pool.desktop_safari
            elif browser == BrowserType.EDGE:
                return self.ua_pool.desktop_edge
        
        elif device == DeviceType.MOBILE:
            if browser == BrowserType.CHROME:
                return self.ua_pool.mobile_chrome
            elif browser == BrowserType.SAFARI:
                return self.ua_pool.mobile_safari
        
        elif device == DeviceType.TABLET:
            if browser == BrowserType.CHROME:
                return self.ua_pool.tablet_chrome
            elif browser == BrowserType.SAFARI:
                return self.ua_pool.tablet_safari
        
        return []
    
    def _get_default_ua(self) -> str:
        """Fallback User-Agent"""
        return "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    
    def get_headers(
        self,
        device: Optional[DeviceType] = None,
        browser: Optional[BrowserType] = None,
        accept_language: str = "en-US,en;q=0.9,ko;q=0.8",
        referer: Optional[str] = None,
    ) -> Dict[str, str]:
        """
        Get complete HTTP headers with User-Agent
        
        Args:
            device: Device type
            browser: Browser type
            accept_language: Accept-Language header
            referer: Referer header (optional)
        
        Returns:
            Dictionary of HTTP headers
        """
        headers = {
            "User-Agent": self.get_user_agent(device, browser),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": accept_language,
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Cache-Control": "max-age=0",
        }
        
        if referer:
            headers["Referer"] = referer
        
        # Mobile-specific headers
        if device == DeviceType.MOBILE:
            headers["Sec-CH-UA-Mobile"] = "?1"
        
        return headers
    
    def get_weighted_browser(self) -> BrowserType:
        """
        Get random browser type based on market share weights
        
        Returns:
            BrowserType
        """
        browsers = list(self.browser_weights.keys())
        weights = list(self.browser_weights.values())
        return random.choices(browsers, weights=weights)[0]


# Pre-configured instances for common scenarios
desktop_ua_manager = UserAgentManager()
mobile_ua_manager = UserAgentManager()


def get_random_headers(
    device: Literal["desktop", "mobile", "tablet"] = "desktop",
    referer: Optional[str] = None,
) -> Dict[str, str]:
    """
    Quick function to get random headers
    
    Args:
        device: Device type
        referer: Optional referer URL
    
    Returns:
        Dictionary of HTTP headers
    """
    ua_manager = UserAgentManager()
    device_type = DeviceType(device)
    return ua_manager.get_headers(device=device_type, referer=referer)
