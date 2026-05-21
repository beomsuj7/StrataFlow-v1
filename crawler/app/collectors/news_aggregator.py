"""
Market-Wide News Aggregator
============================

Crawls market-wide news sources (RSS, Portals) instead of specific tickers.
Focus on capturing breaking news and sector trends for opportunity discovery.

Features:
- RSS feed parsing from multiple sources
- Market hours awareness
- Breaking news detection
- Sector trend analysis
- Real-time ingestion pipeline

News Sources:
- Naver Finance (?이?금융)
- Daum Finance (?음 금융)
- Investing.com Korea
- Korea Exchange (KRX) announcements
- Bloomberg Korea
"""
import asyncio
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
import hashlib
import re

import aiohttp
import feedparser
import psycopg2
from bs4 import BeautifulSoup

from shared.core.logger import get_logger
from shared.core.config import settings
from shared.database.sync_session import DatabaseConnectionManager
from shared.core.timezone import KST

# KR-FinBert-SC 감성 분석기 (없으면 키워드 방식 폴백)
try:
    from crawler.app.collectors.sentiment_analysis import create_sentiment_analyzer
except ImportError:
    create_sentiment_analyzer = None

logger = get_logger(__name__)


class NewsSource:
    """Configuration for a news source"""
    
    def __init__(
        self,
        name: str,
        rss_url: str,
        category: str = "general",
        priority: int = 1,
        market_hours_only: bool = False
    ):
        """
        Initialize news source
        
        Args:
            name: Source name (e.g., "Naver Finance")
            rss_url: RSS feed URL
            category: News category (general, economy, stock, sector)
            priority: Priority level (1=high, 2=medium, 3=low)
            market_hours_only: Only fetch during market hours
        """
        self.name = name
        self.rss_url = rss_url
        self.category = category
        self.priority = priority
        self.market_hours_only = market_hours_only


