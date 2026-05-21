"""
Market Status Service
시장 상태 세분화 및 정밀한 거래 시간 관리
KIS API를 통해 실제 휴장일 데이터를 조회하여 정확한 시장 상태 제공
"""
import asyncio
import concurrent.futures
from datetime import datetime, time, timedelta
from enum import Enum
from typing import Optional, Dict, Any
from functools import lru_cache
from zoneinfo import ZoneInfo
from pydantic import BaseModel, ConfigDict, Field
import pandas as pd

from shared.core.logger import get_logger
from shared.clients.kis.functions.domestic_stock_functions import chk_holiday

logger = get_logger(__name__)

# Thread pool for running sync KIS calls without blocking event loop
_KIS_THREAD_POOL = concurrent.futures.ThreadPoolExecutor(
    max_workers=1, thread_name_prefix="kis-holiday"
)


class MarketPhase(str, Enum):
    """
    Market trading phase (CANONICAL definition).
    All other modules MUST import from here. Do NOT redefine.
    """
    CLOSED = "CLOSED"  # 장 마감 (휴장)
    PRE_OPEN = "PRE_OPEN"  # 장전 시간외
    CALL_AUCTION = "CALL_AUCTION"  # 동시호가
    REGULAR = "REGULAR"  # 정규장
    CLOSING_AUCTION = "CLOSING_AUCTION"  # 장마감 동시호가
    AFTER_HOURS = "AFTER_HOURS"  # 시간외 (장 종료 후)
    HALTED = "HALTED"  # 거래 정지
    WEEKEND = "WEEKEND"  # 주말
    HOLIDAY = "HOLIDAY"  # 공휴일


class MarketType(str, Enum):
    """Market type"""
    KOSPI = "KOSPI"
    KOSDAQ = "KOSDAQ"
    KONEX = "KONEX"


