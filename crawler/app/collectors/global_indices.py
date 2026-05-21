"""
Global Indices Crawler

?외 주요 지?? ?물, ?자??가격을 ?집?니??

?집 ???
- ?스???물 (NQ Futures)
- S&P 500 ?물 (ES Futures)
- ?우존스 ?물 (YM Futures)
- ?(Gold)
- ? (Silver)
- ?유 (Crude Oil - WTI, Brent)
- 비트코인 (Bitcoin)
- ?러 ?덱??(DXY)

?이???스:
- Yahoo Finance API (yfinance)
- 무료, ?시? ?정??
"""

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from enum import Enum
from shared.core.timezone import KST

try:
    import yfinance as yf
except ImportError:
    yf = None

from shared.core.logger import get_logger

logger = get_logger(__name__)


class IndexType(Enum):
    """(docstring)"""
    FUTURES = "futures"  # ?물
    COMMODITY = "commodity"  # ?자??
    CURRENCY = "currency"  # ?화
    CRYPTO = "crypto"  # ?호?폐
    INDEX = "index"  # 지??


@dataclass
class GlobalIndex:
    """(docstring)"""
    symbol: str  # ?커 ?볼
    name: str  # ?름
    index_type: IndexType  # ?형
    market: str  # ?장 (US, EU, ASIA ??
    
    # Yahoo Finance ?커
    yahoo_symbol: str = ""
    
    def __post_init__(self):
        if not self.yahoo_symbol:
            self.yahoo_symbol = self.symbol


# 주요 글로벌 지???의
GLOBAL_INDICES = {
    # 미국 ?물
    "NQ": GlobalIndex("NQ", "NASDAQ Futures", IndexType.FUTURES, "US", "NQ=F"),
    "ES": GlobalIndex("ES", "S&P 500 Futures", IndexType.FUTURES, "US", "ES=F"),
    "YM": GlobalIndex("YM", "Dow Jones Futures", IndexType.FUTURES, "US", "YM=F"),
    "RTY": GlobalIndex("RTY", "Russell 2000 Futures", IndexType.FUTURES, "US", "RTY=F"),
    
    # 주요 지??
    "SPX": GlobalIndex("SPX", "S&P 500", IndexType.INDEX, "US", "^GSPC"),
    "DJI": GlobalIndex("DJI", "Dow Jones", IndexType.INDEX, "US", "^DJI"),
    "IXIC": GlobalIndex("IXIC", "NASDAQ Composite", IndexType.INDEX, "US", "^IXIC"),
    "VIX": GlobalIndex("VIX", "Volatility Index", IndexType.INDEX, "US", "^VIX"),
    
    # ?자??
    "GC": GlobalIndex("GC", "Gold Futures", IndexType.COMMODITY, "US", "GC=F"),
    "SI": GlobalIndex("SI", "Silver Futures", IndexType.COMMODITY, "US", "SI=F"),
    "CL": GlobalIndex("CL", "Crude Oil WTI", IndexType.COMMODITY, "US", "CL=F"),
    "BZ": GlobalIndex("BZ", "Brent Crude Oil", IndexType.COMMODITY, "EU", "BZ=F"),
    "NG": GlobalIndex("NG", "Natural Gas", IndexType.COMMODITY, "US", "NG=F"),
    
    # ?화
    "DXY": GlobalIndex("DXY", "US Dollar Index", IndexType.CURRENCY, "US", "DX-Y.NYB"),
    "EURUSD": GlobalIndex("EURUSD", "EUR/USD", IndexType.CURRENCY, "FX", "EURUSD=X"),
    "USDJPY": GlobalIndex("USDJPY", "USD/JPY", IndexType.CURRENCY, "FX", "JPY=X"),
    "GBPUSD": GlobalIndex("GBPUSD", "GBP/USD", IndexType.CURRENCY, "FX", "GBPUSD=X"),
    
    # ?호?폐
    "BTC": GlobalIndex("BTC", "Bitcoin", IndexType.CRYPTO, "CRYPTO", "BTC-USD"),
    "ETH": GlobalIndex("ETH", "Ethereum", IndexType.CRYPTO, "CRYPTO", "ETH-USD"),
}


@dataclass
class IndexPrice:
    """(docstring)"""
    symbol: str
    name: str
    index_type: IndexType
    
    # 가??보
    price: Decimal
    change: Decimal  # 변동금액
    change_percent: float  # 변동률 (%)
    
    # OHLCV
    open: Optional[Decimal] = None
    high: Optional[Decimal] = None
    low: Optional[Decimal] = None
    volume: Optional[float] = None
    
    # 메타데이터
    timestamp: Optional[datetime] = None
    market_status: str = "unknown"  # open, closed, pre-market, after-hours
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(KST)
        for field_name in ("price", "change", "open", "high", "low"):
            val = getattr(self, field_name)
            if val is not None and not isinstance(val, Decimal):
                setattr(self, field_name, Decimal(str(val)))


@dataclass
class GlobalIndexConfig:
    """(docstring)"""
    # ?집 ???
    target_symbols: List[str] = None
    
    # ?집 주기
    check_interval_seconds: int = 60  # 1?
    
    # ?러 처리
    max_retries: int = 3
    retry_delay: int = 5
    
    def __post_init__(self):
        if self.target_symbols is None:
            # 기본: 주요 ?물 + 지??
            self.target_symbols = [
                "NQ", "ES", "YM",  # 미국 ?물
                "SPX", "DJI", "IXIC", "VIX",  # 지??
                "GC", "CL",  # ? ?유
                "DXY",  # ?러
                "BTC",  # 비트코인
            ]


