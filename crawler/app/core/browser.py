"""
Headless Browser Manager

Playwright-based browser automation for JavaScript-rendered sites.

Features:
- Chrome/Firefox/WebKit support
- Stealth mode (anti-detection)
- Proxy integration
- Screenshot capture
- Network request interception
- Cookie management
- Browser pool for concurrent scraping

Usage:
    async with BrowserManager() as manager:
        # Navigate and extract
        content = await manager.get_page_content(
            url="https://example.com",
            wait_for="networkidle"
        )
        
        # Execute JavaScript
        data = await manager.execute_script(
            url="https://example.com",
            script="return document.title"
        )
        
        # Take screenshot
        await manager.screenshot(
            url="https://example.com",
            path="screenshot.png"
        )
"""

import asyncio
from typing import Optional, List, Dict, Any, Literal
from dataclasses import dataclass
from pathlib import Path
import json

try:
    from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    Browser = Any
    BrowserContext = Any
    Page = Any
    Playwright = Any

from shared.core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class BrowserConfig:
    """Browser configuration"""
    browser_type: Literal["chromium", "firefox", "webkit"] = "chromium"
    headless: bool = True
    viewport: Dict[str, int] = None
    user_agent: Optional[str] = None
    proxy: Optional[Dict[str, str]] = None
    stealth_mode: bool = True
    timeout: int = 30000  # milliseconds
    
    def __post_init__(self):
        if self.viewport is None:
            self.viewport = {"width": 1920, "height": 1080}


