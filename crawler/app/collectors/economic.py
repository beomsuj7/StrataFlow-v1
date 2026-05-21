"""
Economic Calendar Collector

Fetches economic indicators and events from multiple sources:
- US Federal Reserve (Fed) decisions, FOMC minutes
- US economic data: CPI, PPI, Unemployment, GDP
- Korean economic data: Bank of Korea (BOK) rates, inflation, trade balance
- Global events: ECB, BoJ decisions
- Earnings calendar

Usage:
    collector = EconomicCalendarCollector(redis)
    
    # Get upcoming events
    events = await collector.get_upcoming_events(days=7)
    
    # Get specific indicator data
    cpi_data = await collector.get_us_cpi(months=12)
    
    # Sync all sources
    await collector.sync_all()
"""

import asyncio
import os
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime, timedelta, date, timezone
from dataclasses import dataclass, asdict
from enum import Enum
import aiohttp
from redis.asyncio import Redis
import json
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class EventType(Enum):
    """Economic event types"""
    INTEREST_RATE = "interest_rate"
    INFLATION = "inflation"
    EMPLOYMENT = "employment"
    GDP = "gdp"
    TRADE = "trade"
    MANUFACTURING = "manufacturing"
    CONSUMER = "consumer"
    EARNINGS = "earnings"
    CENTRAL_BANK = "central_bank"
    OTHER = "other"


