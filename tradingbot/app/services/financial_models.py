"""
Professional-Grade Financial Models
Implements market microstructure, transaction costs, and risk management models
"""
from decimal import Decimal, ROUND_HALF_UP
from dataclasses import dataclass
from typing import Optional, Dict, Any
from enum import Enum
from shared.core.logger import get_logger
from shared.core.constants import KRXFeeRates

logger = get_logger(__name__)


class MarketRegime(Enum):
    """Market liquidity regime"""
    HIGH_LIQUIDITY = "high"  # Large cap, high volume
    MEDIUM_LIQUIDITY = "medium"  # Mid cap
    LOW_LIQUIDITY = "low"  # Small cap, low volume


@dataclass
class TransactionCostModel:
    """
    Comprehensive transaction cost model for realistic execution
    
    Includes:
    - Variable commission tiers
    - Regulatory fees (SEC, exchange fees)
    - Tax withholding
    """
    
    # Commission tiers (descending by trade size)
    # Rates from KRXFeeRates (conservative backtest defaults)
    base_commission_rate: Decimal = KRXFeeRates.BACKTEST_COMMISSION_RATE  # 0.3%
    large_trade_rate: Decimal = Decimal('0.002')  # 0.2% for trades > 50M KRW
    vip_trade_rate: Decimal = Decimal('0.0015')  # 0.15% for trades > 100M KRW
    
    # Regulatory fees (Korea market)
    securities_transaction_tax: Decimal = KRXFeeRates.KOSDAQ_TRANSACTION_TAX  # 0.23% on sells
    exchange_fee: Decimal = KRXFeeRates.EXCHANGE_FEE  # 0.0015% exchange fee
    
    # Minimum commission (to avoid micro-trades)
    min_commission_krw: Decimal = Decimal('1000')  # 1,000 KRW minimum
    
    # Tax withholding
    capital_gains_tax_rate: Decimal = Decimal('0.22')  # 22% on large gains
    tax_free_threshold_krw: Decimal = Decimal('2500000')  # 2.5M KRW yearly
    
    def calculate_buy_costs(
        self, 
        price: Decimal, 
        quantity: int,
        trade_value: Optional[Decimal] = None
    ) -> Dict[str, Decimal]:
        """
        Calculate all costs for a buy order
        
        Args:
            price: Execution price per share
            quantity: Number of shares
            trade_value: Pre-calculated trade value (optional)
            
        Returns:
            Dictionary with breakdown of costs
        """
        if trade_value is None:
            trade_value = price * Decimal(str(quantity))
        
        # Determine commission rate based on trade size
        commission_rate = self._get_commission_rate(trade_value)
        commission = max(
            trade_value * commission_rate,
            self.min_commission_krw
        )
        
        # Exchange fees
        exchange_fee = trade_value * self.exchange_fee
        
        # Total buy costs (no tax on buys in Korea)
        total_cost = commission + exchange_fee
        
        return {
            'commission': commission.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'exchange_fee': exchange_fee.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'tax': Decimal('0'),
            'total_cost': total_cost.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
        }
    
    def calculate_sell_costs(
        self,
        price: Decimal,
        quantity: int,
        trade_value: Optional[Decimal] = None,
        realized_gain: Optional[Decimal] = None
    ) -> Dict[str, Decimal]:
        """
        Calculate all costs for a sell order
        
        Args:
            price: Execution price per share
            quantity: Number of shares
            trade_value: Pre-calculated trade value (optional)
            realized_gain: Profit/loss on trade (optional, for tax calculation)
            
        Returns:
            Dictionary with breakdown of costs
        """
        if trade_value is None:
            trade_value = price * Decimal(str(quantity))
        
        # Determine commission rate
        commission_rate = self._get_commission_rate(trade_value)
        commission = max(
            trade_value * commission_rate,
            self.min_commission_krw
        )
        
        # Exchange fees
        exchange_fee = trade_value * self.exchange_fee
        
        # Securities transaction tax (only on sells in Korea)
        transaction_tax = trade_value * self.securities_transaction_tax
        
        # Capital gains tax (if applicable)
        capital_gains_tax = Decimal('0')
        if realized_gain and realized_gain > self.tax_free_threshold_krw:
            taxable_gain = realized_gain - self.tax_free_threshold_krw
            capital_gains_tax = taxable_gain * self.capital_gains_tax_rate
        
        total_cost = commission + exchange_fee + transaction_tax + capital_gains_tax
        
        return {
            'commission': commission.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'exchange_fee': exchange_fee.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'transaction_tax': transaction_tax.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'capital_gains_tax': capital_gains_tax.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'total_cost': total_cost.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
        }
    
    def _get_commission_rate(self, trade_value: Decimal) -> Decimal:
        """Determine commission rate based on trade size"""
        if trade_value >= Decimal('100000000'):  # 100M KRW
            return self.vip_trade_rate
        elif trade_value >= Decimal('50000000'):  # 50M KRW
            return self.large_trade_rate
        else:
            return self.base_commission_rate