class YahooFinanceClient:
    """(docstring)"""
    
    def __init__(self):
        """(docstring)"""
        if yf is None:
            raise ImportError(
                "yfinance not installed. "
                "Install with: pip install yfinance"
            )
        
        # ?계
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
    
    async def fetch_price(
        self,
        symbol: str,
        index_info: GlobalIndex,
    ) -> Optional[IndexPrice]:
        """
        가?조회
        
        Args:
            symbol: ?볼
            index_info: 지???보
        
        Returns:
            가??이??
        """
        self.total_requests += 1
        
        try:
            # yfinance???기 API???executor?서 ?행
            loop = asyncio.get_event_loop()
            ticker = await loop.run_in_executor(
                None,
                yf.Ticker,
                index_info.yahoo_symbol,
            )
            
            # 최신 ?이??조회
            info = await loop.run_in_executor(
                None,
                lambda: ticker.info,
            )
            
            # 가?추출
            price = info.get("regularMarketPrice") or info.get("currentPrice")
            previous_close = info.get("regularMarketPreviousClose") or info.get("previousClose")
            
            if price is None or previous_close is None:
                logger.warning(f"No price data for {symbol}")
                self.failed_requests += 1
                return None
            
            # 변??계산
            change = price - previous_close
            change_percent = (change / previous_close) * 100
            
            # ?장 ?태
            market_state = info.get("marketState", "unknown")
            
            self.successful_requests += 1
            
            return IndexPrice(
                symbol=symbol,
                name=index_info.name,
                index_type=index_info.index_type,
                price=price,
                change=change,
                change_percent=change_percent,
                open=info.get("regularMarketOpen") or info.get("open"),
                high=info.get("regularMarketDayHigh") or info.get("dayHigh"),
                low=info.get("regularMarketDayLow") or info.get("dayLow"),
                volume=info.get("regularMarketVolume") or info.get("volume"),
                market_status=market_state,
            )
        
        except Exception as e:
            self.failed_requests += 1
            logger.error(f"Fetch price error for {symbol}: {e}")
            return None
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        success_rate = (
            (self.successful_requests / self.total_requests * 100)
            if self.total_requests > 0
            else 0.0
        )
        
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": success_rate,
        }


class GlobalIndexCrawler:
    """(docstring)"""
    
    def __init__(
        self,
        config: GlobalIndexConfig,
        callback: Optional[callable] = None,
    ):
        """
        Args:
            config: ?정
            callback: 가??데?트 콜백
        """
        self.config = config
        self.callback = callback
        self.client = YahooFinanceClient()
        
        # ?롤??태
        self.is_running = False
        self.last_check_time: Optional[datetime] = None
        
        # 최신 가?캐시
        self.latest_prices: Dict[str, IndexPrice] = {}
        
        # ?계
        self.total_checks = 0
        self.total_updates = 0
    
    async def start(self):
        """(docstring)"""
        self.is_running = True
        
        logger.info("Global Index Crawler started")
        
        while self.is_running:
            try:
                await self._fetch_all_indices()
                
                # ??
                await asyncio.sleep(self.config.check_interval_seconds)
            
            except Exception as e:
                logger.error(f"Crawler error: {e}")
                await asyncio.sleep(60)
    
    async def stop(self):
        """(docstring)"""
        self.is_running = False
        logger.info("Global Index Crawler stopped")
    
    async def _fetch_all_indices(self):
        """(docstring)"""
        self.total_checks += 1
        
        tasks = []
        
        for symbol in self.config.target_symbols:
            if symbol not in GLOBAL_INDICES:
                logger.warning(f"Unknown symbol: {symbol}")
                continue
            
            index_info = GLOBAL_INDICES[symbol]
            tasks.append(self.client.fetch_price(symbol, index_info))
        
        # 병렬 조회
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 결과 처리
        for price_data in results:
            if isinstance(price_data, Exception):
                logger.error(f"Fetch error: {price_data}")
                continue
            
            if price_data is None:
                continue
            
            # 캐시 ?데?트
            self.latest_prices[price_data.symbol] = price_data
            self.total_updates += 1
            
            # 콜백 ?출
            if self.callback:
                try:
                    if asyncio.iscoroutinefunction(self.callback):
                        await self.callback(price_data)
                    else:
                        self.callback(price_data)
                
                except Exception as e:
                    logger.error(f"Callback error: {e}")
        
        self.last_check_time = datetime.now(KST)
        
        logger.info(
            f"Fetched {len([r for r in results if isinstance(r, IndexPrice)])} "
            f"/ {len(tasks)} indices"
        )
    
    async def fetch_once(self) -> Dict[str, IndexPrice]:
        """
        ??번만 조회 (?스?용)
        
        Returns:
            ?볼?가??이??
        """
        await self._fetch_all_indices()
        return self.latest_prices.copy()
    
    def get_latest_price(self, symbol: str) -> Optional[IndexPrice]:
        """(docstring)"""
        return self.latest_prices.get(symbol)
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        return {
            "is_running": self.is_running,
            "last_check_time": self.last_check_time,
            "total_checks": self.total_checks,
            "total_updates": self.total_updates,
            "cached_symbols": list(self.latest_prices.keys()),
            "client_statistics": self.client.get_statistics(),
        }


def create_global_index_crawler(
    target_symbols: Optional[List[str]] = None,
    check_interval_seconds: int = 60,
    callback: Optional[callable] = None,
) -> GlobalIndexCrawler:
    """
    글로벌 지???롤???성 (?토??수)
    
    Args:
        target_symbols: ?집 ????볼
        check_interval_seconds: 체크 주기
        callback: 가??데?트 콜백
    
    Returns:
        GlobalIndexCrawler
    """
    config = GlobalIndexConfig(
        target_symbols=target_symbols,
        check_interval_seconds=check_interval_seconds,
    )
    
    return GlobalIndexCrawler(
        config=config,
        callback=callback,
    )