class EventImportance(Enum):
    """Event importance levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class EconomicEvent:
    """Economic calendar event"""
    event_id: str
    event_type: EventType
    importance: EventImportance
    country: str  # US, KR, EU, JP, etc.
    title: str
    description: str
    scheduled_at: datetime
    actual: Optional[float] = None
    forecast: Optional[float] = None
    previous: Optional[float] = None
    unit: Optional[str] = None  # %, bps, M, B, etc.
    source: Optional[str] = None
    url: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["event_type"] = self.event_type.value
        data["importance"] = self.importance.value
        data["scheduled_at"] = self.scheduled_at.isoformat()
        return data


class EconomicCalendarCollector:
    """
    Multi-source economic calendar collector
    """
    
    def __init__(
        self,
        redis: Redis,
        cache_ttl: int = 3600,
    ):
        self.redis = redis
        self.cache_ttl = cache_ttl
        self.session: Optional[aiohttp.ClientSession] = None
        
        # API configurations
        self.fred_api_key = os.environ.get("FRED_API_KEY")  # FRED (Federal Reserve Economic Data)
        self.bea_api_key = None   # Bureau of Economic Analysis
        self.bok_api_key = None   # Bank of Korea
        self.fred_base_url = "https://api.stlouisfed.org/fred"
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    async def get_upcoming_events(
        self,
        days: int = 7,
        country: Optional[str] = None,
        min_importance: EventImportance = EventImportance.MEDIUM
    ) -> List[EconomicEvent]:
        """
        Get upcoming economic events
        
        Args:
            days: Number of days to look ahead
            country: Filter by country (US, KR, etc.)
            min_importance: Minimum importance level
        
        Returns:
            List of economic events
        """
        # Check cache
        cache_key = f"econ:upcoming:{days}:{country}:{min_importance.value}"
        cached = await self.redis.get(cache_key)
        
        if cached:
            events_data = json.loads(cached)
            events = [self._dict_to_event(e) for e in events_data]
            return events
        
        # Fetch from multiple sources
        events = []
        
        # US events
        if not country or country == "US":
            us_events = await self._fetch_us_events(days)
            events.extend(us_events)
        
        # Korean events
        if not country or country == "KR":
            kr_events = await self._fetch_kr_events(days)
            events.extend(kr_events)
        
        # Filter by importance
        importance_levels = {
            EventImportance.LOW: 1,
            EventImportance.MEDIUM: 2,
            EventImportance.HIGH: 3,
            EventImportance.CRITICAL: 4,
        }
        min_level = importance_levels[min_importance]
        
        events = [
            e for e in events
            if importance_levels[e.importance] >= min_level
        ]
        
        # Sort by scheduled time
        events.sort(key=lambda e: e.scheduled_at)
        
        # Cache results
        events_data = [e.to_dict() for e in events]
        await self.redis.setex(cache_key, 300, json.dumps(events_data))
        
        return events
    
    async def _fetch_us_events(self, days: int) -> List[EconomicEvent]:
        """Fetch US economic events"""
        events = []
        end_date = datetime.now(KST) + timedelta(days=days)
        
        # Fed interest rate decision (8 meetings per year)
        # Typically: Jan, Mar, May, Jun, Jul, Sep, Nov, Dec
        fed_meetings = self._get_fed_meeting_dates()
        
        for meeting_date in fed_meetings:
            if datetime.now(KST) <= meeting_date <= end_date:
                event = EconomicEvent(
                    event_id=f"us_fed_{meeting_date.strftime('%Y%m%d')}",
                    event_type=EventType.CENTRAL_BANK,
                    importance=EventImportance.CRITICAL,
                    country="US",
                    title="Federal Reserve Interest Rate Decision",
                    description="FOMC announces monetary policy decision and interest rate target",
                    scheduled_at=meeting_date,
                    unit="bps",
                    source="Federal Reserve",
                    url="https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
                )
                events.append(event)
        
        # CPI (Consumer Price Index) - monthly, around 15th
        cpi_dates = self._get_monthly_release_dates(days, release_day=15)
        
        for cpi_date in cpi_dates:
            event = EconomicEvent(
                event_id=f"us_cpi_{cpi_date.strftime('%Y%m%d')}",
                event_type=EventType.INFLATION,
                importance=EventImportance.CRITICAL,
                country="US",
                title="US CPI (Consumer Price Index)",
                description="Monthly inflation data from Bureau of Labor Statistics",
                scheduled_at=cpi_date,
                unit="%",
                source="Bureau of Labor Statistics",
                url="https://www.bls.gov/cpi/"
            )
            events.append(event)
        
        # Non-Farm Payrolls - first Friday of each month
        nfp_dates = self._get_first_friday_dates(days)
        
        for nfp_date in nfp_dates:
            event = EconomicEvent(
                event_id=f"us_nfp_{nfp_date.strftime('%Y%m%d')}",
                event_type=EventType.EMPLOYMENT,
                importance=EventImportance.CRITICAL,
                country="US",
                title="US Non-Farm Payrolls",
                description="Monthly employment report",
                scheduled_at=nfp_date.replace(hour=8, minute=30),  # 8:30 AM ET
                unit="K",
                source="Bureau of Labor Statistics",
                url="https://www.bls.gov/ces/"
            )
            events.append(event)
        
        return events
    
    async def _fetch_kr_events(self, days: int) -> List[EconomicEvent]:
        """Fetch Korean economic events"""
        events = []
        end_date = datetime.now(KST) + timedelta(days=days)
        
        # Bank of Korea interest rate decision (8 times per year)
        bok_meetings = self._get_bok_meeting_dates()
        
        for meeting_date in bok_meetings:
            if datetime.now(KST) <= meeting_date <= end_date:
                event = EconomicEvent(
                    event_id=f"kr_bok_{meeting_date.strftime('%Y%m%d')}",
                    event_type=EventType.CENTRAL_BANK,
                    importance=EventImportance.HIGH,
                    country="KR",
                    title="Bank of Korea Interest Rate Decision",
                    description="?국???기?금리 결정",
                    scheduled_at=meeting_date,
                    unit="bps",
                    source="Bank of Korea",
                    url="https://www.bok.or.kr/"
                )
                events.append(event)
        
        # Korean CPI - monthly
        kr_cpi_dates = self._get_monthly_release_dates(days, release_day=1)
        
        for cpi_date in kr_cpi_dates:
            event = EconomicEvent(
                event_id=f"kr_cpi_{cpi_date.strftime('%Y%m%d')}",
                event_type=EventType.INFLATION,
                importance=EventImportance.HIGH,
                country="KR",
                title="Korean CPI",
                description="?비??물?지??",
                scheduled_at=cpi_date,
                unit="%",
                source="Statistics Korea",
                url="https://kostat.go.kr/"
            )
            events.append(event)
        
        # Trade Balance - monthly
        trade_dates = self._get_monthly_release_dates(days, release_day=1)
        
        for trade_date in trade_dates:
            event = EconomicEvent(
                event_id=f"kr_trade_{trade_date.strftime('%Y%m%d')}",
                event_type=EventType.TRADE,
                importance=EventImportance.MEDIUM,
                country="KR",
                title="Korean Trade Balance",
                description="무역??",
                scheduled_at=trade_date,
                unit="B USD",
                source="Korea Customs Service",
                url="https://www.customs.go.kr/"
            )
            events.append(event)
        
        return events
    
    def _get_fed_meeting_dates(self) -> List[datetime]:
        """
        Get Federal Reserve FOMC meeting dates
        
        Returns:
            List of meeting dates (next 12 months)
        """
        # 2026 FOMC Schedule (scheduled 8 times per year)
        meetings_2026 = [
            datetime(2026, 1, 28),   # Jan 28-29
            datetime(2026, 3, 18),   # Mar 18-19
            datetime(2026, 5, 6),    # May 6-7
            datetime(2026, 6, 17),   # Jun 17-18
            datetime(2026, 7, 29),   # Jul 29-30
            datetime(2026, 9, 16),   # Sep 16-17
            datetime(2026, 11, 4),   # Nov 4-5
            datetime(2026, 12, 16),  # Dec 16-17
        ]
        
        return meetings_2026
    
    def _get_bok_meeting_dates(self) -> List[datetime]:
        """
        Get Bank of Korea monetary policy meeting dates
        
        Returns:
            List of meeting dates
        """
        # BOK meets 8 times per year (typically every 6-7 weeks)
        meetings_2026 = [
            datetime(2026, 1, 16),
            datetime(2026, 2, 27),
            datetime(2026, 4, 10),
            datetime(2026, 5, 29),
            datetime(2026, 7, 10),
            datetime(2026, 8, 28),
            datetime(2026, 10, 16),
            datetime(2026, 11, 27),
        ]
        
        return meetings_2026
    
    def _get_monthly_release_dates(
        self,
        days: int,
        release_day: int
    ) -> List[datetime]:
        """Get monthly data release dates"""
        dates = []
        current = datetime.now(KST)
        end_date = current + timedelta(days=days)
        
        # Get next N months
        for i in range(12):
            if current.month + i > 12:
                year = current.year + 1
                month = (current.month + i) % 12
            else:
                year = current.year
                month = current.month + i
            
            try:
                release_date = datetime(year, month, release_day, 8, 30)
                
                if current <= release_date <= end_date:
                    dates.append(release_date)
            except ValueError:
                # Invalid date (e.g., Feb 30)
                continue
        
        return dates
    
    def _get_first_friday_dates(self, days: int) -> List[datetime]:
        """Get first Friday of each month"""
        dates = []
        current = datetime.now(KST)
        end_date = current + timedelta(days=days)
        
        for i in range(12):
            if current.month + i > 12:
                year = current.year + 1
                month = (current.month + i) % 12
            else:
                year = current.year
                month = current.month + i
            
            # Find first Friday
            first_day = datetime(year, month, 1)
            
            # Calculate days until Friday (weekday 4)
            days_until_friday = (4 - first_day.weekday()) % 7
            
            if days_until_friday == 0:
                first_friday = first_day
            else:
                first_friday = first_day + timedelta(days=days_until_friday)
            
            if current <= first_friday <= end_date:
                dates.append(first_friday)
        
        return dates
    
    def _dict_to_event(self, data: Dict[str, Any]) -> EconomicEvent:
        """Convert dictionary to EconomicEvent"""
        return EconomicEvent(
            event_id=data["event_id"],
            event_type=EventType(data["event_type"]),
            importance=EventImportance(data["importance"]),
            country=data["country"],
            title=data["title"],
            description=data["description"],
            scheduled_at=datetime.fromisoformat(data["scheduled_at"]),
            actual=data.get("actual"),
            forecast=data.get("forecast"),
            previous=data.get("previous"),
            unit=data.get("unit"),
            source=data.get("source"),
            url=data.get("url"),
        )
    
    async def get_us_cpi(self, months: int = 12) -> List[Dict[str, Any]]:
        """
        Get historical US CPI data from FRED API.

        Args:
            months: Number of months of data

        Returns:
            List of CPI data points, each with ``date`` and ``value`` keys.
        """
        return await self._fetch_fred_series("CPIAUCSL", months=months)

    async def get_us_gdp(self, months: int = 24) -> List[Dict[str, Any]]:
        """Get US quarterly GDP data from FRED."""
        return await self._fetch_fred_series("GDP", months=months, frequency="q")

    async def get_us_unemployment(self, months: int = 12) -> List[Dict[str, Any]]:
        """Get US monthly unemployment rate from FRED."""
        return await self._fetch_fred_series("UNRATE", months=months)

    async def get_fed_funds_rate(self, months: int = 12) -> List[Dict[str, Any]]:
        """Get Federal Funds effective rate from FRED."""
        return await self._fetch_fred_series("FEDFUNDS", months=months)

    # ?? FRED helper ????????????????????????????????????????????

    async def _fetch_fred_series(
        self,
        series_id: str,
        months: int = 12,
        frequency: str = "m",
    ) -> List[Dict[str, Any]]:
        """
        Generic FRED series fetch.

        Args:
            series_id: FRED series identifier (e.g. ``CPIAUCSL``).
            months: Lookback period in months.
            frequency: ``m`` (monthly), ``q`` (quarterly), ``a`` (annual).

        Returns:
            List of ``{"date": "YYYY-MM-DD", "value": float}`` dicts.
        """
        # ?? Check cache ????????????????????????????????????????
        cache_key = f"fred:{series_id}:{months}"
        try:
            cached = await self.redis.get(cache_key)
            if cached:
                logger.debug(f"FRED {series_id} cache hit")
                return json.loads(cached)
        except Exception as exc:
            logger.debug("Redis cache read failed for %s: %s", cache_key, exc)

        # ?? Validate API key ???????????????????????????????????
        if not self.fred_api_key:
            logger.warning(
                f"FRED_API_KEY not configured ??cannot fetch {series_id}. "
                "Set the FRED_API_KEY environment variable."
            )
            return []

        # ?? Request ????????????????????????????????????????????
        start_date = (datetime.now(KST) - timedelta(days=months * 31)).strftime("%Y-%m-%d")
        params = {
            "series_id": series_id,
            "api_key": self.fred_api_key,
            "file_type": "json",
            "observation_start": start_date,
            "frequency": frequency,
            "sort_order": "desc",
        }

        url = f"{self.fred_base_url}/series/observations"

        try:
            if not self.session:
                self.session = aiohttp.ClientSession()

            async with self.session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    logger.error(f"FRED API error {resp.status} for {series_id}: {body[:200]}")
                    return []

                data = await resp.json()

            observations = data.get("observations", [])
            results: List[Dict[str, Any]] = []
            for obs in observations:
                raw_val = obs.get("value", ".")
                if raw_val == ".":
                    continue  # missing observation
                results.append({
                    "date": obs["date"],
                    "value": float(raw_val),
                    "series_id": series_id,
                })

            logger.info(f"FRED {series_id}: fetched {len(results)} observations")

            # ?? Cache result ???????????????????????????????????
            try:
                await self.redis.setex(cache_key, self.cache_ttl, json.dumps(results))
            except Exception as exc:
                logger.debug("Redis cache write failed for %s: %s", cache_key, exc)

            return results

        except asyncio.TimeoutError:
            logger.error(f"FRED API timeout for {series_id}")
            return []
        except Exception as exc:
            logger.error(f"FRED API error for {series_id}: {exc}", exc_info=True)
            return []
    
    async def sync_all(self) -> Dict[str, int]:
        """
        Sync economic calendar from all sources
        
        Returns:
            Dictionary with sync counts per source
        """
        results = {
            "us_events": 0,
            "kr_events": 0,
            "errors": 0,
        }
        
        try:
            # Fetch upcoming events (90 days)
            us_events = await self._fetch_us_events(90)
            results["us_events"] = len(us_events)
            
            kr_events = await self._fetch_kr_events(90)
            results["kr_events"] = len(kr_events)
            
            # Store in Redis
            all_events = us_events + kr_events
            
            for event in all_events:
                key = f"econ:event:{event.event_id}"
                await self.redis.setex(key, 86400 * 90, json.dumps(event.to_dict()))
            
            logger.info(f"Synced {results['us_events']} US events, {results['kr_events']} KR events")
        
        except Exception as e:
            logger.error(f"Error syncing economic calendar: {e}")
            results["errors"] += 1
        
        return results
