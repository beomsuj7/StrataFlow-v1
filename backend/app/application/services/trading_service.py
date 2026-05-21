"""
Trading Service - Application Layer

Modern async service layer following clean architecture principles.
This service orchestrates trading operations using the adapters layer.

Architecture:
- Domain Layer: Business rules and entities (core.domain)
- Application Layer: Use cases and services (this file)
- Adapters Layer: External interfaces (adapters.kis_api, adapters.database)
- Infrastructure Layer: Cross-cutting concerns (infrastructure.*)

Features:
- Full async/await for non-blocking operations
- Redis caching for performance
- Circuit breaker for resilience (built into adapter)
- Structured logging for observability
- Decimal precision for financial calculations
- Type safety with Pydantic models
"""
from decimal import Decimal
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import asyncio

from shared.core.logger import get_logger
from shared.core.exceptions import KISAPIError, InsufficientFundsError
from shared.core.config import settings
from shared.clients.kis import KISAPIClient, StockEndpoints
from app.infrastructure.cache.cache import get_cache_manager

logger = get_logger(__name__)


class TradingService:
    """
    Trading service orchestrating KIS API operations with caching and resilience.
    
    Usage:
        async with TradingService() as service:
            balance = await service.get_balance()
            order = await service.execute_buy_order("005930", 10, 70000)
    """
    
    def __init__(self):
        self._client: Optional[KISAPIClient] = None
        self._endpoints: Optional[StockEndpoints] = None
        self._cache = get_cache_manager()
        
        # Cache TTLs (seconds)
        self._price_cache_ttl = 1  # 1 second for real-time prices
        self._balance_cache_ttl = 5  # 5 seconds for balance
        self._order_cache_ttl = 2  # 2 seconds for order status
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self.connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
        return False
    
    async def connect(self):
        """Initialize connections"""
        if self._client is None:
            self._client = KISAPIClient()
            self._endpoints = StockEndpoints(self._client)
            await self._client.connect()
            
            logger.info("Trading service connected")
    
    async def close(self):
        """Close connections"""
        if self._client:
            await self._client.close()
            self._client = None
            self._endpoints = None
            
            logger.info("Trading service closed")
    
    async def get_balance(self, use_cache: bool = True) -> Dict[str, Any]:
        """
        Get account balance with optional caching.
        
        Args:
            use_cache: Whether to use cached data (default: True)
        
        Returns:
            Balance information
        """
        cache_key = f"balance:{settings.kis_account_no}"
        
        # Try cache first
        if use_cache:
            cached = await self._cache.get(cache_key)
            if cached:
                logger.debug("Balance cache hit", account=settings.kis_account_no)
                return cached
        
        # Fetch from API
        logger.debug("Balance cache miss, fetching from API")
        balance = await self._endpoints.get_balance()
        
        # Cache result
        if use_cache and "error" not in balance:
            await self._cache.set(cache_key, balance, ttl=self._balance_cache_ttl)
        
        return balance
    
    async def get_current_price(self, stock_code: str, use_cache: bool = True) -> Dict[str, Any]:
        """
        Get current stock price with optional caching.
        
        Args:
            stock_code: 6-digit stock code
            use_cache: Whether to use cached data (default: True)
        
        Returns:
            Price information
        """
        cache_key = f"price:{stock_code}"
        
        # Try cache first
        if use_cache:
            cached = await self._cache.get(cache_key)
            if cached:
                logger.debug("Price cache hit", stock_code=stock_code)
                return cached
        
        # Fetch from API
        logger.debug("Price cache miss, fetching from API", stock_code=stock_code)
        price = await self._endpoints.get_current_price(stock_code)
        
        # Cache result
        if use_cache and "error" not in price:
            await self._cache.set(cache_key, price, ttl=self._price_cache_ttl)
        
        return price
    
    async def execute_buy_order(
        self,
        stock_code: str,
        quantity: int,
        price: Optional[int] = None,
        order_type: str = "01"  # 01=market, 00=limit
    ) -> Dict[str, Any]:
        """
        Execute a buy order.
        
        Args:
            stock_code: 6-digit stock code
            quantity: Number of shares (must be > 0)
            price: Price per share (None for market order, must be > 0 if provided)
            order_type: "00" (limit) or "01" (market)
        
        Returns:
            Order response
        
        Raises:
            KISAPIError: On API errors
            InsufficientFundsError: On insufficient balance
            ValueError: On invalid quantity or price
        """
        # Defensive validation - prevent zero/negative quantities and prices
        if quantity <= 0:
            raise ValueError(f"Quantity must be positive, got {quantity}")
        if price is not None and price <= 0:
            raise ValueError(f"Price must be positive, got {price}")
        if order_type == "00" and price is None:
            raise ValueError("Limit orders require a price")
        
        logger.info(
            "Executing buy order",
            stock_code=stock_code,
            quantity=quantity,
            price=price,
            order_type=order_type
        )
        
        # Check balance before placing order (optional, for safety)
        try:
            balance = await self.get_balance(use_cache=False)
            available_cash = self._extract_available_cash(balance)
            
            if price and available_cash:
                total_cost = Decimal(str(price)) * Decimal(str(quantity))
                if total_cost > Decimal(str(available_cash)):
                    raise InsufficientFundsError(
                        required=total_cost,
                        available=Decimal(str(available_cash)),
                        context={"symbol": stock_code, "quantity": quantity, "price": price}
                    )
        except InsufficientFundsError:
            raise  # Re-raise -- do not swallow
        except Exception as e:
            logger.warning(f"Could not verify balance before order: {e}")
            # Continue anyway, let KIS API reject if insufficient
        
        # Convert price to Decimal
        price_decimal = Decimal(str(price)) if price else None
        
        # Place order
        result = await self._endpoints.place_order(
            stock_code=stock_code,
            order_side="BUY",
            quantity=quantity,
            price=price_decimal,
            order_type=order_type
        )
        
        # Invalidate balance cache after order
        cache_key = f"balance:{settings.kis_account_no}"
        await self._cache.delete(cache_key)
        
        logger.info(
            "Buy order executed",
            stock_code=stock_code,
            order_number=result.get("output", {}).get("ODNO"),
            result_code=result.get("rt_cd")
        )
        
        return result
    
    async def execute_sell_order(
        self,
        stock_code: str,
        quantity: int,
        price: Optional[int] = None,
        order_type: str = "01"  # 01=market, 00=limit
    ) -> Dict[str, Any]:
        """
        Execute a sell order.
        
        Args:
            stock_code: 6-digit stock code
            quantity: Number of shares (must be > 0)
            price: Price per share (None for market order, must be > 0 if provided)
            order_type: "00" (limit) or "01" (market)
        
        Returns:
            Order response
        
        Raises:
            KISAPIError: On API errors
            ValueError: On invalid quantity or price
        """
        # Defensive validation
        if quantity <= 0:
            raise ValueError(f"Quantity must be positive, got {quantity}")
        if price is not None and price <= 0:
            raise ValueError(f"Price must be positive, got {price}")
        if order_type == "00" and price is None:
            raise ValueError("Limit orders require a price")
        
        logger.info(
            "Executing sell order",
            stock_code=stock_code,
            quantity=quantity,
            price=price,
            order_type=order_type
        )
        
        # Convert price to Decimal
        price_decimal = Decimal(str(price)) if price else None
        
        # Place order
        result = await self._endpoints.place_order(
            stock_code=stock_code,
            order_side="SELL",
            quantity=quantity,
            price=price_decimal,
            order_type=order_type
        )
        
        # Invalidate balance cache after order
        cache_key = f"balance:{settings.kis_account_no}"
        await self._cache.delete(cache_key)
        
        logger.info(
            "Sell order executed",
            stock_code=stock_code,
            order_number=result.get("output", {}).get("ODNO"),
            result_code=result.get("rt_cd")
        )
        
        return result
    
    async def cancel_order(
        self,
        stock_code: str,
        order_number: str,
        order_branch: str,
        quantity: int,
        order_type: str = "00"
    ) -> Dict[str, Any]:
        """
        Cancel an existing order.
        
        Args:
            stock_code: 6-digit stock code
            order_number: Original order number
            order_branch: Order branch code
            quantity: Quantity to cancel
            order_type: Original order type
        
        Returns:
            Cancellation response
        """
        logger.info(
            "Cancelling order",
            stock_code=stock_code,
            order_number=order_number,
            quantity=quantity
        )
        
        result = await self._endpoints.cancel_order(
            stock_code=stock_code,
            order_number=order_number,
            order_branch=order_branch,
            quantity=quantity,
            order_type=order_type
        )
        
        # Invalidate cache
        cache_key = f"balance:{settings.kis_account_no}"
        await self._cache.delete(cache_key)
        
        logger.info(
            "Order cancelled",
            stock_code=stock_code,
            order_number=order_number,
            result_code=result.get("rt_cd")
        )
        
        return result
    
    async def get_order_list(self, use_cache: bool = True) -> Dict[str, Any]:
        """
        Get list of today's orders with optional caching.
        
        Args:
            use_cache: Whether to use cached data (default: True)
        
        Returns:
            Order list
        """
        cache_key = f"orders:{settings.kis_account_no}:{datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d')}"
        
        # Try cache first
        if use_cache:
            cached = await self._cache.get(cache_key)
            if cached:
                logger.debug("Order list cache hit")
                return cached
        
        # Fetch from API
        logger.debug("Order list cache miss, fetching from API")
        orders = await self._endpoints.get_order_list()
        
        # Cache result
        if use_cache and "error" not in orders:
            await self._cache.set(cache_key, orders, ttl=self._order_cache_ttl)
        
        return orders
    
    async def get_daily_price_history(
        self,
        stock_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        period: str = "D"
    ) -> Dict[str, Any]:
        """
        Get historical price data (OHLCV).
        
        Args:
            stock_code: 6-digit stock code
            start_date: Start date (YYYYMMDD)
            end_date: End date (YYYYMMDD)
            period: D (daily), W (weekly), M (monthly)
        
        Returns:
            Historical price data
        """
        logger.debug(
            "Fetching price history",
            stock_code=stock_code,
            start_date=start_date,
            end_date=end_date,
            period=period
        )
        
        return await self._endpoints.get_daily_price(
            stock_code=stock_code,
            period_div_code=period,
            start_date=start_date,
            end_date=end_date
        )
    
    def _extract_available_cash(self, balance: Dict[str, Any]) -> Optional[Decimal]:
        """
        Extract available cash from balance response.
        
        Args:
            balance: Balance response from API
        
        Returns:
            Available cash as Decimal or None
        """
        try:
            output2 = balance.get("output2", [])
            if output2:
                # D+2 available amount
                available = output2[0].get("dnca_tot_amt", "0")
                return Decimal(str(available))
        except Exception as e:
            logger.warning(f"Could not extract available cash: {e}")
        
        return None

    # =========================================================================
    # Convenience methods for order validation (replaces direct inquire_* calls)
    # =========================================================================

    async def get_account_balance_for_validation(self) -> tuple:
        """
        Get account balance for order validation (예수금, 총평가금액).
        
        Returns:
            (account_balance: Decimal, portfolio_value: Decimal)
        """
        from decimal import Decimal
        balance = await self.get_balance(use_cache=False)
        
        output2 = balance.get('output2', [])
        if output2 and isinstance(output2, list) and len(output2) > 0:
            account_balance = Decimal(str(output2[0].get('dnca_tot_amt', '0')))
            portfolio_value = Decimal(str(output2[0].get('tot_evlu_amt', '0')))
        else:
            account_balance = Decimal('0')
            portfolio_value = Decimal('0')
        return account_balance, portfolio_value

    async def get_positions_for_validation(self) -> Dict[str, Dict[str, Any]]:
        """
        Get current positions as a dict for order validation.
        
        Returns:
            {symbol: {quantity: int, avg_price: Decimal, current_price: Decimal}}
        """
        from decimal import Decimal
        balance = await self.get_balance(use_cache=False)
        
        positions: Dict[str, Dict[str, Any]] = {}
        holdings = balance.get('output1', [])
        if isinstance(holdings, list):
            for item in holdings:
                symbol = item.get('pdno', '')
                quantity = int(item.get('hldg_qty', 0))
                if symbol and quantity > 0:
                    positions[symbol] = {
                        'quantity': quantity,
                        'avg_price': Decimal(str(item.get('pchs_avg_pric', 0))),
                        'current_price': Decimal(str(item.get('prpr', 0))),
                    }
        return positions

    async def get_market_price_decimal(self, stock_code: str) -> Optional[Decimal]:
        """
        Get current market price for a stock (Decimal, for validation).

        Returns:
            Decimal price or None if unavailable.
        """
        from decimal import Decimal
        try:
            price_data = await self.get_current_price(stock_code, use_cache=False)
            raw = price_data.get('stck_prpr', '0')
            val = Decimal(str(raw))
            return val if val > 0 else None
        except Exception as e:
            logger.warning(f"Failed to fetch market price for {stock_code}: {e}")
            return None

    # =========================================================================
    # NEW: Extended KIS API Methods (호가, VI, 지수, 랭킹, 계좌분석)
    # =========================================================================

    async def get_asking_price(self, stock_code: str) -> Dict[str, Any]:
        """Get asking price (호가) for a stock, cached 1s."""
        cache_key = f"asking:{stock_code}"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_asking_price(stock_code)
        await self._cache.set(cache_key, result, ttl=1)
        return result

    async def get_vi_status(self, stock_code: str) -> Dict[str, Any]:
        """Get VI (Volatility Interruption) status for a stock."""
        return await self._endpoints.get_vi_status(stock_code)

    async def get_stock_news(self, stock_code: str) -> Dict[str, Any]:
        """Get recent news titles for a stock."""
        cache_key = f"news:{stock_code}"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_news(stock_code)
        await self._cache.set(cache_key, result, ttl=60)
        return result

    async def get_investor_data(self, stock_code: str) -> Dict[str, Any]:
        """Get investor breakdown (외국인/기관/개인) for a stock."""
        cache_key = f"investor:{stock_code}"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_investor(stock_code)
        await self._cache.set(cache_key, result, ttl=5)
        return result

    async def get_member_data(self, stock_code: str) -> Dict[str, Any]:
        """Get member firm trading data for a stock (증권사별 매매)."""
        return await self._endpoints.get_member(stock_code)

    async def get_conclusion_data(self, stock_code: str) -> Dict[str, Any]:
        """Get conclusion (체결) data for a stock."""
        return await self._endpoints.get_conclusion(stock_code)

    async def get_index_price(self, index_code: str = "0001") -> Dict[str, Any]:
        """Get index price. Default: KOSPI (0001)."""
        cache_key = f"index:{index_code}"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_index_price(index_code)
        await self._cache.set(cache_key, result, ttl=2)
        return result

    async def get_index_daily_price(
        self, index_code: str = "0001",
        start_date: Optional[str] = None, end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Get index daily price history."""
        return await self._endpoints.get_index_daily_price(index_code, start_date, end_date)

    async def get_index_categories(self) -> Dict[str, Any]:
        """Get all sector/industry index prices (업종별 지수)."""
        cache_key = "index_categories"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_index_category_price()
        await self._cache.set(cache_key, result, ttl=5)
        return result

    async def get_fluctuation_rank(self, sort_code: str = "0") -> Dict[str, Any]:
        """Get price fluctuation ranking. sort_code: 0=gainers, 1=losers."""
        cache_key = f"fluct_rank:{sort_code}"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_fluctuation_rank(sort_code=sort_code)
        await self._cache.set(cache_key, result, ttl=5)
        return result

    async def get_volume_rank(self) -> Dict[str, Any]:
        """Get volume ranking."""
        cache_key = "volume_rank"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_volume_rank()
        await self._cache.set(cache_key, result, ttl=5)
        return result

    async def get_market_cap_rank(self) -> Dict[str, Any]:
        """Get market cap ranking."""
        cache_key = "mcap_rank"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_market_cap_rank()
        await self._cache.set(cache_key, result, ttl=30)
        return result

    async def get_overtime_price(self, stock_code: str) -> Dict[str, Any]:
        """Get overtime (시간외) price."""
        return await self._endpoints.get_overtime_price(stock_code)

    async def get_time_chart(self, stock_code: str, hour_cls: str = "0") -> Dict[str, Any]:
        """Get intraday chart (분봉)."""
        return await self._endpoints.get_time_itemchartprice(stock_code, hour_cls)

    async def get_psbl_order(self, stock_code: str) -> Dict[str, Any]:
        """Get orderable quantity/amount for a stock (매수가능조회)."""
        return await self._endpoints.get_psbl_order(stock_code)

    async def get_psbl_sell(self, stock_code: str) -> Dict[str, Any]:
        """Get sellable quantity for a stock (매도가능조회)."""
        return await self._endpoints.get_psbl_sell(stock_code)

    async def get_cancellable_orders(self) -> Dict[str, Any]:
        """Get orders that can be modified/cancelled (정정취소가능주문조회)."""
        return await self._endpoints.get_psbl_rvsecncl()

    async def get_balance_with_pnl(self) -> Dict[str, Any]:
        """Get balance with realized P&L (실현손익 잔고조회)."""
        return await self._endpoints.get_balance_with_pnl()

    async def get_period_profit(self, start_date: str, end_date: str) -> Dict[str, Any]:
        """Get period profit/loss report."""
        return await self._endpoints.get_period_profit(start_date, end_date)

    async def get_near_new_highlow(self) -> Dict[str, Any]:
        """Get near new high/low stocks."""
        cache_key = "near_highlow"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_near_new_highlow()
        await self._cache.set(cache_key, result, ttl=10)
        return result

    async def get_disparity_rank(self) -> Dict[str, Any]:
        """Get disparity ratio ranking (이격도 순위)."""
        cache_key = "disparity_rank"
        cached = await self._cache.get(cache_key)
        if cached:
            return cached
        result = await self._endpoints.get_disparity_rank()
        await self._cache.set(cache_key, result, ttl=10)
        return result


# Global service instance factory
_service: Optional[TradingService] = None
_service_lock: asyncio.Lock = asyncio.Lock()


async def get_trading_service() -> TradingService:
    """
    Get or create global trading service instance.
    Thread-safe via asyncio.Lock to prevent race conditions.
    
    Returns:
        TradingService instance
    """
    global _service
    
    if _service is not None:
        return _service
    
    async with _service_lock:
        # Double-check after acquiring lock
        if _service is None:
            _service = TradingService()
            await _service.connect()
    
    return _service


async def close_trading_service():
    """Close global trading service instance"""
    global _service
    
    async with _service_lock:
        if _service:
            await _service.close()
            _service = None
