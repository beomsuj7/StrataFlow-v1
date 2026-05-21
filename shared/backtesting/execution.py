"""
Execution Handler for Event-Driven Backtesting
===============================================

Simulates order execution with realistic fills.

Features:
- Market order execution with slippage
- Transaction cost models (commission, fees, taxes)
- Market impact based on order size
- Liquidity constraints
"""
from abc import ABC, abstractmethod
from typing import Optional
from datetime import datetime
from decimal import Decimal
import uuid

from shared.core.logger import get_logger
from shared.core.constants import KRXFeeRates
from .events import OrderEvent, FillEvent, OrderType, OrderDirection

logger = get_logger(__name__)


class ExecutionHandler(ABC):
    """
    Abstract base class for execution handlers
    
    Execution handlers are responsible for:
    1. Simulating order fills
    2. Calculating slippage
    3. Applying transaction costs
    """
    
    @abstractmethod
    def execute_order(self, order: OrderEvent, market_price: Decimal) -> Optional[FillEvent]:
        """
        Execute order and generate fill event
        
        Args:
            order: Order to execute
            market_price: Current market price
            
        Returns:
            FillEvent if successful, None if order cannot be filled
        """
        pass


class SimulatedExecutionHandler(ExecutionHandler):
    """
    Simulated execution handler for backtesting
    
    Features:
    - Realistic slippage based on order size and volatility
    - Korean market transaction costs
    - Market impact modeling
    """
    
    def __init__(
        self,
        commission_rate: float = float(KRXFeeRates.ONLINE_STOCK_COMMISSION),  # 0.015%
        exchange_fee_rate: float = float(KRXFeeRates.EXCHANGE_FEE),  # 0.0015%
        transaction_tax_rate: float = float(KRXFeeRates.KOSPI_TRANSACTION_TAX),  # 0.18% KOSPI (SELL only)
        agricultural_tax_rate: float = float(KRXFeeRates.KOSPI_TRANSACTION_TAX * KRXFeeRates.AGRICULTURAL_TAX_RATE_OF_TAX),  # 15% of tx tax
        base_slippage_bps: float = 1.0,  # 1 basis point base slippage
        market_impact_coeff: float = 0.1,  # Market impact coefficient
        min_slippage_bps: float = 0.5,
        max_slippage_bps: float = 10.0
    ):
        """
        Initialize simulated execution handler
        
        All fee rates sourced from shared.core.constants.KRXFeeRates.
        
        Args:
            commission_rate: Broker commission rate
            exchange_fee_rate: Exchange fee rate
            transaction_tax_rate: Transaction tax (KOSPI: 0.18%, KOSDAQ: 0.23%)
            agricultural_tax_rate: Agricultural tax (15% of transaction tax)
            base_slippage_bps: Base slippage in basis points
            market_impact_coeff: Coefficient for market impact calculation
            min_slippage_bps: Minimum slippage
            max_slippage_bps: Maximum slippage
        """
        self.commission_rate = commission_rate
        self.exchange_fee_rate = exchange_fee_rate
        self.transaction_tax_rate = transaction_tax_rate
        self.agricultural_tax_rate = agricultural_tax_rate
        self.base_slippage_bps = base_slippage_bps
        self.market_impact_coeff = market_impact_coeff
        self.min_slippage_bps = min_slippage_bps
        self.max_slippage_bps = max_slippage_bps
    
    def execute_order(self, order: OrderEvent, market_price: Decimal) -> Optional[FillEvent]:
        """
        Execute order with realistic simulation
        
        Args:
            order: Order to execute
            market_price: Current market price
            
        Returns:
            FillEvent
        """
        # Calculate slippage
        slippage_pct = self._calculate_slippage(order, market_price)
        
        # Determine fill price
        if order.direction == OrderDirection.BUY:
            # Pay slippage when buying (worse price)
            fill_price = market_price * (Decimal('1') + slippage_pct)
        else:  # SELL
            # Receive slippage when selling (worse price)
            fill_price = market_price * (Decimal('1') - slippage_pct)
        
        # Round to price tick
        fill_price = self._round_to_tick(fill_price)
        
        # Calculate costs
        fill_value = fill_price * Decimal(order.quantity)
        
        commission = fill_value * Decimal(str(self.commission_rate))
        exchange_fee = fill_value * Decimal(str(self.exchange_fee_rate))
        
        # Transaction tax (only on SELL)
        if order.direction == OrderDirection.SELL:
            transaction_tax = fill_value * Decimal(str(self.transaction_tax_rate))
            agricultural_tax = fill_value * Decimal(str(self.agricultural_tax_rate))
        else:
            transaction_tax = Decimal('0')
            agricultural_tax = Decimal('0')
        
        # Slippage cost (difference from market price)
        slippage_cost = abs(fill_price - market_price) * Decimal(order.quantity)
        
        # Total tax
        total_tax = transaction_tax + agricultural_tax
        
        # Generate fill event
        fill = FillEvent(
            timestamp=order.timestamp,
            symbol=order.symbol,
            direction=order.direction,
            quantity=order.quantity,
            fill_price=fill_price,
            commission=commission,
            slippage=slippage_cost,
            exchange_fee=exchange_fee,
            transaction_tax=total_tax,
            order_id=order.order_id or str(uuid.uuid4()),
            fill_time=order.timestamp,
            market_price=market_price
        )
        
        logger.debug(f"Order executed: {fill}")
        return fill
    
    def _calculate_slippage(self, order: OrderEvent, market_price: Decimal) -> Decimal:
        """
        Calculate slippage as percentage
        
        Slippage model:
        slippage = base_slippage + market_impact
        market_impact = coefficient * (order_value / avg_daily_volume)^0.5
        
        Args:
            order: Order event
            market_price: Market price
            
        Returns:
            Slippage as decimal (e.g., 0.0001 = 1bp)
        """
        # Base slippage
        slippage_bps = self.base_slippage_bps
        
        # Market impact (simplified - in reality would use volume data)
        # Assume larger orders have more impact
        order_value = float(market_price) * order.quantity
        
        # Scale impact by order size (every 10M KRW adds 0.5 bps)
        impact_bps = self.market_impact_coeff * (order_value / 10_000_000) ** 0.5
        
        # Total slippage
        total_slippage_bps = slippage_bps + impact_bps
        
        # Clamp to limits
        total_slippage_bps = max(self.min_slippage_bps, 
                                min(total_slippage_bps, self.max_slippage_bps))
        
        # Convert bps to decimal
        return Decimal(str(total_slippage_bps / 10000))
    
    def _round_to_tick(self, price: Decimal) -> Decimal:
        """
        Round price to tick size (KRX tick sizes)
        
        KRX tick sizes:
        - < 1,000: 1 won
        - 1,000 - 5,000: 5 won
        - 5,000 - 10,000: 10 won
        - 10,000 - 50,000: 50 won
        - 50,000 - 100,000: 100 won
        - 100,000 - 500,000: 500 won
        - >= 500,000: 1,000 won
        """
        price_float = float(price)
        
        if price_float < 1000:
            tick = 1
        elif price_float < 5000:
            tick = 5
        elif price_float < 10000:
            tick = 10
        elif price_float < 50000:
            tick = 50
        elif price_float < 100000:
            tick = 100
        elif price_float < 500000:
            tick = 500
        else:
            tick = 1000
        
        rounded = round(price_float / tick) * tick
        return Decimal(str(rounded))


