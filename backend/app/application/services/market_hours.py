"""
Market Hours Validation Service
Validates if trading is allowed based on Korean market hours (KRX)
"""
from datetime import datetime, time, date
from zoneinfo import ZoneInfo
from typing import Tuple, Optional, Set
from enum import Enum

from shared.core.logger import get_logger
from app.application.services.market_status import MarketPhase  # Canonical enum
from shared.core.timezone import KST

logger = get_logger(__name__)


class MarketHoursService:
    """
    Service for checking Korean Stock Exchange (KRX) trading hours
    
    Regular Trading Hours (KOSPI/KOSDAQ):
    - Pre-market: 08:00 - 09:00 (Order placement only, no execution)
    - Opening auction: 08:30 - 09:00 (동시호가)
    - Regular session: 09:00 - 15:30
    - Closing auction: 15:20 - 15:30 (동시호가)
    - After-hours: 15:30 - 16:00 (시간외 단일가)
    
    Holidays:
    - Weekends (Saturday, Sunday)
    - New Year's Day
    - Lunar New Year (3 days)
    - Independence Movement Day (March 1)
    - Children's Day (May 5)
    - Buddha's Birthday
    - Memorial Day (June 6)
    - Liberation Day (August 15)
    - Chuseok (3 days)
    - National Foundation Day (October 3)
    - Hangul Day (October 9)
    - Christmas (December 25)
    """
    
    # Regular trading hours (KST)
    PRE_MARKET_START = time(8, 0)
    PRE_MARKET_END = time(9, 0)
    REGULAR_OPEN = time(9, 0)
    REGULAR_CLOSE = time(15, 30)
    AFTER_HOURS_END = time(16, 0)
    
    # Closing auction period
    CLOSING_AUCTION_START = time(15, 20)
    CLOSING_AUCTION_END = time(15, 30)
    
    def __init__(self):
        """Initialize market hours service with pre-computed lunar holiday dates."""
        self._lunar_holidays = self._build_lunar_holiday_table()
    
    def is_trading_allowed(
        self,
        current_time: Optional[datetime] = None,
        allow_pre_market: bool = False,
        allow_after_hours: bool = False
    ) -> Tuple[bool, MarketPhase, str]:
        """
        Check if trading is currently allowed
        
        Args:
            current_time: Time to check (defaults to now in KST)
            allow_pre_market: Allow orders during pre-market hours
            allow_after_hours: Allow orders during after-hours trading
        
        Returns:
            Tuple of (is_allowed, current_phase, reason)
        """
        if current_time is None:
            current_time = datetime.now(tz=ZoneInfo("Asia/Seoul"))
        
        # Check if weekend
        if current_time.weekday() >= 5:  # Saturday=5, Sunday=6
            return False, MarketPhase.WEEKEND, "Market is closed on weekends"
        
        # Check if holiday (basic check - extend with actual holiday calendar)
        if self._is_holiday(current_time):
            return False, MarketPhase.HOLIDAY, "Market is closed for holiday"
        
        # Get current time of day
        current_tod = current_time.time()
        
        # Pre-market hours (08:00 - 09:00)
        if self.PRE_MARKET_START <= current_tod < self.PRE_MARKET_END:
            if allow_pre_market:
                return True, MarketPhase.PRE_OPEN, "Pre-market trading allowed"
            else:
                return False, MarketPhase.PRE_OPEN, \
                    "Market is in pre-market phase (08:00-09:00). Regular trading starts at 09:00 KST"
        
        # Regular trading hours (09:00 - 15:30)
        if self.REGULAR_OPEN <= current_tod < self.REGULAR_CLOSE:
            # Check if in closing auction (15:20-15:30)
            if self.CLOSING_AUCTION_START <= current_tod < self.CLOSING_AUCTION_END:
                return True, MarketPhase.CLOSING_AUCTION, "Closing auction period (limit orders only)"
            return True, MarketPhase.REGULAR, "Regular trading hours"
        
        # After-hours trading (15:30 - 16:00)
        if self.REGULAR_CLOSE <= current_tod < self.AFTER_HOURS_END:
            if allow_after_hours:
                return True, MarketPhase.AFTER_HOURS, "After-hours trading allowed (limit orders only)"
            else:
                return False, MarketPhase.AFTER_HOURS, \
                    "Market is in after-hours phase (15:30-16:00). Regular trading ended at 15:30 KST"
        
        # Market is closed
        if current_tod < self.PRE_MARKET_START:
            return False, MarketPhase.CLOSED, \
                f"Market opens at 09:00 KST (pre-market at 08:00). Current time: {current_tod.strftime('%H:%M:%S')}"
        else:
            return False, MarketPhase.CLOSED, \
                f"Market closed at 15:30 KST (after-hours until 16:00). Current time: {current_tod.strftime('%H:%M:%S')}"
    
    def get_next_trading_time(self, current_time: Optional[datetime] = None) -> datetime:
        """
        Calculate the next regular trading session start time
        
        Args:
            current_time: Reference time (defaults to now)
        
        Returns:
            Datetime of next market open (09:00 KST)
        """
        if current_time is None:
            current_time = datetime.now(tz=ZoneInfo("Asia/Seoul"))
        
        # If before market open today, return today's open
        if current_time.time() < self.REGULAR_OPEN:
            next_open = current_time.replace(
                hour=self.REGULAR_OPEN.hour,
                minute=self.REGULAR_OPEN.minute,
                second=0,
                microsecond=0
            )
            # Check if today is weekend/holiday
            if current_time.weekday() < 5 and not self._is_holiday(current_time):
                return next_open
        
        # Otherwise, find next weekday
        next_day = current_time.replace(
            hour=self.REGULAR_OPEN.hour,
            minute=self.REGULAR_OPEN.minute,
            second=0,
            microsecond=0
        )
        
        # Skip to next day
        from datetime import timedelta
        next_day += timedelta(days=1)
        
        # Skip weekends
        while next_day.weekday() >= 5:
            next_day += timedelta(days=1)
        
        # Skip holidays (basic check)
        while self._is_holiday(next_day):
            next_day += timedelta(days=1)
            # Skip weekends again if we land on one
            while next_day.weekday() >= 5:
                next_day += timedelta(days=1)
        
        return next_day
    
    def _is_holiday(self, dt: datetime) -> bool:
        """
        Check if given date is a Korean market holiday.
        
        Covers both fixed (solar) holidays and lunar-calendar holidays
        (Seollal, Chuseok, Buddha's Birthday) using a pre-computed lookup table.
        
        Args:
            dt: Date to check
        
        Returns:
            True if holiday
        """
        # Fixed holidays (solar calendar)
        month, day = dt.month, dt.day
        
        fixed_holidays = [
            (1, 1),   # New Year's Day (신정)
            (3, 1),   # Independence Movement Day (삼일절)
            (5, 5),   # Children's Day (어린이날)
            (6, 6),   # Memorial Day (현충일)
            (8, 15),  # Liberation Day (광복절)
            (10, 3),  # National Foundation Day (개천절)
            (10, 9),  # Hangul Day (한글날)
            (12, 25), # Christmas (크리스마스)
        ]
        
        if (month, day) in fixed_holidays:
            logger.info(f"Fixed holiday detected: {dt.date()}")
            return True
        
        # Lunar-calendar holidays (Seollal 3일, Chuseok 3일, Buddha's Birthday)
        check_date = dt.date() if isinstance(dt, datetime) else dt
        if check_date in self._lunar_holidays:
            logger.info(f"Lunar holiday detected: {check_date}")
            return True
        
        return False
    
    @staticmethod
    def _build_lunar_holiday_table() -> Set[date]:
        """
        Build a lookup table of Korean lunar-calendar holidays.
        
        Since lunar calendar conversion requires either an external library or
        astronomical calculations, we use a pre-computed table of Gregorian dates
        for the major lunar holidays from 2024 to 2035.
        
        Source: Korean Astronomy and Space Science Institute (KASI) published dates.
        
        Holidays included:
        - 설날 (Seollal / Lunar New Year): 3 days (전날, 당일, 다음날)
        - 추석 (Chuseok): 3 days (전날, 당일, 다음날)
        - 석가탄신일 (Buddha's Birthday): 1 day
        
        Returns:
            Set of date objects for all lunar holidays
        """
        holidays: Set[date] = set()
        
        # Format: year -> (seollal_dates, chuseok_dates, buddha_birthday)
        lunar_data = {
            2024: {
                "seollal": [(2, 9), (2, 10), (2, 11)],       # 설날 Feb 10
                "chuseok": [(9, 16), (9, 17), (9, 18)],      # 추석 Sep 17
                "buddha": [(5, 15)],                           # 석가탄신일
            },
            2025: {
                "seollal": [(1, 28), (1, 29), (1, 30)],       # 설날 Jan 29
                "chuseok": [(10, 5), (10, 6), (10, 7)],       # 추석 Oct 6
                "buddha": [(5, 5)],                            # 석가탄신일 (어린이날과 겹침)
            },
            2026: {
                "seollal": [(2, 16), (2, 17), (2, 18)],       # 설날 Feb 17
                "chuseok": [(9, 24), (9, 25), (9, 26)],       # 추석 Sep 25
                "buddha": [(5, 24)],
            },
            2027: {
                "seollal": [(2, 5), (2, 6), (2, 7)],          # 설날 Feb 6
                "chuseok": [(9, 14), (9, 15), (9, 16)],       # 추석 Sep 15
                "buddha": [(5, 13)],
            },
            2028: {
                "seollal": [(1, 25), (1, 26), (1, 27)],       # 설날 Jan 26
                "chuseok": [(10, 2), (10, 3), (10, 4)],       # 추석 Oct 3
                "buddha": [(5, 2)],
            },
            2029: {
                "seollal": [(2, 12), (2, 13), (2, 14)],       # 설날 Feb 13
                "chuseok": [(9, 21), (9, 22), (9, 23)],       # 추석 Sep 22
                "buddha": [(5, 20)],
            },
            2030: {
                "seollal": [(2, 2), (2, 3), (2, 4)],          # 설날 Feb 3
                "chuseok": [(9, 11), (9, 12), (9, 13)],       # 추석 Sep 12
                "buddha": [(5, 9)],
            },
            2031: {
                "seollal": [(1, 22), (1, 23), (1, 24)],       # 설날 Jan 23
                "chuseok": [(9, 30), (10, 1), (10, 2)],       # 추석 Oct 1
                "buddha": [(5, 28)],
            },
            2032: {
                "seollal": [(2, 10), (2, 11), (2, 12)],       # 설날 Feb 11
                "chuseok": [(9, 18), (9, 19), (9, 20)],       # 추석 Sep 19
                "buddha": [(5, 16)],
            },
            2033: {
                "seollal": [(1, 30), (1, 31), (2, 1)],        # 설날 Jan 31
                "chuseok": [(9, 7), (9, 8), (9, 9)],          # 추석 Sep 8
                "buddha": [(5, 6)],
            },
            2034: {
                "seollal": [(2, 18), (2, 19), (2, 20)],       # 설날 Feb 19
                "chuseok": [(9, 26), (9, 27), (9, 28)],       # 추석 Sep 27
                "buddha": [(5, 25)],
            },
            2035: {
                "seollal": [(2, 7), (2, 8), (2, 9)],          # 설날 Feb 8
                "chuseok": [(9, 15), (9, 16), (9, 17)],       # 추석 Sep 16
                "buddha": [(5, 15)],
            },
        }
        
        for year, events in lunar_data.items():
            for event_dates in events.values():
                for m, d in event_dates:
                    holidays.add(date(year, m, d))
        
        return holidays
    
    def get_market_status(self, current_time: Optional[datetime] = None) -> dict:
        """
        Get comprehensive market status information
        
        Args:
            current_time: Time to check (defaults to now)
        
        Returns:
            Dictionary with market status details
        """
        if current_time is None:
            current_time = datetime.now(tz=ZoneInfo("Asia/Seoul"))
        
        is_allowed, phase, reason = self.is_trading_allowed(current_time)
        next_open = self.get_next_trading_time(current_time)
        
        return {
            "is_open": is_allowed,
            "current_phase": phase.value,
            "reason": reason,
            "current_time": current_time.isoformat(),
            "next_open": next_open.isoformat(),
            "regular_hours": {
                "open": "09:00 KST",
                "close": "15:30 KST"
            },
            "extended_hours": {
                "pre_market": "08:00-09:00 KST",
                "after_hours": "15:30-16:00 KST"
            }
        }


# Global singleton instance
_market_hours_service: Optional[MarketHoursService] = None


def get_market_hours_service() -> MarketHoursService:
    """Get singleton instance of MarketHoursService"""
    global _market_hours_service
    if _market_hours_service is None:
        _market_hours_service = MarketHoursService()
    return _market_hours_service