@dataclass
class SlippageModel:
    """
    Dynamic slippage model based on market microstructure
    
    Accounts for:
    - Volume-based liquidity
    - Bid-ask spread
    - Market impact (price impact of large orders)
    """
    
    # Base slippage by market regime
    high_liquidity_base: Decimal = Decimal('0.001')  # 0.1% for large caps
    medium_liquidity_base: Decimal = Decimal('0.002')  # 0.2% for mid caps
    low_liquidity_base: Decimal = Decimal('0.005')  # 0.5% for small caps
    
    # Market impact parameters
    market_impact_factor: Decimal = Decimal('0.1')  # Impact coefficient
    volume_threshold: Decimal = Decimal('0.01')  # 1% of daily volume threshold
    
    # Bid-ask spread (typical ranges in Korea market)
    high_liq_spread_bps: int = 5  # 5 basis points
    medium_liq_spread_bps: int = 15  # 15 basis points
    low_liq_spread_bps: int = 50  # 50 basis points
    
    def calculate_slippage(
        self,
        price: Decimal,
        quantity: int,
        daily_volume: int,
        market_regime: MarketRegime = MarketRegime.MEDIUM_LIQUIDITY,
        is_buy: bool = True
    ) -> Dict[str, Decimal]:
        """
        Calculate dynamic slippage for order execution
        
        Args:
            price: Target execution price
            quantity: Order size
            daily_volume: Average daily trading volume
            market_regime: Liquidity classification
            is_buy: True for buy orders, False for sell orders
            
        Returns:
            Dictionary with slippage components
        """
        # 1. Base slippage by market regime
        if market_regime == MarketRegime.HIGH_LIQUIDITY:
            base_slippage_pct = self.high_liquidity_base
            spread_bps = self.high_liq_spread_bps
        elif market_regime == MarketRegime.MEDIUM_LIQUIDITY:
            base_slippage_pct = self.medium_liquidity_base
            spread_bps = self.medium_liq_spread_bps
        else:
            base_slippage_pct = self.low_liquidity_base
            spread_bps = self.low_liq_spread_bps
        
        # 2. Bid-ask spread component (half-spread for market orders)
        spread_pct = Decimal(str(spread_bps)) / Decimal('10000')  # Convert bps to decimal
        half_spread = price * spread_pct * Decimal('0.5')
        
        # 3. Market impact (price impact from large orders)
        volume_ratio = Decimal(str(quantity)) / Decimal(str(max(daily_volume, 1)))
        market_impact_pct = Decimal('0')
        
        if volume_ratio > self.volume_threshold:
            # Non-linear impact: larger orders have disproportionate impact
            # Using sqrt approximation instead of 1.5 power for Decimal compatibility
            excess_ratio = volume_ratio - self.volume_threshold
            # Approximate excess_ratio^1.5 as excess_ratio * sqrt(excess_ratio)
            sqrt_excess = excess_ratio.sqrt()
            market_impact_pct = self.market_impact_factor * excess_ratio * sqrt_excess
        
        market_impact = price * market_impact_pct
        
        # 4. Total slippage
        base_slippage = price * base_slippage_pct
        total_slippage = base_slippage + half_spread + market_impact
        
        # Direction: Buys pay higher, sells receive lower
        direction_multiplier = Decimal('1') if is_buy else Decimal('-1')
        
        return {
            'base_slippage': base_slippage.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'half_spread': half_spread.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'market_impact': market_impact.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'total_slippage': (total_slippage * direction_multiplier).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'execution_price': (price + total_slippage * direction_multiplier).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'volume_ratio': volume_ratio,
        }