class BrowserManager:
    """
    Headless browser manager for JavaScript-rendered content
    """
    
    def __init__(
        self,
        config: Optional[BrowserConfig] = None,
        max_browsers: int = 3,
    ):
        if not PLAYWRIGHT_AVAILABLE:
            logger.error(
                "Playwright not installed. Install with: "
                "pip install playwright && playwright install"
            )
            raise ImportError("Playwright is required for headless browser")
        
        self.config = config or BrowserConfig()
        self.max_browsers = max_browsers
        
        # Playwright instances
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.contexts: List[BrowserContext] = []
    
    async def __aenter__(self):
        await self.start()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def start(self):
        """Initialize browser"""
        if not PLAYWRIGHT_AVAILABLE:
            raise ImportError("Playwright not available")
        
        # Launch Playwright
        self.playwright = await async_playwright().start()
        
        # Select browser type
        if self.config.browser_type == "chromium":
            browser_launcher = self.playwright.chromium
        elif self.config.browser_type == "firefox":
            browser_launcher = self.playwright.firefox
        else:
            browser_launcher = self.playwright.webkit
        
        # Launch browser
        launch_options = {
            "headless": self.config.headless,
        }
        
        # Add proxy if configured
        if self.config.proxy:
            launch_options["proxy"] = self.config.proxy
        
        # Stealth mode args (for Chromium)
        if self.config.stealth_mode and self.config.browser_type == "chromium":
            launch_options["args"] = [
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-web-security",
            ]
        
        self.browser = await browser_launcher.launch(**launch_options)
        
        logger.info(f"Browser launched: {self.config.browser_type} (headless={self.config.headless})")
    
    async def close(self):
        """Close browser and cleanup"""
        # Close all contexts
        for context in self.contexts:
            await context.close()
        
        self.contexts.clear()
        
        # Close browser
        if self.browser:
            await self.browser.close()
            self.browser = None
        
        # Stop Playwright
        if self.playwright:
            await self.playwright.stop()
            self.playwright = None
        
        logger.info("Browser closed")
    
    async def _get_context(self) -> BrowserContext:
        """Get or create browser context"""
        if not self.browser:
            await self.start()
        
        # Create new context
        context_options = {
            "viewport": self.config.viewport,
        }
        
        if self.config.user_agent:
            context_options["user_agent"] = self.config.user_agent
        
        context = await self.browser.new_context(**context_options)
        
        # Stealth mode: inject scripts to hide automation
        if self.config.stealth_mode:
            await context.add_init_script("""
                // Override navigator.webdriver
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
                
                // Override chrome detection
                window.chrome = {
                    runtime: {}
                };
                
                // Override permissions
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                        Promise.resolve({ state: Notification.permission }) :
                        originalQuery(parameters)
                );
            """)
        
        self.contexts.append(context)
        
        return context
    
    async def get_page_content(
        self,
        url: str,
        wait_for: Literal["load", "domcontentloaded", "networkidle"] = "networkidle",
        wait_selector: Optional[str] = None,
        timeout: Optional[int] = None
    ) -> str:
        """
        Get page HTML content after JavaScript execution
        
        Args:
            url: URL to fetch
            wait_for: Wait until this event
            wait_selector: CSS selector to wait for
            timeout: Timeout in milliseconds
        
        Returns:
            Page HTML content
        """
        timeout = timeout or self.config.timeout
        
        context = await self._get_context()
        page = await context.new_page()
        
        try:
            # Navigate to URL
            await page.goto(url, wait_until=wait_for, timeout=timeout)
            
            # Wait for specific selector if provided
            if wait_selector:
                await page.wait_for_selector(wait_selector, timeout=timeout)
            
            # Get page content
            content = await page.content()
            
            logger.info(f"Fetched {len(content)} bytes from {url}")
            
            return content
        
        finally:
            await page.close()
    
    async def execute_script(
        self,
        url: str,
        script: str,
        wait_for: str = "networkidle",
        timeout: Optional[int] = None
    ) -> Any:
        """
        Execute JavaScript on page and return result
        
        Args:
            url: URL to navigate to
            script: JavaScript code to execute
            wait_for: Wait until this event
            timeout: Timeout in milliseconds
        
        Returns:
            Script execution result
        """
        timeout = timeout or self.config.timeout
        
        context = await self._get_context()
        page = await context.new_page()
        
        try:
            # Navigate
            await page.goto(url, wait_until=wait_for, timeout=timeout)
            
            # Execute script
            result = await page.evaluate(script)
            
            logger.info(f"Executed script on {url}")
            
            return result
        
        finally:
            await page.close()
    
    async def screenshot(
        self,
        url: str,
        path: str,
        full_page: bool = False,
        wait_for: str = "networkidle",
        timeout: Optional[int] = None
    ) -> bytes:
        """
        Take screenshot of page
        
        Args:
            url: URL to screenshot
            path: File path to save screenshot
            full_page: Capture full scrollable page
            wait_for: Wait until this event
            timeout: Timeout in milliseconds
        
        Returns:
            Screenshot bytes
        """
        timeout = timeout or self.config.timeout
        
        context = await self._get_context()
        page = await context.new_page()
        
        try:
            # Navigate
            await page.goto(url, wait_until=wait_for, timeout=timeout)
            
            # Take screenshot
            screenshot_bytes = await page.screenshot(
                path=path,
                full_page=full_page
            )
            
            logger.info(f"Screenshot saved to {path}")
            
            return screenshot_bytes
        
        finally:
            await page.close()
    
    async def extract_data(
        self,
        url: str,
        selectors: Dict[str, str],
        wait_for: str = "networkidle",
        timeout: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Extract data using CSS selectors
        
        Args:
            url: URL to extract from
            selectors: Dictionary of {key: css_selector}
            wait_for: Wait until this event
            timeout: Timeout in milliseconds
        
        Returns:
            Extracted data dictionary
        """
        timeout = timeout or self.config.timeout
        
        context = await self._get_context()
        page = await context.new_page()
        
        try:
            # Navigate
            await page.goto(url, wait_until=wait_for, timeout=timeout)
            
            # Extract data
            data = {}
            
            for key, selector in selectors.items():
                try:
                    element = await page.query_selector(selector)
                    
                    if element:
                        # Get text content
                        text = await element.text_content()
                        data[key] = text.strip() if text else None
                    else:
                        data[key] = None
                
                except Exception as e:
                    logger.warning(f"Failed to extract {key} with selector {selector}: {e}")
                    data[key] = None
            
            logger.info(f"Extracted {len(data)} fields from {url}")
            
            return data
        
        finally:
            await page.close()
    
    async def wait_and_click(
        self,
        url: str,
        selector: str,
        wait_for: str = "networkidle",
        timeout: Optional[int] = None
    ) -> str:
        """
        Navigate, wait for element, click it, and return resulting page content
        
        Args:
            url: URL to navigate to
            selector: CSS selector to click
            wait_for: Wait until this event
            timeout: Timeout in milliseconds
        
        Returns:
            Page content after click
        """
        timeout = timeout or self.config.timeout
        
        context = await self._get_context()
        page = await context.new_page()
        
        try:
            # Navigate
            await page.goto(url, wait_until=wait_for, timeout=timeout)
            
            # Wait for element and click
            await page.click(selector, timeout=timeout)
            
            # Wait for navigation
            await page.wait_for_load_state(wait_for)
            
            # Get content
            content = await page.content()
            
            logger.info(f"Clicked {selector} on {url}")
            
            return content
        
        finally:
            await page.close()
    
    async def intercept_requests(
        self,
        url: str,
        resource_types: Optional[List[str]] = None,
        wait_for: str = "networkidle",
        timeout: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Intercept and log network requests
        
        Args:
            url: URL to navigate to
            resource_types: Filter by resource types (xhr, fetch, etc.)
            wait_for: Wait until this event
            timeout: Timeout in milliseconds
        
        Returns:
            List of intercepted requests
        """
        timeout = timeout or self.config.timeout
        requests = []
        
        context = await self._get_context()
        page = await context.new_page()
        
        # Request handler
        async def handle_request(request):
            if not resource_types or request.resource_type in resource_types:
                requests.append({
                    "url": request.url,
                    "method": request.method,
                    "resource_type": request.resource_type,
                    "headers": request.headers,
                })
        
        # Response handler
        async def handle_response(response):
            if not resource_types or response.request.resource_type in resource_types:
                # Find corresponding request
                for req in requests:
                    if req["url"] == response.url:
                        req["status"] = response.status
                        req["response_headers"] = response.headers
                        break
        
        try:
            # Attach handlers
            page.on("request", handle_request)
            page.on("response", handle_response)
            
            # Navigate
            await page.goto(url, wait_until=wait_for, timeout=timeout)
            
            logger.info(f"Intercepted {len(requests)} requests from {url}")
            
            return requests
        
        finally:
            await page.close()
    
    async def get_cookies(
        self,
        url: str
    ) -> List[Dict[str, Any]]:
        """
        Get cookies after visiting URL
        
        Args:
            url: URL to visit
        
        Returns:
            List of cookies
        """
        context = await self._get_context()
        page = await context.new_page()
        
        try:
            await page.goto(url)
            cookies = await context.cookies()
            
            logger.info(f"Retrieved {len(cookies)} cookies from {url}")
            
            return cookies
        
        finally:
            await page.close()
    
    async def set_cookies(
        self,
        cookies: List[Dict[str, Any]]
    ):
        """
        Set cookies for browser context
        
        Args:
            cookies: List of cookie dictionaries
        """
        context = await self._get_context()
        await context.add_cookies(cookies)
        
        logger.info(f"Set {len(cookies)} cookies")


# Convenience functions
async def fetch_js_content(url: str, wait_for: str = "networkidle") -> str:
    """Quick fetch of JavaScript-rendered content"""
    async with BrowserManager() as manager:
        return await manager.get_page_content(url, wait_for=wait_for)


async def execute_js(url: str, script: str) -> Any:
    """Quick JavaScript execution"""
    async with BrowserManager() as manager:
        return await manager.execute_script(url, script)
