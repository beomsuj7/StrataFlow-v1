"""
Dynamic Web Page Crawler with Playwright
Handles JavaScript-rendered pages that require browser execution
"""
import asyncio
from typing import Optional, Dict, List, Any
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from shared.core.logger import get_logger
from shared.core.config import settings
from shared.core.timezone import KST

logger = get_logger(__name__)


class DynamicCrawler:
    """
    Headless browser crawler using Playwright
    
    Use for:
    - JavaScript-rendered pages
    - SPA (Single Page Applications)
    - Pages requiring user interaction
    - Dynamic content loading
    
    Features:
    - Headless Chromium browser
    - JavaScript execution support
    - Screenshot capture for debugging
    - Network request interception
    - Cookie management
    """
    
    def __init__(
        self,
        headless: bool = True,
        timeout: int = 30000,
        user_agent: Optional[str] = None,
        viewport: Optional[Dict[str, int]] = None
    ):
        """
        Initialize dynamic crawler
        
        Args:
            headless: Run browser in headless mode
            timeout: Default timeout in milliseconds
            user_agent: Custom user agent string
            viewport: Browser viewport size {"width": 1920, "height": 1080}
        """
        self.headless = headless
        self.timeout = timeout
        self.user_agent = user_agent or self._get_default_user_agent()
        self.viewport = viewport or {"width": 1920, "height": 1080}
        
        self._browser = None
        self._playwright = None
    
    async def initialize(self):
        """Initialize Playwright browser"""
        try:
            # Check if playwright is available
            try:
                from playwright.async_api import async_playwright
            except ImportError:
                logger.error(
                    "Playwright not installed. Install with: "
                    "pip install playwright && playwright install chromium"
                )
                raise ImportError("Playwright is required for dynamic crawling")
            
            self._playwright = await async_playwright().start()
            
            self._browser = await self._playwright.chromium.launch(
                headless=self.headless,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                ]
            )
            
            logger.info(
                f"Playwright browser initialized: "
                f"headless={self.headless}, "
                f"timeout={self.timeout}ms"
            )
            
        except Exception as e:
            logger.error(f"Failed to initialize Playwright: {e}")
            raise
    
    async def close(self):
        """Close browser and cleanup"""
        try:
            if self._browser:
                await self._browser.close()
            if self._playwright:
                await self._playwright.stop()
            
            logger.info("Playwright browser closed")
            
        except Exception as e:
            logger.error(f"Error closing browser: {e}")
    
    @asynccontextmanager
    async def new_page(self):
        """
        Context manager for creating a new page
        
        Usage:
            async with crawler.new_page() as page:
                await page.goto("https://example.com")
                content = await page.content()
        """
        if not self._browser:
            await self.initialize()
        
        context = await self._browser.new_context(
            user_agent=self.user_agent,
            viewport=self.viewport,
            ignore_https_errors=True,
        )
        
        page = await context.new_page()
        page.set_default_timeout(self.timeout)
        
        try:
            yield page
        finally:
            await page.close()
            await context.close()
    
    async def fetch_page(
        self,
        url: str,
        wait_for: Optional[str] = None,
        wait_for_timeout: int = 5000,
        screenshot: bool = False,
        screenshot_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Fetch dynamic page content
        
        Args:
            url: Target URL
            wait_for: CSS selector to wait for (e.g., ".content-loaded")
            wait_for_timeout: Max wait time for selector (milliseconds)
            screenshot: Capture screenshot for debugging
            screenshot_path: Path to save screenshot (auto-generated if None)
        
        Returns:
            Dictionary with:
                - html: Full HTML content after JS execution
                - url: Final URL (after redirects)
                - status: HTTP status code
                - screenshot_path: Path to screenshot (if captured)
                - timestamp: Fetch timestamp
        
        Raises:
            TimeoutError: If page load or wait_for times out
            Exception: For other errors
        """
        try:
            async with self.new_page() as page:
                
                # Navigate to page
                logger.info(f"Fetching dynamic page: {url}")
                response = await page.goto(url, wait_until="domcontentloaded")
                
                if not response:
                    raise Exception(f"Failed to load page: {url}")
                
                status_code = response.status
                
                # Wait for specific element if requested
                if wait_for:
                    try:
                        await page.wait_for_selector(
                            wait_for,
                            timeout=wait_for_timeout
                        )
                        logger.debug(f"Element found: {wait_for}")
                    except Exception as e:
                        logger.warning(
                            f"Wait for selector '{wait_for}' timed out: {e}"
                        )
                
                # Additional wait for JavaScript execution
                await page.wait_for_load_state("networkidle", timeout=10000)
                
                # Get page content
                html_content = await page.content()
                final_url = page.url
                
                # Capture screenshot if requested
                screenshot_file = None
                if screenshot:
                    if not screenshot_path:
                        timestamp = datetime.now(KST).strftime("%Y%m%d_%H%M%S")
                        screenshot_file = f"screenshot_{timestamp}.png"
                    else:
                        screenshot_file = screenshot_path
                    
                    await page.screenshot(path=screenshot_file, full_page=True)
                    logger.info(f"Screenshot saved: {screenshot_file}")
                
                result = {
                    "html": html_content,
                    "url": final_url,
                    "status": status_code,
                    "screenshot_path": screenshot_file,
                    "timestamp": datetime.now(KST).isoformat(),
                    "content_length": len(html_content)
                }
                
                logger.info(
                    f"Page fetched successfully: {url} -> {final_url} "
                    f"({len(html_content)} bytes)"
                )
                
                return result
                
        except asyncio.TimeoutError:
            logger.error(f"Timeout while fetching {url}")
            raise TimeoutError(f"Page load timeout: {url}")
        except Exception as e:
            logger.error(f"Failed to fetch page {url}: {e}")
            raise
    
    async def execute_script(
        self,
        url: str,
        script: str,
        wait_for: Optional[str] = None
    ) -> Any:
        """
        Execute JavaScript on page and return result
        
        Args:
            url: Target URL
            script: JavaScript code to execute
            wait_for: CSS selector to wait for before executing
        
        Returns:
            Result of JavaScript execution
        
        Example:
            result = await crawler.execute_script(
                "https://example.com",
                "return document.title"
            )
        """
        try:
            async with self.new_page() as page:
                await page.goto(url, wait_until="domcontentloaded")
                
                if wait_for:
                    await page.wait_for_selector(wait_for)
                
                result = await page.evaluate(script)
                
                logger.debug(f"Script executed on {url}: {script[:50]}...")
                
                return result
                
        except Exception as e:
            logger.error(f"Failed to execute script on {url}: {e}")
            raise
    
    async def fill_form_and_submit(
        self,
        url: str,
        form_data: Dict[str, str],
        submit_selector: str,
        wait_for_navigation: bool = True
    ) -> Dict[str, Any]:
        """
        Fill form fields and submit
        
        Args:
            url: Target URL with form
            form_data: Dict mapping field selectors to values
                       e.g., {"#username": "test", "#password": "pass"}
            submit_selector: CSS selector for submit button
            wait_for_navigation: Wait for page navigation after submit
        
        Returns:
            Page content after form submission
        """
        try:
            async with self.new_page() as page:
                await page.goto(url, wait_until="domcontentloaded")
                
                # Fill form fields
                for selector, value in form_data.items():
                    await page.fill(selector, value)
                    logger.debug(f"Filled field {selector}")
                
                # Submit form
                if wait_for_navigation:
                    async with page.expect_navigation():
                        await page.click(submit_selector)
                else:
                    await page.click(submit_selector)
                
                # Get result
                html_content = await page.content()
                
                result = {
                    "html": html_content,
                    "url": page.url,
                    "timestamp": datetime.now(KST).isoformat()
                }
                
                logger.info(f"Form submitted successfully on {url}")
                
                return result
                
        except Exception as e:
            logger.error(f"Failed to submit form on {url}: {e}")
            raise
    
    async def extract_data_with_selector(
        self,
        url: str,
        selectors: Dict[str, str],
        wait_for: Optional[str] = None
    ) -> Dict[str, List[str]]:
        """
        Extract data using CSS selectors
        
        Args:
            url: Target URL
            selectors: Dict mapping field names to CSS selectors
                       e.g., {"prices": ".price", "titles": ".title"}
            wait_for: Selector to wait for before extracting
        
        Returns:
            Dict with extracted data lists
        
        Example:
            data = await crawler.extract_data_with_selector(
                "https://example.com/products",
                {
                    "prices": ".product-price",
                    "names": ".product-name"
                },
                wait_for=".product-list"
            )
            # Returns: {"prices": ["10000", "20000"], "names": ["A", "B"]}
        """
        try:
            async with self.new_page() as page:
                await page.goto(url, wait_until="domcontentloaded")
                
                if wait_for:
                    await page.wait_for_selector(wait_for)
                
                result = {}
                
                for field_name, selector in selectors.items():
                    elements = await page.query_selector_all(selector)
                    texts = []
                    
                    for element in elements:
                        text = await element.text_content()
                        if text:
                            texts.append(text.strip())
                    
                    result[field_name] = texts
                    logger.debug(f"Extracted {len(texts)} items for '{field_name}'")
                
                logger.info(f"Data extraction complete from {url}")
                
                return result
                
        except Exception as e:
            logger.error(f"Failed to extract data from {url}: {e}")
            raise
    
    def _get_default_user_agent(self) -> str:
        """Get realistic user agent string"""
        return (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )


# ============================================================================
# Convenience Functions
# ============================================================================

async def fetch_dynamic_page(
    url: str,
    wait_for: Optional[str] = None,
    headless: bool = True,
    screenshot: bool = False
) -> str:
    """
    Quick fetch of dynamic page content
    
    Args:
        url: Target URL
        wait_for: CSS selector to wait for
        headless: Run in headless mode
        screenshot: Capture screenshot
    
    Returns:
        HTML content as string
    """
    crawler = DynamicCrawler(headless=headless)
    
    try:
        result = await crawler.fetch_page(
            url,
            wait_for=wait_for,
            screenshot=screenshot
        )
        return result["html"]
    finally:
        await crawler.close()


async def extract_dynamic_data(
    url: str,
    selectors: Dict[str, str],
    wait_for: Optional[str] = None
) -> Dict[str, List[str]]:
    """
    Quick data extraction from dynamic page
    
    Args:
        url: Target URL
        selectors: Field name -> CSS selector mapping
        wait_for: Selector to wait for
    
    Returns:
        Extracted data dictionary
    """
    crawler = DynamicCrawler()
    
    try:
        return await crawler.extract_data_with_selector(
            url,
            selectors,
            wait_for
        )
    finally:
        await crawler.close()
