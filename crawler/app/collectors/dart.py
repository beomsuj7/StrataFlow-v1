"""
DART Financial Crawler
=====================

Collects financial reports and disclosures from DART (Data Analysis, Retrieval and Transfer System)

Features:
- Quarterly/Annual financial statements
- Corporate disclosures
- Rate limiting for DART API
- Structured data storage

Production: Install aiohttp for async HTTP requests
    pip install aiohttp
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
from shared.core.timezone import KST

try:
    import aiohttp
    AIOHTTP_AVAILABLE = True
except ImportError:
    AIOHTTP_AVAILABLE = False

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)


def _safe_numeric(raw: Any) -> Optional[float]:
    """Parse a DART numeric string (possibly with commas) to float."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).replace(",", "").strip()
    if not s or s == "-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


@dataclass
class FinancialReport:
    """Financial report data structure"""
    stock_code: str
    report_type: str  # 'quarterly', 'annual', 'disclosure'
    report_date: datetime
    title: str
    content: Optional[str] = None
    url: Optional[str] = None
    metadata: Optional[Dict] = None


class DartQuotaExhaustedError(Exception):
    """Raised when DART daily API quota ([020]) is exhausted."""
    pass


class DartCrawler:
    """
    DART financial data crawler
    
    Usage:
        crawler = DartCrawler()
        result = await crawler.crawl(stock_codes=['005930', '000660'])
        print(f"Collected {result.report_count} reports")
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        max_concurrent: int = 5
    ):
        """
        Initialize DART crawler
        
        Args:
            api_key: DART API key (from settings if not provided)
            max_concurrent: Maximum concurrent requests
        """
        if not AIOHTTP_AVAILABLE:
            logger.warning(
                "aiohttp not installed. DART crawler will run in placeholder mode. "
                "Install with: pip install aiohttp"
            )
        
        self.api_key = api_key or getattr(settings, 'DART_API_KEY', None) or os.environ.get('DART_API_KEY')
        self.max_concurrent = max_concurrent
        self.base_url = "https://opendart.fss.or.kr/api"
        self.session: Optional[Any] = None  # aiohttp.ClientSession or None
        self._quota_exhausted = False
        
        if not self.api_key:
            logger.warning(
                "DART API key not configured. "
                "Set DART_API_KEY in environment or .env file"
            )
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self.connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
    
    async def connect(self):
        """Initialize HTTP session"""
        if AIOHTTP_AVAILABLE and not self.session:
            timeout = aiohttp.ClientTimeout(total=30)
            self.session = aiohttp.ClientSession(timeout=timeout)
            logger.info("DART crawler session initialized")
        elif not AIOHTTP_AVAILABLE:
            logger.warning("DART crawler running in placeholder mode (aiohttp not installed)")
    
    async def close(self):
        """Close HTTP session"""
        if self.session:
            await self.session.close()
            self.session = None
            logger.info("DART crawler session closed")
    
    async def fetch_disclosures(
        self,
        stock_code: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> List[FinancialReport]:
        """
        Fetch company disclosures
        
        Args:
            stock_code: 6-digit stock code
            start_date: Start date for disclosure search
            end_date: End date for disclosure search
            
        Returns:
            List of financial reports
            
        Production implementation:
            # DART API endpoint: /api/list.json
            params = {
                'crtfc_key': self.api_key,
                'corp_code': stock_code,
                'bgn_de': start_date.strftime('%Y%m%d'),
                'end_de': end_date.strftime('%Y%m%d'),
                'page_no': 1,
                'page_count': 100
            }
            
            async with self.session.get(f"{self.base_url}/list.json", params=params) as response:
                data = await response.json()
                if data['status'] == '000':
                    reports = []
                    for item in data['list']:
                        report = FinancialReport(
                            stock_code=stock_code,
                            report_type='disclosure',
                            report_date=datetime.strptime(item['rcept_dt'], '%Y%m%d'),
                            title=item['report_nm'],
                            url=item.get('url'),
                            metadata={'rcept_no': item['rcept_no']}
                        )
                        reports.append(report)
                    return reports
        """
        if not self.api_key:
            logger.warning("DART API key not configured, returning empty results")
            return []

        if not AIOHTTP_AVAILABLE or not self.session:
            logger.warning("aiohttp session not available -- cannot fetch disclosures")
            return []

        if not start_date:
            start_date = datetime.now(KST) - timedelta(days=30)
        if not end_date:
            end_date = datetime.now(KST)

        # DART API requires 8-digit corp_code
        corp_code = await self._resolve_corp_code(stock_code)
        if not corp_code:
            logger.debug(
                "Could not resolve corp_code for %s -- skipping disclosures",
                stock_code,
            )
            return []

        logger.info(
            "Fetching DART disclosures",
            stock_code=stock_code,
            corp_code=corp_code,
            start_date=start_date.date(),
            end_date=end_date.date(),
        )

        reports: List[FinancialReport] = []
        page_no = 1
        max_pages = 10  # safety cap

        try:
            while page_no <= max_pages:
                params = {
                    "crtfc_key": self.api_key,
                    "corp_code": corp_code,
                    "bgn_de": start_date.strftime("%Y%m%d"),
                    "end_de": end_date.strftime("%Y%m%d"),
                    "page_no": str(page_no),
                    "page_count": "100",
                }

                async with self.session.get(
                    f"{self.base_url}/list.json", params=params
                ) as resp:
                    if resp.status != 200:
                        logger.error(
                            "DART list.json HTTP %d for %s", resp.status, stock_code
                        )
                        break

                    data = await resp.json(content_type=None)
                    status = data.get("status", "")

                    if status == "013":
                        # 013 = 조회된 데이터가 없습니다 (no data)
                        logger.debug("No disclosures for %s in date range", stock_code)
                        break

                    if status != "000":
                        msg = data.get("message", "Unknown DART error")
                        if status == "020":
                            self._quota_exhausted = True
                            logger.warning(
                                "DART daily quota exhausted — stopping all requests"
                            )
                            raise DartQuotaExhaustedError(msg)
                        logger.warning(
                            "DART list.json error for %s: [%s] %s",
                            stock_code, status, msg,
                        )
                        break

                    items = data.get("list", [])
                    if not items:
                        break

                    for item in items:
                        rcept_dt = item.get("rcept_dt", "")
                        try:
                            report_date = datetime.strptime(rcept_dt, "%Y%m%d").replace(
                                tzinfo=KST
                            )
                        except (ValueError, TypeError):
                            report_date = datetime.now(KST)

                        report = FinancialReport(
                            stock_code=stock_code,
                            report_type="disclosure",
                            report_date=report_date,
                            title=item.get("report_nm", ""),
                            url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={item.get('rcept_no', '')}",
                            metadata={
                                "rcept_no": item.get("rcept_no"),
                                "flr_nm": item.get("flr_nm"),
                                "corp_cls": item.get("corp_cls"),
                                "corp_name": item.get("corp_name"),
                                "rm": item.get("rm"),
                            },
                        )
                        reports.append(report)

                    # Check if there are more pages
                    total_count = int(data.get("total_count", 0))
                    total_page = int(data.get("total_page", 1))
                    if page_no >= total_page:
                        break
                    page_no += 1

                    # Rate limiting between pages
                    await asyncio.sleep(0.3)

        except asyncio.TimeoutError:
            logger.error("DART list.json timeout for %s", stock_code)
        except Exception as exc:
            logger.error("DART list.json error for %s: %s", stock_code, exc)

        logger.info(
            "Fetched %d disclosures for %s", len(reports), stock_code
        )
        return reports
    
    async def fetch_financial_statements(
        self,
        stock_code: str,
        year: int,
        quarter: Optional[int] = None
    ) -> Optional[FinancialReport]:
        """
        Fetch financial statements from DART Open API.

        Uses the ``fnlttSinglAcnt.json`` endpoint for single-account
        financial statements (consolidated by default).

        Args:
            stock_code: 6-digit stock code (will be mapped to corp_code)
            year: Fiscal / business year
            quarter: 1-4 for quarterly, None for annual

        Returns:
            FinancialReport with parsed financial data, or None on failure.
        """
        if not self.api_key:
            logger.warning("DART API key not configured")
            return None

        if not AIOHTTP_AVAILABLE or not self.session:
            logger.warning("aiohttp session not available")
            return None

        # Map quarter -> reprt_code
        reprt_code_map = {1: "11013", 2: "11012", 3: "11014", None: "11011"}
        reprt_code = reprt_code_map.get(quarter, "11011")
        report_type = "quarterly" if quarter else "annual"

        # DART uses corp_code (8-digit) -- try direct stock_code first
        # (many DART endpoints accept stock_code as corp_code for listed companies)
        corp_code = await self._resolve_corp_code(stock_code)
        if not corp_code:
            logger.debug(
                "Could not resolve corp_code for %s -- skipping financials", stock_code
            )
            return None

        params = {
            "crtfc_key": self.api_key,
            "corp_code": corp_code,
            "bsns_year": str(year),
            "reprt_code": reprt_code,
            "fs_div": "CFS",  # 연결재무제표
        }

        logger.debug(
            "Fetching financial statements from DART",
            stock_code=stock_code,
            corp_code=corp_code,
            year=year,
            quarter=quarter,
            type=report_type,
        )

        try:
            async with self.session.get(
                f"{self.base_url}/fnlttSinglAcnt.json", params=params
            ) as resp:
                if resp.status != 200:
                    logger.error(
                        "DART API HTTP error %d for %s", resp.status, stock_code
                    )
                    return None

                data = await resp.json(content_type=None)
                status = data.get("status", "")

                if status != "000":
                    msg = data.get("message", "Unknown DART error")
                    if status == "020":
                        self._quota_exhausted = True
                        logger.warning(
                            "DART daily quota exhausted — stopping all requests"
                        )
                        raise DartQuotaExhaustedError(msg)
                    if status == "013":
                        # "조회된 데이터가 없습니다" -- expected for many stocks
                        logger.debug(
                            "DART no data for %s: [%s] %s", stock_code, status, msg
                        )
                    else:
                        logger.warning(
                            "DART API error for %s: [%s] %s", stock_code, status, msg
                        )
                    return None

                items = data.get("list", [])
                if not items:
                    return None

                parsed = self._parse_financial_items(items)
                title = (
                    f"{year}년 {quarter}분기 재무제표"
                    if quarter
                    else f"{year}년 연간 재무제표"
                )

                return FinancialReport(
                    stock_code=stock_code,
                    report_type=report_type,
                    report_date=datetime(
                        year, quarter * 3 if quarter else 12, 1, tzinfo=KST
                    ),
                    title=title,
                    content=None,
                    metadata={
                        "year": year,
                        "quarter": quarter,
                        "corp_code": corp_code,
                        **parsed,
                    },
                )

        except asyncio.TimeoutError:
            logger.error("DART API timeout for %s", stock_code)
            return None
        except Exception as exc:
            logger.error("DART API error for %s: %s", stock_code, exc)
            return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _resolve_corp_code(self, stock_code: str) -> Optional[str]:
        """Resolve 6-digit stock_code -> 8-digit DART corp_code.

        1. Check in-memory cache.
        2. Check the ``symbol_mappings`` DB table.
        3. Download DART ``corpCode.xml`` ZIP and build full mapping.
        """
        # 0. In-memory cache (per-instance, avoids repeated DB reads)
        if not hasattr(self, "_corp_code_cache"):
            self._corp_code_cache: Dict[str, Optional[str]] = {}
        if stock_code in self._corp_code_cache:
            return self._corp_code_cache[stock_code]

        # 1. DB cache lookup
        try:
            from shared.database.session import get_session
            from shared.database.repositories.symbol_mapping_repo import SymbolMappingRepository

            async with get_session() as db:
                repo = SymbolMappingRepository(db)
                cached = await repo.get_dart_corp_code(stock_code)
                if cached:
                    self._corp_code_cache[stock_code] = cached
                    return cached
        except Exception:
            pass  # DB not available -- fall through to API

        # 2. Download full corp_code mapping from DART (once per instance)
        if not hasattr(self, "_full_mapping_loaded"):
            self._full_mapping_loaded = True
            await self._load_corp_code_mapping()

        result = self._corp_code_cache.get(stock_code)
        # Negative cache: remember that this stock has no DART mapping
        if result is None:
            self._corp_code_cache[stock_code] = None
        return result

    async def _load_corp_code_mapping(self) -> None:
        """Download DART corpCode.xml ZIP and populate _corp_code_cache.

        Retries up to 3 times with exponential backoff when DART returns
        a non-ZIP response (e.g. rate-limit HTML on HTTP 200).
        """
        import io
        import zipfile
        import xml.etree.ElementTree as ET

        if not self.api_key or not self.session:
            return

        max_retries = 3
        for attempt in range(max_retries):
            try:
                url = f"{self.base_url}/corpCode.xml"
                params = {"crtfc_key": self.api_key}
                async with self.session.get(url, params=params) as resp:
                    if resp.status != 200:
                        logger.warning("DART corpCode.xml download failed: HTTP %d (attempt %d/%d)",
                                       resp.status, attempt + 1, max_retries)
                        if attempt < max_retries - 1:
                            await asyncio.sleep(2 ** attempt * 5)
                            continue
                        return
                    content_type = resp.headers.get("Content-Type", "")
                    data = await resp.read()

                # DART API may return HTML/JSON error body on HTTP 200
                # (e.g. invalid API key, rate limit). Validate ZIP magic bytes.
                if len(data) < 4 or data[:4] != b'PK\x03\x04':
                    try:
                        snippet = data[:200].decode("utf-8", errors="replace")
                    except Exception:
                        snippet = repr(data[:100])
                    logger.warning(
                        "DART corpCode.xml response is not a ZIP file "
                        "(content-type=%s, size=%d, attempt %d/%d): %s",
                        content_type, len(data), attempt + 1, max_retries, snippet,
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** attempt * 5)
                        continue
                    return

                with zipfile.ZipFile(io.BytesIO(data)) as zf:
                    xml_name = zf.namelist()[0]
                    with zf.open(xml_name) as f:
                        tree = ET.parse(f)

                root = tree.getroot()
                count = 0
                for item in root.iter("list"):
                    corp_code = item.findtext("corp_code", "").strip()
                    stk_code = item.findtext("stock_code", "").strip()
                    if corp_code and stk_code:
                        self._corp_code_cache[stk_code] = corp_code
                        count += 1

                logger.info("Loaded %d DART corp_code mappings from corpCode.xml", count)

                # Persist to DB for future runs (best-effort)
                try:
                    from shared.database.session import get_session
                    from shared.database.repositories.symbol_mapping_repo import SymbolMappingRepository

                    async with get_session() as db:
                        repo = SymbolMappingRepository(db)
                        for stk, corp in self._corp_code_cache.items():
                            if corp:
                                await repo.upsert_dart_corp_code(stk, corp)
                        await db.commit()
                except Exception:
                    pass  # best-effort

                return  # success — exit retry loop

            except Exception as exc:
                logger.warning("DART corpCode.xml fetch error (attempt %d/%d): %s",
                               attempt + 1, max_retries, exc)
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt * 5)
                    continue

    @staticmethod
    def _parse_financial_items(items: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Parse a list of single-account items into a flat dict keyed by
        ``account_nm`` with numeric ``thstrm_amount`` values.

        The DART ``fnlttSinglAcnt.json`` response returns one row per
        account (매출액, 영업이익, 당기순이익, …).  This method converts
        them into something we can feed into ``StockFinancialsModel``.
        """
        result: Dict[str, Any] = {}

        account_mapping = {
            "매출액": "revenue",
            "영업이익": "operating_income",
            "당기순이익": "net_income",
            "자산총계": "total_assets",
            "부채총계": "total_liabilities",
            "자본총계": "total_equity",
            "기본주당이익": "eps",
            "희석주당이익": "eps_diluted",
        }

        for item in items:
            account_nm = item.get("account_nm", "")
            field = account_mapping.get(account_nm)
            if field:
                raw = item.get("thstrm_amount", "")
                result[field] = _safe_numeric(raw)

        return result
    
    # ------------------------------------------------------------------
    # DB persistence
    # ------------------------------------------------------------------

    async def _store_disclosure(self, report: FinancialReport) -> bool:
        """Persist a single disclosure into the news_articles table.

        DART disclosures are stored as news articles with source='DART'
        and category='disclosure' to leverage the existing news pipeline.

        Returns True if stored successfully, False otherwise.
        """
        try:
            from shared.database.session import get_session
            from shared.database.models import NewsArticleModel
        except ImportError:
            logger.warning("shared.database not available -- skipping disclosure insert")
            return False

        meta = report.metadata or {}
        url = report.url or ""

        try:
            from sqlalchemy import select

            async with get_session() as session:
                # Deduplicate by URL (DART viewer link is unique per disclosure)
                if url:
                    exists = await session.execute(
                        select(NewsArticleModel.id).where(NewsArticleModel.url == url)
                    )
                    if exists.scalar_one_or_none() is not None:
                        return False  # already stored

                model = NewsArticleModel(
                    title=report.title,
                    summary=None,
                    content=None,
                    url=url,
                    source="DART",
                    category="disclosure",
                    author=meta.get("flr_nm"),
                    symbol=report.stock_code,
                    language="ko",
                    published_at=report.report_date,
                )
                session.add(model)
                await session.commit()

            logger.debug(
                "Stored DART disclosure",
                symbol=report.stock_code,
                title=report.title,
            )
            return True
        except Exception as exc:
            logger.error(
                "Failed to store disclosure: %s", exc,
                symbol=report.stock_code,
            )
            return False

    async def _store_financial_report(self, report: FinancialReport) -> bool:
        """Persist a single FinancialReport into the stock_financials table.

        Uses upsert on (symbol, fiscal_year, fiscal_quarter, report_type) to
        avoid duplicate records on re-crawl.

        Returns True if stored successfully, False otherwise.
        """
        try:
            from shared.database.session import get_session
        except ImportError:
            logger.warning("shared.database not available -- skipping DB insert")
            return False

        meta = report.metadata or {}
        year = meta.get("year")
        quarter = meta.get("quarter")

        try:
            async with get_session() as session:
                from sqlalchemy import text as _text
                await session.execute(
                    _text("""
                        INSERT INTO stock_financials
                            (symbol, fiscal_year, fiscal_quarter, report_date, report_type,
                             currency, revenue, operating_income, net_income,
                             total_assets, total_liabilities, total_equity,
                             eps, eps_diluted, source, is_consolidated, is_audited)
                        VALUES
                            (:symbol, :fiscal_year, :fiscal_quarter, :report_date, :report_type,
                             :currency, :revenue, :operating_income, :net_income,
                             :total_assets, :total_liabilities, :total_equity,
                             :eps, :eps_diluted, :source, :is_consolidated, :is_audited)
                        ON CONFLICT ON CONSTRAINT uq_stock_financials_period
                        DO UPDATE SET
                            report_date       = EXCLUDED.report_date,
                            revenue           = EXCLUDED.revenue,
                            operating_income  = EXCLUDED.operating_income,
                            net_income        = EXCLUDED.net_income,
                            total_assets      = EXCLUDED.total_assets,
                            total_liabilities = EXCLUDED.total_liabilities,
                            total_equity      = EXCLUDED.total_equity,
                            eps               = EXCLUDED.eps,
                            eps_diluted       = EXCLUDED.eps_diluted,
                            updated_at        = NOW()
                    """),
                    {
                        "symbol": report.stock_code,
                        "fiscal_year": year,
                        "fiscal_quarter": quarter,
                        "report_date": report.report_date,
                        "report_type": report.report_type.upper(),
                        "currency": "KRW",
                        "revenue": meta.get("revenue"),
                        "operating_income": meta.get("operating_income"),
                        "net_income": meta.get("net_income"),
                        "total_assets": meta.get("total_assets"),
                        "total_liabilities": meta.get("total_liabilities"),
                        "total_equity": meta.get("total_equity"),
                        "eps": meta.get("eps"),
                        "eps_diluted": meta.get("eps_diluted"),
                        "source": "DART",
                        "is_consolidated": True,
                        "is_audited": quarter is None,
                    },
                )
                await session.commit()

            logger.info(
                "Stored DART financial report",
                symbol=report.stock_code,
                year=year,
                quarter=quarter,
            )
            return True
        except Exception as exc:
            logger.error(
                "Failed to store financial report: %s", exc,
                symbol=report.stock_code,
            )
            return False

    async def crawl(
        self,
        stock_codes: Optional[List[str]] = None,
        fetch_disclosures: bool = True,
        fetch_financials: bool = True,
        store: bool = True,
    ) -> Dict[str, Any]:
        """
        Main crawl method

        Args:
            stock_codes: List of stock codes to crawl (None = use default)
            fetch_disclosures: Whether to fetch disclosures
            fetch_financials: Whether to fetch financial statements
            store: Whether to persist fetched data to the database

        Returns:
            Crawl result summary
        """
        if not stock_codes:
            stock_codes = getattr(settings, 'DEFAULT_STOCK_CODES', ['005930', '000660'])

        await self.connect()

        try:
            report_count = 0
            stored_count = 0
            start_time = datetime.now(KST)

            # Pre-filter: resolve corp_code mapping once and skip stocks
            # that have no DART corp_code (ETF, ETN, SPAC, preferred, etc.)
            original_count = len(stock_codes)
            eligible_codes = []
            for code in stock_codes:
                corp = await self._resolve_corp_code(code)
                if corp:
                    eligible_codes.append(code)
            skipped = original_count - len(eligible_codes)
            if skipped:
                logger.info(
                    "DART pre-filter: %d/%d stocks have no corp_code mapping — skipped",
                    skipped, original_count,
                )
            stock_codes = eligible_codes

            logger.info(
                "Starting DART crawl",
                stock_count=len(stock_codes),
                fetch_disclosures=fetch_disclosures,
                fetch_financials=fetch_financials,
                store=store,
            )

            for stock_code in stock_codes:
                if self._quota_exhausted:
                    logger.warning(
                        "DART daily quota exhausted — skipping remaining %d stocks",
                        len(stock_codes) - stock_codes.index(stock_code),
                    )
                    break

                try:
                    if fetch_disclosures:
                        reports = await self.fetch_disclosures(stock_code)
                        report_count += len(reports)
                        if store:
                            for disc in reports:
                                ok = await self._store_disclosure(disc)
                                if ok:
                                    stored_count += 1

                    if fetch_financials:
                        current_year = datetime.now(KST).year
                        current_month = datetime.now(KST).month
                        # Determine the latest quarter with available reports.
                        # DART reports are typically available ~45 days after
                        # quarter end, so we only fetch up to (current_quarter - 1).
                        # Q1 reports available from mid-May, Q2 from mid-Aug, etc.
                        if current_month >= 11:
                            max_quarter_this_year = 3  # Q3 report available
                        elif current_month >= 8:
                            max_quarter_this_year = 2  # Q2 report available
                        elif current_month >= 5:
                            max_quarter_this_year = 1  # Q1 report available
                        else:
                            max_quarter_this_year = 0  # No current year reports yet

                        for year in [current_year, current_year - 1]:
                            quarters = range(1, max_quarter_this_year + 1) if year == current_year else range(1, 5)
                            for quarter in quarters:
                                report = await self.fetch_financial_statements(
                                    stock_code, year, quarter
                                )
                                if report:
                                    report_count += 1
                                    if store:
                                        ok = await self._store_financial_report(report)
                                        if ok:
                                            stored_count += 1

                    # Rate limiting -- DART allows ~100 req/min
                    await asyncio.sleep(0.7)

                except DartQuotaExhaustedError:
                    break
                except Exception as e:
                    logger.error(
                        "Failed to crawl DART data",
                        stock_code=stock_code,
                        error=str(e)
                    )

            duration = (datetime.now(KST) - start_time).total_seconds()

            result = {
                "status": "completed",
                "report_count": report_count,
                "stored_count": stored_count,
                "stock_count": len(stock_codes),
                "duration_seconds": duration,
                "timestamp": datetime.now(KST).isoformat()
            }

            logger.info(
                "DART crawl completed",
                **result
            )

            return result

        finally:
            await self.close()