@dataclass
class LiquidityConstraints:
    """
    Market depth and liquidity constraints
    
    Prevents unrealistic execution of large orders
    """
    
    max_order_pct_of_volume: Decimal = Decimal('0.05')  # Max 5% of daily volume
    max_position_pct_of_float: Decimal = Decimal('0.01')  # Max 1% of shares outstanding
    
    def validate_order_size(
        self,
        quantity: int,
        daily_volume: int,
        shares_outstanding: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Validate if order size is executable given market liquidity
        
        Args:
            quantity: Requested order size
            daily_volume: Average daily trading volume
            shares_outstanding: Total shares outstanding (optional)
            
        Returns:
            Dictionary with validation results and recommended size
        """
        # Check against daily volume
        volume_ratio = Decimal(str(quantity)) / Decimal(str(max(daily_volume, 1)))
        volume_ok = volume_ratio <= self.max_order_pct_of_volume
        
        # Recommended size based on volume
        max_by_volume = int(Decimal(str(daily_volume)) * self.max_order_pct_of_volume)
        
        # Check against float (if available)
        float_ok = True
        max_by_float = quantity
        if shares_outstanding:
            float_ratio = Decimal(str(quantity)) / Decimal(str(shares_outstanding))
            float_ok = float_ratio <= self.max_position_pct_of_float
            max_by_float = int(Decimal(str(shares_outstanding)) * self.max_position_pct_of_float)
        
        # Final recommendation
        is_valid = volume_ok and float_ok
        recommended_qty = min(quantity, max_by_volume, max_by_float) if not is_valid else quantity
        
        return {
            'is_valid': is_valid,
            'volume_ratio': float(volume_ratio),
            'volume_ok': volume_ok,
            'float_ok': float_ok,
            'requested_qty': quantity,
            'recommended_qty': recommended_qty,
            'max_by_volume': max_by_volume,
            'reason': self._get_validation_message(volume_ok, float_ok, volume_ratio)
        }
    
    def _get_validation_message(
        self, 
        volume_ok: bool, 
        float_ok: bool, 
        volume_ratio: Decimal
    ) -> str:
        """Generate validation message"""
        if volume_ok and float_ok:
            return "Order size within acceptable limits"
        elif not volume_ok:
            return f"Order too large ({volume_ratio*100:.1f}% of daily volume, max {self.max_order_pct_of_volume*100:.0f}%)"
        else:
            return f"Order too large relative to shares outstanding"


def to_decimal(value, precision: int = 2) -> Decimal:
    """
    Safely convert value to Decimal with proper precision
    
    Args:
        value: Value to convert (float, int, str, Decimal)
        precision: Decimal places for rounding
        
    Returns:
        Decimal value
    """
    if isinstance(value, Decimal):
        quantizer = Decimal('1') / (Decimal('10') ** precision)
        return value.quantize(quantizer, rounding=ROUND_HALF_UP)
    
    # Convert to string to avoid float precision issues
    if isinstance(value, float):
        # Handle very large/small numbers in scientific notation
        if abs(value) < 1e-10 or abs(value) > 1e10:
            value = format(value, f'.{precision+4}f')
        else:
            value = f"{value:.{precision+2}f}"  # Extra precision for rounding
    
    decimal_value = Decimal(str(value))
    quantizer = Decimal('1') / (Decimal('10') ** precision)
    return decimal_value.quantize(quantizer, rounding=ROUND_HALF_UP)


def validate_price(price: Decimal, symbol: str = "") -> bool:
    """
    Validate that price is positive and reasonable
    
    Args:
        price: Price to validate
        symbol: Symbol for logging
        
    Returns:
        True if valid
    """
    if price <= Decimal('0'):
        logger.error(f"Invalid price for {symbol}: {price} (must be positive)")
        return False
    
    # Check for unreasonable prices (likely data error)
    if price > Decimal('10000000'):  # 10M KRW per share
        logger.error(f"Suspicious high price for {symbol}: {price} (exceeds 10M KRW)")
        return False
    
    return True


def validate_volume(volume: int, symbol: str = "") -> bool:
    """
    Validate that volume is positive
    
    Args:
        volume: Trading volume to validate
        symbol: Symbol for logging
        
    Returns:
        True if valid
    """
    if volume < 0:
        logger.error(f"Invalid volume for {symbol}: {volume} (must be non-negative)")
        return False
    
    if volume == 0:
        logger.debug(f"Zero volume detected for {symbol}")
        # Zero volume is technically valid (no trades), but may indicate data issue
    
    return True
