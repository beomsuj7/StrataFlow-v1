"""
Naver Finance Price Crawler
============================

Scrapes current stock price from Naver Finance as a last-resort
fallback when both KIS and LS Securities APIs are unavailable.

Design decisions:
    - Simple HTTP scraping (no Selenium / browser)
    - In-memory TTL cache (10 seconds) to avoid excessive requests
    - Returns previous close when market is closed
    - No authentication required

URL pattern:
    https://finance.naver.com/item/main.nhn?code={symbol}
"""
import asyncio
import re
import time
from typing import Dict, Optional
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup

from shared.core.logger import get_logger

logger = get_logger(__name__)

# Cache entry: (price, timestamp)
_CacheEntry = tuple[float, float]

# Default cache TTL: 10 seconds
_CACHE_TTL_SECONDS = 10.0

# User-Agent header to avoid being blocked
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


class NaverPriceCrawler:
    """
    Async price crawler via Naver Finance HTML scraping.

    Features:
        - In-memory price cache (TTL 10s)
        - Graceful degradation (returns ``None`` on failure)
        - No external API keys needed

    Usage::

        crawler = NaverPriceCrawler()
        price = await crawler.get_price("005930")
    """

    def __init__(self, cache_ttl: float = _CACHE_TTL_SECONDS) -> None:
        self._cache: Dict[str, _CacheEntry] = {}
        self._cache_ttl = cache_ttl
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Lazily initialise the HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(8.0),
                headers={"User-Agent": _USER_AGENT},
                follow_redirects=True,
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            logger.info("Naver price crawler closed")

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------

    def _cache_get(self, symbol: str) -> Optional[float]:
        """Return cached price if still fresh, else ``None``."""
        entry = self._cache.get(symbol)
        if entry is None:
            return None
        price, ts = entry
        if (time.monotonic() - ts) > self._cache_ttl:
            del self._cache[symbol]
            return None
        return price

    def _cache_set(self, symbol: str, price: float) -> None:
        """Store a price in the cache."""
        self._cache[symbol] = (price, time.monotonic())

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def get_price(self, symbol: str) -> Optional[float]:
        """
        Fetch current stock price from Naver Finance.

        Args:
            symbol: 6-digit KRX stock code (e.g., ``"005930"``)

        Returns:
            Current price as float, or ``None`` on failure.
        """
        # Reject non-standard symbols (ETN/ELW like Q500020) early
        # to avoid unnecessary scrape attempts and noisy warnings.
        if not self._SYMBOL_RE.match(symbol):
            return None

        # 1) Check cache
        cached = self._cache_get(symbol)
        if cached is not None:
            logger.debug("Naver cache hit for %s: %.0f", symbol, cached)
            return cached

        # 2) Scrape
        try:
            price = await self._scrape_price(symbol)
            if price is not None and price > 0:
                self._cache_set(symbol, price)
                logger.debug("Naver price for %s: %.0f", symbol, price)
                return price
            return None
        except Exception as exc:
            logger.warning("Naver price scrape failed for %s: %s", symbol, exc)
            return None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    _SYMBOL_RE = re.compile(r'^\d{6}$')

    async def _scrape_price(self, symbol: str) -> Optional[float]:
        """
        Scrape the current price from the Naver Finance item page.

        The page structure uses the ``<p class="no_today">`` block containing
        the current price inside a ``<span class="blind">`` tag for accessibility.
        Falls back to the previous close if current price is not available.
        """
        if not self._SYMBOL_RE.match(symbol):
            raise ValueError(f"Invalid Korean stock symbol (expected 6 digits): {symbol!r}")
        url = f"https://finance.naver.com/item/main.nhn?code={symbol}"
        client = await self._get_client()

        response = await client.get(url)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        # Strategy 1: <p class="no_today"> -> current price
        no_today = soup.select_one("p.no_today .blind")
        if no_today:
            price_text = no_today.get_text(strip=True).replace(",", "")
            try:
                return float(price_text)
            except ValueError:
                pass

        # Strategy 2: <td class="first"> in today's summary table
        first_td = soup.select_one("table.no_info td.first .blind")
        if first_td:
            price_text = first_td.get_text(strip=True).replace(",", "")
            try:
                return float(price_text)
            except ValueError:
                pass

        # Strategy 3: <dl> previous close (전일종가)
        dl_tags = soup.select("div.rate_info dl dd .blind")
        for dd in dl_tags:
            price_text = dd.get_text(strip=True).replace(",", "")
            try:
                val = float(price_text)
                if val > 0:
                    return val
            except ValueError:
                continue

        logger.warning("Naver: could not parse price for %s", symbol)
        return None


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_crawler: Optional[NaverPriceCrawler] = None


def get_naver_crawler() -> NaverPriceCrawler:
    """Get or create the global Naver price crawler."""
    global _crawler
    if _crawler is None:
        _crawler = NaverPriceCrawler()
    return _crawler


async def close_naver_crawler() -> None:
    """Close the global Naver price crawler."""
    global _crawler
    if _crawler is not None:
        await _crawler.close()
        _crawler = None