class NewsAggregator:
    """
    Market-wide news aggregator with RSS feed support
    
    Aggregates news from multiple sources to detect:
    - Breaking news events
    - Sector trends (Tech, Finance, Energy, etc.)
    - Market-moving announcements
    - Policy changes
    """
    
    # News sources configuration
    # NOTE: All URLs must be actual RSS/Atom feed endpoints.
    # HTML pages or REST APIs will return 0 items from feedparser.
    NEWS_SOURCES = [
        # Naver News RSS (실제 RSS 피드)
        NewsSource(
            name="Naver News - Economy",
            rss_url="https://news.google.com/rss/search?q=%ED%95%9C%EA%B5%AD+%EC%A6%9D%EC%8B%9C+%EC%A3%BC%EC%8B%9D&hl=ko&gl=KR&ceid=KR:ko",
            category="economy",
            priority=1,
            market_hours_only=False,
        ),
        NewsSource(
            name="Naver News - Stock Market",
            rss_url="https://news.google.com/rss/search?q=%EC%BD%94%EC%8A%A4%ED%94%BC+%EC%BD%94%EC%8A%A4%EB%8B%A5&hl=ko&gl=KR&ceid=KR:ko",
            category="market",
            priority=1,
            market_hours_only=False,
        ),

        # Hankyoreh Economy RSS
        NewsSource(
            name="Hankyoreh - Economy",
            rss_url="https://www.hani.co.kr/rss/economy/",
            category="economy",
            priority=2,
            market_hours_only=False,
        ),

        # MK Economy RSS (매일경제 Maeil Business Newspaper)
        NewsSource(
            name="MK - Economy",
            rss_url="https://www.mk.co.kr/rss/30100041/",
            category="economy",
            priority=1,
            market_hours_only=False,
        ),

        # Investing.com Korea RSS
        NewsSource(
            name="Investing.com - Korea Market",
            rss_url="https://kr.investing.com/rss/news.rss",
            category="market",
            priority=2,
            market_hours_only=False,
        ),

        # SBS Biz Economy RSS
        NewsSource(
            name="SBS Biz - Economy",
            rss_url="https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=01&plink=RSSREADER",
            category="economy",
            priority=2,
            market_hours_only=False,
        ),
    ]
    
    def __init__(self):
        """Initialize news aggregator"""
        self.db_manager = DatabaseConnectionManager(
            max_retries=3,
            retry_delay=2
        )
        self.db_conn = None
        self.http_session: Optional[aiohttp.ClientSession] = None
        
        # Deduplication cache (bounded LRU, max 50k entries to prevent memory leak)
        self._seen_max = 50_000
        self.seen_hashes: dict = {}
        
        # KR-FinBert-SC 감성 분석기 (로딩 실패 시 키워드 폴백)
        self._sentiment_analyzer = None
        if create_sentiment_analyzer is not None:
            try:
                self._sentiment_analyzer = create_sentiment_analyzer()
                logger.info("NewsAggregator: KR-FinBert-SC 감성 분석기 사용")
            except Exception as e:
                logger.warning(f"감성 분석기 로딩 실패, 키워드 폴백: {e}")
        
        logger.info(f"NewsAggregator initialized with {len(self.NEWS_SOURCES)} sources")
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self.init_http_session()
        self.connect_db()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close_http_session()
        self.close_db()
    
    async def init_http_session(self):
        """Initialize HTTP session"""
        if self.http_session is None:
            timeout = aiohttp.ClientTimeout(total=30, connect=10)
            self.http_session = aiohttp.ClientSession(
                timeout=timeout,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                }
            )
            logger.debug("HTTP session initialized")
    
    async def close_http_session(self):
        """Close HTTP session"""
        if self.http_session:
            await self.http_session.close()
            self.http_session = None
    
    def connect_db(self):
        """Connect to database"""
        self.db_conn = self.db_manager.connect()
        logger.debug("Database connected")
    
    def close_db(self):
        """Close database connection"""
        if self.db_conn:
            self.db_manager.close()
            self.db_conn = None

    def _ensure_db_connection(self):
        """Reconnect to database if connection is lost, with health check"""
        conn = self.db_manager.get_connection()
        try:
            # Ping to detect stale/broken connections
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.close()
            self.db_conn = conn
        except Exception:
            logger.warning("Stale DB connection detected, forcing reconnect...")
            try:
                conn.close()
            except Exception:
                pass
            self.db_manager._connection = None
            self.db_conn = self.db_manager.connect()

    def _safe_rollback(self):
        """Rollback, reconnecting if the connection is dead"""
        try:
            if self.db_conn and not self.db_conn.closed:
                self.db_conn.rollback()
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            logger.warning("Connection lost during rollback, reconnecting...")
            self._ensure_db_connection()
    
    def is_market_hours(self) -> bool:
        """
        Check if current time is within market trading hours
        
        Korean Stock Exchange:
        - Regular Trading: 09:00 - 15:30 KST (Mon-Fri)
        - Pre-market: 08:30 - 09:00 KST
        - After-hours: 15:40 - 16:00 KST
        
        Returns:
            True if within extended trading hours
        """
        now = datetime.now(timezone(timedelta(hours=9)))  # KST explicitly
        
        # Check if weekday (0=Mon, 4=Fri)
        if now.weekday() >= 5:  # Saturday or Sunday
            return False
        
        # Check time (08:30 - 16:00 KST, extended hours)
        hour = now.hour
        minute = now.minute
        
        if hour < 8 or hour > 16:
            return False
        if hour == 8 and minute < 30:
            return False
        if hour == 16 and minute > 0:
            return False
        
        return True
    
    def should_fetch_source(self, source: NewsSource) -> bool:
        """
        Determine if source should be fetched based on market hours
        
        Args:
            source: News source configuration
            
        Returns:
            True if source should be fetched
        """
        if not source.market_hours_only:
            return True
        
        return self.is_market_hours()
    
    async def fetch_rss_feed(self, source: NewsSource) -> List[Dict[str, Any]]:
        """
        Fetch and parse RSS feed from a source
        
        Args:
            source: News source configuration
            
        Returns:
            List of news articles
        """
        try:
            async with self.http_session.get(source.rss_url) as response:
                if response.status != 200:
                    logger.warning(
                        f"Failed to fetch {source.name}",
                        status=response.status
                    )
                    return []
                
                content = await response.text()
                
                # Parse RSS feed
                feed = feedparser.parse(content)
                
                articles = []
                for entry in feed.entries[:50]:  # Limit to 50 most recent
                    article = self._parse_rss_entry(entry, source)
                    if article:
                        articles.append(article)
                
                logger.info(
                    f"Fetched {len(articles)} articles from {source.name}",
                    source=source.name,
                    count=len(articles)
                )
                
                return articles
                
        except Exception as e:
            logger.error(
                f"Error fetching {source.name}",
                error=str(e),
                source=source.name
            )
            return []
    
    def _parse_rss_entry(self, entry, source: NewsSource) -> Optional[Dict[str, Any]]:
        """
        Parse RSS feed entry into article dictionary
        
        Args:
            entry: RSS feed entry
            source: News source
            
        Returns:
            Article dictionary or None if invalid
        """
        try:
            # Extract basic fields
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            description = entry.get("description", "").strip()
            published = entry.get("published", "")
            
            if not title or not link:
                return None
            
            # Parse published date -- store as KST-aware datetime
            # (DB column is TIMESTAMPTZ -- always store with timezone)
            pub_date = None
            if published:
                try:
                    from dateutil import parser
                    _parsed = parser.parse(published)
                    # Convert to KST (keep timezone info for TIMESTAMPTZ column)
                    if _parsed.tzinfo is not None:
                        pub_date = _parsed.astimezone(KST)
                    else:
                        pub_date = _parsed.replace(tzinfo=KST)
                except (ValueError, TypeError, OverflowError):
                    pub_date = datetime.now(KST)
            else:
                pub_date = datetime.now(KST)
            
            # Clean HTML from description
            if description:
                soup = BeautifulSoup(description, "html.parser")
                description = soup.get_text().strip()
            
            # Generate unique hash for deduplication
            content_hash = hashlib.md5(
                f"{title}{link}".encode()
            ).hexdigest()
            
            # Check if already seen
            if content_hash in self.seen_hashes:
                return None
            
            # Evict oldest entries if at capacity
            if len(self.seen_hashes) >= self._seen_max:
                # Remove oldest 10% to amortize eviction cost
                evict_count = self._seen_max // 10
                for _ in range(evict_count):
                    self.seen_hashes.pop(next(iter(self.seen_hashes)))
            self.seen_hashes[content_hash] = True
            
            return {
                "title": title,
                "url": link,
                "description": description,
                "source": source.name,
                "category": source.category,
                "priority": source.priority,
                "published_at": pub_date,
                "crawled_at": datetime.now(KST),
                "content_hash": content_hash
            }
            
        except Exception as e:
            logger.error(f"Error parsing RSS entry: {e}")
            return None
    
    async def fetch_all_sources(self) -> List[Dict[str, Any]]:
        """
        Fetch news from all sources concurrently
        
        Returns:
            List of all articles
        """
        tasks = []
        
        for source in self.NEWS_SOURCES:
            # Check if source should be fetched
            if not self.should_fetch_source(source):
                logger.debug(
                    f"Skipping {source.name} (outside market hours)",
                    source=source.name
                )
                continue
            
            tasks.append(self.fetch_rss_feed(source))
        
        # Fetch all sources concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Flatten results
        all_articles = []
        for result in results:
            if isinstance(result, list):
                all_articles.extend(result)
            elif isinstance(result, Exception):
                logger.error(f"Source fetch failed: {result}")
        
        # Sort by priority and published date
        all_articles.sort(
            key=lambda x: (x["priority"], x["published_at"]),
            reverse=True
        )
        
        logger.info(
            f"Fetched total {len(all_articles)} articles from {len(tasks)} sources"
        )
        
        return all_articles
    
    def save_to_database(self, articles: List[Dict[str, Any]], _is_retry: bool = False) -> int:
        """
        Save articles to database
        
        Args:
            articles: List of articles
            
        Returns:
            Number of articles saved
        """
        if not articles:
            return 0
        
        try:
            self._ensure_db_connection()
            cursor = self.db_conn.cursor()
            
            # Insert into Alembic-managed news_articles table (migration 0003)
            # Deduplication: check existing URLs first to avoid running
            # expensive KR-FinBert-SC inference on articles already in DB.
            BATCH_SIZE = 100

            # Step 0: Filter out articles whose URLs already exist in DB
            all_urls = [a["url"] for a in articles]
            existing_urls: set = set()
            for i in range(0, len(all_urls), 500):
                url_batch = all_urls[i:i + 500]
                placeholders = ",".join(["%s"] * len(url_batch))
                cursor.execute(
                    f"SELECT url FROM news_articles WHERE url IN ({placeholders})",
                    url_batch,
                )
                existing_urls.update(row[0] for row in cursor.fetchall())

            new_articles = [a for a in articles if a["url"] not in existing_urls]
            skipped_dup = len(articles) - len(new_articles)

            if not new_articles:
                logger.info(
                    "No new articles to insert (all %d already in DB)",
                    len(articles),
                )
                return 0

            # Step 1: Run sentiment analysis only on NEW articles
            rows_to_insert: list = []

            for article in new_articles:
                try:
                    _title = article.get("title") or ""
                    _pos_prob = None
                    _neg_prob = None
                    _neu_prob = None

                    if self._sentiment_analyzer:
                        _text = f"{_title} {article.get('description', '')}".strip()
                        _details = self._sentiment_analyzer.predict_with_details(_text)
                        _sent = (_details["weighted_score"] + 1.0) / 2.0
                        _pos_prob = _details["positive_prob"]
                        _neg_prob = _details["negative_prob"]
                        _neu_prob = _details["neutral_prob"]
                    else:
                        _t = _title.lower()
                        _pos = any(w in _t for w in ["상승", "급등", "호재", "성장", "수혜", "강세", "신고가", "돌파", "확대", "surge", "gain", "rally", "bullish", "jump", "rise"])
                        _neg = any(w in _t for w in ["하락", "급락", "악재", "위기", "리스크", "약세", "손실", "위축", "축소", "drop", "fall", "crash", "bearish", "loss", "decline"])
                        _sent = 0.75 if _pos and not _neg else (0.25 if _neg and not _pos else 0.50)

                    rows_to_insert.append((
                        article["title"],
                        article.get("description", ""),
                        article["url"],
                        article["source"],
                        article["category"],
                        _sent,
                        _pos_prob,
                        _neg_prob,
                        _neu_prob,
                        article["published_at"],
                    ))
                except Exception as e:
                    logger.error(f"Failed to prepare article for insert: {e}")
                    continue

            # Step 2: Bulk INSERT in batches of BATCH_SIZE
            # Re-ensure DB connection since sentiment analysis may have
            # taken minutes, causing the idle connection to be dropped.
            self._ensure_db_connection()
            cursor = self.db_conn.cursor()
            inserted = 0
            for i in range(0, len(rows_to_insert), BATCH_SIZE):
                batch = rows_to_insert[i:i + BATCH_SIZE]
                try:
                    cursor.executemany("""
                        INSERT INTO news_articles 
                        (title, summary, url, source, category,
                         sentiment_score, positive_prob, negative_prob, neutral_prob,
                         published_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (url) DO NOTHING
                    """, batch)
                    inserted += cursor.rowcount
                except Exception as e:
                    logger.error(f"Batch insert error (batch {i // BATCH_SIZE}): {e}")
                    # Reset aborted transaction before retrying individual rows
                    self._safe_rollback()
                    cursor = self.db_conn.cursor()
                    # Fall back to individual inserts for this batch
                    for row in batch:
                        try:
                            cursor.execute("""
                                INSERT INTO news_articles 
                                (title, summary, url, source, category,
                                 sentiment_score, positive_prob, negative_prob, neutral_prob,
                                 published_at)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (url) DO NOTHING
                            """, row)
                            self.db_conn.commit()
                            if cursor.rowcount > 0:
                                inserted += 1
                        except Exception:
                            self._safe_rollback()
                            cursor = self.db_conn.cursor()
                            continue
            
            self.db_conn.commit()
            
            logger.info(
                f"Saved {inserted} new articles to database "
                f"(skipped {skipped_dup} existing, batch_size={BATCH_SIZE})"
            )
            
            return inserted
            
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
            if _is_retry:
                logger.error(f"DB connection lost on retry, giving up: {e}")
                return 0
            logger.warning(f"DB connection lost during save, reconnecting and retrying: {e}")
            self._safe_rollback()
            # Force reconnect and retry once
            try:
                self.db_manager._connection = None
                self.db_conn = self.db_manager.connect()
                return self.save_to_database(articles, _is_retry=True)
            except Exception as retry_err:
                logger.error(f"Retry also failed: {retry_err}")
                return 0
        except Exception as e:
            logger.error(f"Database error: {e}")
            self._safe_rollback()
            return 0
    
    async def run_aggregation(self) -> Dict[str, int]:
        """
        Run news aggregation cycle
        
        Returns:
            Statistics dictionary
        """
        logger.info("Starting news aggregation cycle...")
        
        start_time = datetime.now(KST)
        
        # Fetch articles from all sources
        articles = await self.fetch_all_sources()
        
        # Save to database (runs in thread pool to avoid blocking event loop
        # during CPU-bound sentiment analysis with KR-FinBert-SC model)
        try:
            saved = await asyncio.to_thread(self.save_to_database, articles)
        except asyncio.CancelledError:
            logger.warning(
                "News aggregation cancelled during save_to_database (%d articles fetched)",
                len(articles),
            )
            raise
        
        # Calculate statistics
        elapsed = (datetime.now(KST) - start_time).total_seconds()
        
        stats = {
            "total_fetched": len(articles),
            "total_saved": saved,
            "duplicates_skipped": len(articles) - saved,
            "sources_checked": len([s for s in self.NEWS_SOURCES if self.should_fetch_source(s)]),
            "elapsed_seconds": round(elapsed, 2)
        }
        
        logger.info(
            "News aggregation cycle completed",
            **stats
        )
        
        return stats