class LimitOrderExecutionHandler(ExecutionHandler):
    """
    Execution handler with limit order support
    
    Features:
    - Fill limit orders when price reaches limit
    - Partial fills
    - Order book simulation (future)
    """
    
    def __init__(self, base_handler: SimulatedExecutionHandler):
        """
        Initialize limit order handler
        
        Args:
            base_handler: Base execution handler for cost calculations
        """
        self.base_handler = base_handler
        self.pending_orders: dict = {}  # order_id -> order
    
    def execute_order(self, order: OrderEvent, market_price: Decimal) -> Optional[FillEvent]:
        """
        Execute order (market or limit)
        
        Args:
            order: Order event
            market_price: Current market price
            
        Returns:
            FillEvent if filled, None if limit not reached
        """
        if order.order_type == OrderType.MARKET:
            # Execute immediately at market
            return self.base_handler.execute_order(order, market_price)
        
        elif order.order_type == OrderType.LIMIT:
            # Check if limit price reached
            if order.limit_price is None:
                logger.error(f"Limit order without limit price: {order}")
                return None
            
            # Buy limit: fill if market <= limit
            if order.direction == OrderDirection.BUY:
                if market_price <= order.limit_price:
                    return self._fill_limit_order(order, market_price)
            
            # Sell limit: fill if market >= limit
            elif order.direction == OrderDirection.SELL:
                if market_price >= order.limit_price:
                    return self._fill_limit_order(order, market_price)
            
            # Limit not reached
            logger.debug(f"Limit order not filled: {order.symbol} {order.direction.value} "
                        f"limit={order.limit_price}, market={market_price}")
            return None
        
        else:
            logger.warning(f"Unsupported order type: {order.order_type}")
            return None
    
    def _fill_limit_order(self, order: OrderEvent, market_price: Decimal) -> FillEvent:
        """Fill limit order at limit price"""
        # Fill at limit price (assume we get our limit)
        fill_price = order.limit_price
        
        # Calculate costs (using base handler logic)
        fill_value = fill_price * Decimal(order.quantity)
        
        commission = fill_value * Decimal(str(self.base_handler.commission_rate))
        exchange_fee = fill_value * Decimal(str(self.base_handler.exchange_fee_rate))
        
        if order.direction == OrderDirection.SELL:
            transaction_tax = fill_value * Decimal(str(self.base_handler.transaction_tax_rate))
            agricultural_tax = fill_value * Decimal(str(self.base_handler.agricultural_tax_rate))
        else:
            transaction_tax = Decimal('0')
            agricultural_tax = Decimal('0')
        
        # Slippage for limit orders is 0 (we get our price)
        slippage_cost = Decimal('0')
        
        fill = FillEvent(
            timestamp=order.timestamp,
            symbol=order.symbol,
            direction=order.direction,
            quantity=order.quantity,
            fill_price=fill_price,
            commission=commission,
            slippage=slippage_cost,
            exchange_fee=exchange_fee,
            transaction_tax=transaction_tax + agricultural_tax,
            order_id=order.order_id or str(uuid.uuid4()),
            market_price=market_price
        )
        
        logger.info(f"Limit order filled: {fill}")
        return fill
