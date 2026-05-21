"""
Fetch Market Data Use Case
Retrieve and process market data from KIS API
"""
from typing import List, Optional
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.domain.entities.market_data import Candle, Quote
from shared.core.logger import get_logger
from shared.core.exceptions import MarketDataError
from shared.clients.kis import KISAPIClient, StockEndpoints
from app.infrastructure.cache.cache import RedisCache
from shared.core.timezone import KST

logger = get_logger(__name__)


class FetchMarketDataUseCase:
    """
    Use case for fetching market data
    
    Features:
    - Fetch current price (quote)
    - Fetch historical data (candles)
    - Cache market data in Redis
    """
    
    def __init__(
        self,
        kis_client: KISAPIClient,
        cache: RedisCache
    ):
        self.kis_client = kis_client
        self.stock_endpoints = StockEndpoints(kis_client)
        self.cache = cache
    
    async def get_current_quote(
        self,
        symbol: str,
        use_cache: bool = True
    ) -> Quote:
        """
        Get current market quote for symbol
        
        Args:
            symbol: Stock symbol (6-digit code)
            use_cache: Whether to use cached data
        
        Returns:
            Quote entity
        
        Raises:
            MarketDataError: If data fetch fails
        """
        cache_key = f"quote:{symbol}"
        
        # Try cache first
        if use_cache:
            cached = await self.cache.get(cache_key)
            if cached:
                logger.debug("Quote retrieved from cache", symbol=symbol)
                return Quote(**cached)
        
        # Fetch from API
        try:
            response = await self.stock_endpoints.get_current_price(symbol)
            output = response.get("output", {})
            
            # Extract quote data
            # stck_prpr: 현재가, stck_oprc: 시가, stck_hgpr: 고가, stck_lwpr: 저가
            # stck_sdpr: 전일종가 (bid/ask proxy로 사용)
            current = Decimal(output.get("stck_prpr", "0"))
            quote = Quote(
                symbol=symbol,
                timestamp=datetime.now(KST),
                bid_price=current,  # 현재가를 bid proxy로 사용
                bid_size=int(output.get("acml_vol", "0")),  # 누적 거래량
                ask_price=current,  # 현재가를 ask proxy로 사용
                ask_size=int(output.get("acml_vol", "0")),
                last_price=current,  # 현재가
                last_size=int(output.get("prdy_vrss", "0"))  # 전일 대비
            )
            
            # Cache for 5 seconds
            await self.cache.set(
                cache_key,
                {
                    "symbol": quote.symbol,
                    "timestamp": quote.timestamp.isoformat(),
                    "bid_price": str(quote.bid_price),
                    "bid_size": quote.bid_size,
                    "ask_price": str(quote.ask_price),
                    "ask_size": quote.ask_size,
                    "last_price": str(quote.last_price) if quote.last_price else None,
                    "last_size": quote.last_size,
                },
                ttl=5
            )
            
            logger.debug("Quote fetched from API", symbol=symbol)
            return quote
        
        except Exception as e:
            logger.warning("KIS quote failed for %s: %s — trying LS fallback", symbol, e)

        # LS Fallback
        try:
            from shared.clients.ls.client import get_ls_client
            ls = await get_ls_client()
            orderbook = await ls.get_orderbook(symbol)
            if orderbook:
                price = Decimal(str(orderbook.get("price", "0")).replace(",", ""))
                quote = Quote(
                    symbol=symbol,
                    timestamp=datetime.now(KST),
                    bid_price=Decimal(str(orderbook.get("bidho1", "0")).replace(",", "")),
                    bid_size=int(str(orderbook.get("bidrem1", "0")).replace(",", "")),
                    ask_price=Decimal(str(orderbook.get("offerho1", "0")).replace(",", "")),
                    ask_size=int(str(orderbook.get("offerrem1", "0")).replace(",", "")),
                    last_price=price,
                    last_size=int(str(orderbook.get("cvolume", "0")).replace(",", "")),
                )
                await self.cache.set(
                    cache_key,
                    {
                        "symbol": quote.symbol,
                        "timestamp": quote.timestamp.isoformat(),
                        "bid_price": str(quote.bid_price),
                        "bid_size": quote.bid_size,
                        "ask_price": str(quote.ask_price),
                        "ask_size": quote.ask_size,
                        "last_price": str(quote.last_price),
                        "last_size": quote.last_size,
                    },
                    ttl=5,
                )
                logger.info("Quote fetched via LS fallback", symbol=symbol)
                return quote
        except Exception as ls_exc:
            logger.warning("LS quote fallback also failed for %s: %s", symbol, ls_exc)

        raise MarketDataError(
            f"Failed to fetch quote for {symbol} from both KIS and LS",
            symbol=symbol,
        )
    
    async def get_historical_candles(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        timeframe: str = "D"
    ) -> List[Candle]:
        """
        Get historical price data (OHLCV candles)
        
        Args:
            symbol: Stock symbol (6-digit code)
            start_date: Start date (YYYYMMDD)
            end_date: End date (YYYYMMDD)
            timeframe: D (daily), W (weekly), M (monthly)
        
        Returns:
            List of Candle entities
        
        Raises:
            MarketDataError: If data fetch fails
        """
        try:
            response = await self.stock_endpoints.get_daily_price(
                stock_code=symbol,
                period_div_code=timeframe,
                start_date=start_date,
                end_date=end_date
            )
            
            output = response.get("output2", [])
            
            candles = []
            for item in output:
                try:
                    # Parse date
                    date_str = item.get("stck_bsop_date", "")
                    timestamp = datetime.strptime(date_str, "%Y%m%d").replace(
                        tzinfo=ZoneInfo("Asia/Seoul")
                    )
                    
                    # Create candle
                    candle = Candle(
                        symbol=symbol,
                        timestamp=timestamp,
                        timeframe=timeframe,
                        open=Decimal(item.get("stck_oprc", "0")),
                        high=Decimal(item.get("stck_hgpr", "0")),
                        low=Decimal(item.get("stck_lwpr", "0")),
                        close=Decimal(item.get("stck_clpr", "0")),
                        volume=int(item.get("acml_vol", "0"))
                    )
                    
                    candles.append(candle)
                
                except (ValueError, KeyError) as e:
                    logger.warning(
                        "Failed to parse candle data",
                        symbol=symbol,
                        item=item,
                        error=str(e)
                    )
                    continue
            
            logger.info(
                "Historical candles fetched",
                symbol=symbol,
                count=len(candles),
                start_date=start_date,
                end_date=end_date
            )
            
            return candles
        
        except Exception as e:
            logger.error(
                "Failed to fetch historical data",
                symbol=symbol,
                error=str(e)
            )
            raise MarketDataError(
                f"Failed to fetch historical data for {symbol}: {e}",
                symbol=symbol
            )
    
    async def get_multiple_quotes(
        self,
        symbols: List[str],
        use_cache: bool = True
    ) -> dict[str, Quote]:
        """
        Get current quotes for multiple symbols
        
        Args:
            symbols: List of stock symbols
            use_cache: Whether to use cached data
        
        Returns:
            Dictionary mapping symbol to Quote
        """
        import asyncio
        
        # Fetch quotes concurrently
        tasks = [
            self.get_current_quote(symbol, use_cache)
            for symbol in symbols
        ]
        
        quotes = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Build result dictionary
        result = {}
        for symbol, quote in zip(symbols, quotes):
            if isinstance(quote, Exception):
                logger.error(
                    "Failed to fetch quote",
                    symbol=symbol,
                    error=str(quote)
                )
                continue
            result[symbol] = quote
        
        logger.info("Fetched multiple quotes", count=len(result), total=len(symbols))
        
        return result