class MarketStatusResponse(BaseModel):
    """Market status response"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "market_type": "KOSPI",
                "current_phase": "REGULAR",
                "is_trading": True,
                "is_open": True,
                "current_time": "2024-01-01T10:30:00",
                "market_date": "20240101",
                "phase_start_time": "09:00:00",
                "phase_end_time": "15:30:00",
                "next_phase": "CLOSING_AUCTION",
                "next_phase_time": "15:20:00",
                "message": "정규장 거래 중",
                "can_place_orders": True,
                "can_cancel_orders": True
            }
        },
    )

    market_type: MarketType = Field(..., description="Market type (KOSPI/KOSDAQ/KONEX)")
    current_phase: MarketPhase = Field(..., description="Current market phase")
    is_trading: bool = Field(..., description="Whether trading is currently active")
    is_open: bool = Field(..., description="Whether market is open today")
    
    # Timing information
    current_time: datetime = Field(..., description="Current time")
    market_date: str = Field(..., description="Current market date (YYYYMMDD)")
    
    # Phase details
    phase_start_time: Optional[time] = Field(None, description="Current phase start time")
    phase_end_time: Optional[time] = Field(None, description="Current phase end time")
    next_phase: Optional[MarketPhase] = Field(None, description="Next market phase")
    next_phase_time: Optional[time] = Field(None, description="Next phase start time")
    
    # Additional info
    message: str = Field(..., description="Human-readable status message")
    can_place_orders: bool = Field(..., description="Whether orders can be placed")
    can_cancel_orders: bool = Field(..., description="Whether orders can be cancelled")


class MarketSchedule:
    """
    Market trading schedule for KRX (Korea Exchange)
    한국거래소 거래 시간표
    """
    
    # KOSPI & KOSDAQ Regular Trading Hours
    PRE_OPEN_START = time(8, 0, 0)  # 08:00 - 장전 시간외 시작
    PRE_OPEN_END = time(8, 30, 0)  # 08:30 - 장전 시간외 종료
    
    CALL_AUCTION_START = time(8, 30, 0)  # 08:30 - 동시호가 시작
    CALL_AUCTION_END = time(9, 0, 0)  # 09:00 - 동시호가 종료
    
    REGULAR_START = time(9, 0, 0)  # 09:00 - 정규장 시작
    REGULAR_END = time(15, 30, 0)  # 15:30 - 정규장 종료
    
    CLOSING_AUCTION_START = time(15, 20, 0)  # 15:20 - 장마감 동시호가 시작
    CLOSING_AUCTION_END = time(15, 30, 0)  # 15:30 - 장마감 동시호가 종료
    
    AFTER_HOURS_START = time(15, 40, 0)  # 15:40 - 시간외 단일가 시작
    AFTER_HOURS_END = time(16, 0, 0)  # 16:00 - 시간외 종료
    
    @classmethod
    def get_phase(cls, current_time: datetime) -> MarketPhase:
        """
        Determine market phase based on current time
        
        Args:
            current_time: Current datetime
        
        Returns:
            Current market phase
        """
        # Check if weekend
        if current_time.weekday() >= 5:  # Saturday=5, Sunday=6
            return MarketPhase.CLOSED
        
        t = current_time.time()
        
        # Check each trading phase
        if cls.PRE_OPEN_START <= t < cls.PRE_OPEN_END:
            return MarketPhase.PRE_OPEN
        
        elif cls.CALL_AUCTION_START <= t < cls.CALL_AUCTION_END:
            return MarketPhase.CALL_AUCTION
        
        elif cls.REGULAR_START <= t < cls.CLOSING_AUCTION_START:
            return MarketPhase.REGULAR
        
        elif cls.CLOSING_AUCTION_START <= t < cls.CLOSING_AUCTION_END:
            return MarketPhase.CLOSING_AUCTION
        
        elif cls.AFTER_HOURS_START <= t < cls.AFTER_HOURS_END:
            return MarketPhase.AFTER_HOURS
        
        else:
            return MarketPhase.CLOSED
    
    @classmethod
    def get_next_phase(cls, current_phase: MarketPhase) -> tuple[Optional[MarketPhase], Optional[time]]:
        """
        Get next market phase and its start time
        
        Returns:
            Tuple of (next_phase, start_time) or (None, None) if market closed
        """
        phase_transitions = {
            MarketPhase.CLOSED: (MarketPhase.PRE_OPEN, cls.PRE_OPEN_START),
            MarketPhase.PRE_OPEN: (MarketPhase.CALL_AUCTION, cls.CALL_AUCTION_START),
            MarketPhase.CALL_AUCTION: (MarketPhase.REGULAR, cls.REGULAR_START),
            MarketPhase.REGULAR: (MarketPhase.CLOSING_AUCTION, cls.CLOSING_AUCTION_START),
            MarketPhase.CLOSING_AUCTION: (MarketPhase.AFTER_HOURS, cls.AFTER_HOURS_START),
            MarketPhase.AFTER_HOURS: (MarketPhase.CLOSED, None),
            MarketPhase.HALTED: (None, None),
        }
        
        return phase_transitions.get(current_phase, (None, None))
    
    @classmethod
    def get_phase_times(cls, phase: MarketPhase) -> tuple[Optional[time], Optional[time]]:
        """
        Get start and end times for a given phase
        
        Returns:
            Tuple of (start_time, end_time)
        """
        phase_times = {
            MarketPhase.PRE_OPEN: (cls.PRE_OPEN_START, cls.PRE_OPEN_END),
            MarketPhase.CALL_AUCTION: (cls.CALL_AUCTION_START, cls.CALL_AUCTION_END),
            MarketPhase.REGULAR: (cls.REGULAR_START, cls.REGULAR_END),
            MarketPhase.CLOSING_AUCTION: (cls.CLOSING_AUCTION_START, cls.CLOSING_AUCTION_END),
            MarketPhase.AFTER_HOURS: (cls.AFTER_HOURS_START, cls.AFTER_HOURS_END),
            MarketPhase.CLOSED: (None, None),
            MarketPhase.HALTED: (None, None),
        }
        
        return phase_times.get(phase, (None, None))


class MarketStatusService:
    """
    Market status service
    시장 상태를 세밀하게 판단하고 거래 가능 여부를 제공
    KIS API를 통해 실시간 휴장일 정보를 가져와 정확한 시장 상태 제공
    """
    
    # Holiday cache (updated daily via KIS API)
    # 휴장일 캐시 - KIS API를 통해 일일 업데이트
    _holiday_cache: Dict[str, bool] = {}
    _holiday_cache_date: Optional[str] = None
    
    @classmethod
    def _fetch_holidays_from_kis(cls, bass_dt: str) -> Dict[str, bool]:
        """
        Fetch holiday information from KIS API
        KIS 국내휴장일조회 API를 통해 휴장일 정보를 가져옴

        Runs the sync KIS call in a thread pool so it doesn't block the
        asyncio event loop.  Does NOT use ``@lru_cache`` -- the result is
        cached manually in ``_holiday_cache`` so failed calls aren't
        permanently cached.

        Args:
            bass_dt: Base date (YYYYMMDD)

        Returns:
            Dictionary mapping date strings to holiday status
        """
        def _sync_fetch() -> Dict[str, bool]:
            try:
                df = chk_holiday(bass_dt=bass_dt)

                if df.empty:
                    logger.warning("KIS holiday check returned empty data")
                    return {}

                holiday_dict = {}
                for _, row in df.iterrows():
                    date_str = str(row.get('bass_dt', ''))
                    open_yn = str(row.get('opnd_yn', 'Y'))
                    holiday_dict[date_str] = (open_yn != 'Y')

                logger.info(
                    "Fetched holidays from KIS API",
                    base_date=bass_dt,
                    total_dates=len(holiday_dict),
                    holiday_count=sum(1 for v in holiday_dict.values() if v)
                )
                return holiday_dict
            except Exception as e:
                logger.error(
                    "Failed to fetch holidays from KIS API",
                    error=str(e),
                    bass_dt=bass_dt
                )
                return {}

        try:
            # Run sync call in thread pool to avoid blocking event loop
            loop = None
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                pass

            if loop and loop.is_running():
                future = _KIS_THREAD_POOL.submit(_sync_fetch)
                # Non-blocking with short timeout -- holiday data is not critical
                return future.result(timeout=10)
            else:
                return _sync_fetch()
        except concurrent.futures.TimeoutError:
            logger.warning("KIS holiday fetch timed out after 10s")
            return {}
        except Exception as e:
            logger.error("Holiday fetch error: %s", e)
            return {}
    
    @classmethod
    def _is_holiday(cls, date_str: str) -> bool:
        """
        Check if given date is a holiday using KIS API data
        
        Args:
            date_str: Date string (YYYYMMDD)
        
        Returns:
            True if holiday, False otherwise
        """
        # Refresh cache daily
        today = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y%m%d")
        
        if cls._holiday_cache_date != today or not cls._holiday_cache:
            try:
                # Fetch fresh holiday data from KIS
                cls._holiday_cache = cls._fetch_holidays_from_kis(bass_dt=today)
                cls._holiday_cache_date = today
                
                logger.info("Holiday cache refreshed", cache_date=today)
            except Exception as e:
                logger.error("Failed to refresh holiday cache", error=str(e))
                # Keep existing cache on error
        
        # Check cache first
        if date_str in cls._holiday_cache:
            return cls._holiday_cache[date_str]
        
        # Fallback to hardcoded holidays if not in cache
        return date_str in cls.HOLIDAYS_FALLBACK
    
    # Fallback holiday calendar (used when KIS API is unavailable)
    # KIS API 실패 시 사용할 하드코딩된 휴장일 목록
    # Includes statutory public holidays + substitute holidays (대체공휴일)
    HOLIDAYS_FALLBACK = {
        # -- 2024 ----------------------------------------
        "20240101",  # New Year
        "20240209",  # Lunar New Year's Eve
        "20240210",  # Lunar New Year
        "20240211",  # Lunar New Year Holiday
        "20240301",  # Independence Movement Day
        "20240410",  # Election Day
        "20240501",  # Labor Day
        "20240505",  # Children's Day
        "20240506",  # Children's Day (substitute)
        "20240606",  # Memorial Day
        "20240815",  # Liberation Day
        "20240916",  # Chuseok Eve
        "20240917",  # Chuseok
        "20240918",  # Chuseok Holiday
        "20241003",  # National Foundation Day
        "20241009",  # Hangeul Day
        "20241225",  # Christmas
        "20241231",  # New Year's Eve (half day)
        # -- 2025 ----------------------------------------
        "20250101",  # New Year
        "20250128",  # Lunar New Year's Eve (Seollal)
        "20250129",  # Lunar New Year
        "20250130",  # Day after Lunar New Year
        "20250301",  # Independence Movement Day (Sat)
        "20250303",  # Independence Movement Day (substitute, Mon)
        "20250501",  # Labor Day
        "20250505",  # Children's Day / Buddha's Birthday
        "20250506",  # Substitute holiday (Buddha's Birthday overlap)
        "20250606",  # Memorial Day
        "20250815",  # Liberation Day
        "20251005",  # Chuseok Eve (Sun)
        "20251006",  # Chuseok
        "20251007",  # Day after Chuseok
        "20251008",  # Chuseok (substitute, Wed)
        "20251009",  # Hangeul Day
        "20251003",  # National Foundation Day
        "20251225",  # Christmas
        # -- 2026 ----------------------------------------
        "20260101",  # New Year
        "20260216",  # Lunar New Year's Eve
        "20260217",  # Lunar New Year
        "20260218",  # Day after Lunar New Year
        "20260301",  # Independence Movement Day (Sun)
        "20260302",  # Independence Movement Day (substitute, Mon)
        "20260501",  # Labor Day
        "20260505",  # Children's Day
        "20260524",  # Buddha's Birthday (Sun)
        "20260525",  # Buddha's Birthday (substitute, Mon)
        "20260606",  # Memorial Day (Sat)
        "20260608",  # Memorial Day (substitute, Mon)
        "20260815",  # Liberation Day (Sat)
        "20260817",  # Liberation Day (substitute, Mon)
        "20260924",  # Chuseok Eve
        "20260925",  # Chuseok
        "20260926",  # Day after Chuseok (Sat)
        "20260928",  # Chuseok (substitute, Mon)
        "20261003",  # National Foundation Day (Sat)
        "20261005",  # National Foundation Day (substitute, Mon)
        "20261009",  # Hangeul Day
        "20261225",  # Christmas
    }
    
    @classmethod
    def get_market_status(
        cls,
        market_type: MarketType = MarketType.KOSPI,
        current_time: Optional[datetime] = None
    ) -> MarketStatusResponse:
        """
        Get current market status
        KIS API를 통해 실제 휴장일 정보를 조회하여 정확한 시장 상태 제공
        
        Args:
            market_type: Market type (KOSPI/KOSDAQ/KONEX)
            current_time: Current time (default: now)
        
        Returns:
            Detailed market status
        """
        if current_time is None:
            current_time = datetime.now(ZoneInfo("Asia/Seoul"))
        
        # Check if holiday using KIS API
        market_date = current_time.strftime("%Y%m%d")
        is_holiday = cls._is_holiday(market_date)
        
        # Check if weekend
        is_weekend = current_time.weekday() >= 5
        
        # Determine market phase
        if is_holiday or is_weekend:
            current_phase = MarketPhase.CLOSED
            is_open = False
        else:
            current_phase = MarketSchedule.get_phase(current_time)
            is_open = True
        
        # Determine if trading is active
        is_trading = current_phase in [
            MarketPhase.REGULAR,
            MarketPhase.CALL_AUCTION,
            MarketPhase.CLOSING_AUCTION
        ]
        
        # Get phase times
        phase_start, phase_end = MarketSchedule.get_phase_times(current_phase)
        
        # Get next phase
        next_phase, next_phase_time = MarketSchedule.get_next_phase(current_phase)
        
        # Determine order capabilities
        can_place_orders = current_phase in [
            MarketPhase.PRE_OPEN,
            MarketPhase.CALL_AUCTION,
            MarketPhase.REGULAR,
            MarketPhase.CLOSING_AUCTION,
            MarketPhase.AFTER_HOURS
        ]
        
        can_cancel_orders = current_phase in [
            MarketPhase.PRE_OPEN,
            MarketPhase.CALL_AUCTION,
            MarketPhase.REGULAR,
            MarketPhase.AFTER_HOURS
        ]
        
        # Generate message
        message = cls._generate_status_message(current_phase, is_holiday, is_weekend)
        
        return MarketStatusResponse(
            market_type=market_type,
            current_phase=current_phase,
            is_trading=is_trading,
            is_open=is_open,
            current_time=current_time,
            market_date=market_date,
            phase_start_time=phase_start,
            phase_end_time=phase_end,
            next_phase=next_phase,
            next_phase_time=next_phase_time,
            message=message,
            can_place_orders=can_place_orders,
            can_cancel_orders=can_cancel_orders
        )
    
    @classmethod
    def _generate_status_message(
        cls,
        phase: MarketPhase,
        is_holiday: bool,
        is_weekend: bool
    ) -> str:
        """Generate human-readable status message"""
        
        if is_holiday:
            return "휴장 (공휴일)"
        
        if is_weekend:
            return "휴장 (주말)"
        
        messages = {
            MarketPhase.CLOSED: "장 마감",
            MarketPhase.PRE_OPEN: "장전 시간외 거래",
            MarketPhase.CALL_AUCTION: "동시호가 진행 중",
            MarketPhase.REGULAR: "정규장 거래 중",
            MarketPhase.CLOSING_AUCTION: "장마감 동시호가 진행 중",
            MarketPhase.AFTER_HOURS: "시간외 단일가 거래",
            MarketPhase.HALTED: "거래 정지",
        }
        
        return messages.get(phase, "알 수 없음")
    
    @classmethod
    def is_market_open(cls, current_time: Optional[datetime] = None) -> bool:
        """
        Quick check if market is open
        
        Returns:
            True if market is open (any trading phase)
        """
        status = cls.get_market_status(current_time=current_time)
        return status.is_open and status.current_phase != MarketPhase.CLOSED
    
    @classmethod
    def can_trade_now(cls, current_time: Optional[datetime] = None) -> bool:
        """
        Quick check if trading is currently possible
        
        Returns:
            True if in active trading phase
        """
        status = cls.get_market_status(current_time=current_time)
        return status.is_trading
