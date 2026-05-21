"""
Portfolio Rebalancing Calculator

Calculate trades needed to return portfolio to target weights.

Features:
- Calculate rebalancing trades from current to target allocation
- Minimize trading costs (consider fees, tax lots)
- Threshold-based rebalancing (only rebalance if drift > threshold)
- Partial rebalancing (rebalance only positions that drift significantly)
- Tax-aware rebalancing (prefer to sell lots with higher cost basis)

Usage:
    calculator = RebalancingCalculator(fee_rate=float(KRXFeeRates.ETF_COMMISSION))
    
    # Define target allocation
    target = {
        "005930": 0.40,  # Samsung 40%
        "000660": 0.30,  # SK Hynix 30%
        "035420": 0.30   # NAVER 30%
    }
    
    # Calculate trades
    trades = await calculator.calculate_rebalancing_trades(
        current_positions=positions,
        target_allocation=target,
        total_value=10_000_000
    )
"""

from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict, field
from decimal import Decimal
from datetime import date, timedelta
from shared.core.logger import get_logger
from shared.core.constants import KRXFeeRates

logger = get_logger(__name__)


@dataclass
class CurrentPosition:
    """Current portfolio position"""
    symbol: str
    quantity: int
    current_price: Decimal
    cost_basis: Decimal
    market_value: Decimal
    weight: float  # Current weight in portfolio (ratio)


@dataclass
class RebalancingTrade:
    """Trade needed for rebalancing"""
    symbol: str
    side: str  # 'buy' or 'sell'
    quantity: int
    price: Decimal
    value: Decimal
    current_weight: float
    target_weight: float
    drift: float  # Difference between current and target
    selected_lots: Optional[List[Dict]] = field(default=None, repr=False)
    wash_sale_disallowed: Decimal = field(default=Decimal("0"))
    
    def to_dict(self):
        d = asdict(self)
        d.pop("selected_lots", None)
        return d


@dataclass
class RebalancingPlan:
    """Complete rebalancing plan"""
    trades: List[RebalancingTrade]
    total_buy_value: Decimal
    total_sell_value: Decimal
    estimated_fees: Decimal
    net_impact: Decimal
    cash_required: Decimal
    skipped_symbols: List[str] = None  # Symbols that could not be traded
    skipped_reasons: Dict[str, str] = None  # symbol -> reason
    
    def __post_init__(self):
        if self.skipped_symbols is None:
            self.skipped_symbols = []
        if self.skipped_reasons is None:
            self.skipped_reasons = {}
    
    def to_dict(self):
        return {
            "trades": [t.to_dict() for t in self.trades],
            "total_buy_value": self.total_buy_value,
            "total_sell_value": self.total_sell_value,
            "estimated_fees": self.estimated_fees,
            "net_impact": self.net_impact,
            "cash_required": self.cash_required,
            "skipped_symbols": self.skipped_symbols,
            "skipped_reasons": self.skipped_reasons,
        }


class RebalancingCalculator:
    """
    Portfolio rebalancing calculator
    """
    
    def __init__(
        self,
        fee_rate: float = float(KRXFeeRates.ETF_COMMISSION),  # 0.15% (conservative estimate incl. tax)
        rebalancing_threshold: float = 0.05,  # 5% drift triggers rebalance
        min_trade_value: Decimal = Decimal("50000"),  # Minimum 50K KRW per trade
    ):
        """
        Initialize calculator
        
        Args:
            fee_rate: Trading fee rate (default from KRXFeeRates.ETF_COMMISSION = 0.15%)
            rebalancing_threshold: Minimum drift to trigger rebalance
            min_trade_value: Minimum trade value to avoid dust trades
        """
        self.fee_rate = fee_rate
        self.rebalancing_threshold = rebalancing_threshold
        self.min_trade_value = min_trade_value
    
    async def calculate_rebalancing_trades(
        self,
        current_positions: List[CurrentPosition],
        target_allocation: Dict[str, float],
        total_value: Decimal,
        available_cash: Optional[Decimal] = None,
        threshold: Optional[float] = None,
        current_prices: Optional[Dict[str, Decimal]] = None,
    ) -> RebalancingPlan:
        """
        Calculate trades needed to rebalance portfolio
        
        Args:
            current_positions: List of current positions
            target_allocation: Target weights (symbol -> weight)
            total_value: Total portfolio value (including cash)
            available_cash: Available cash for buying
            threshold: Custom rebalancing threshold (override default)
        
        Returns:
            RebalancingPlan with list of trades
        """
        threshold = threshold or self.rebalancing_threshold
        
        # Validate target allocation sums to 1.0
        total_target_weight = sum(target_allocation.values())
        
        if not (0.99 <= total_target_weight <= 1.01):
            logger.warning(f"Target allocation sums to {total_target_weight}, normalizing")
            # Normalize
            target_allocation = {
                symbol: weight / total_target_weight
                for symbol, weight in target_allocation.items()
            }
        
        # Calculate current allocation
        current_allocation = {
            pos.symbol: pos.weight
            for pos in current_positions
        }
        
        # Find symbols that need rebalancing
        trades = []
        skipped_symbols = []
        skipped_reasons: Dict[str, str] = {}
        
        for symbol, target_weight in target_allocation.items():
            current_weight = current_allocation.get(symbol, 0.0)
            drift = abs(target_weight - current_weight)
            
            # Skip if drift is below threshold
            if drift < threshold:
                logger.debug(f"Skipping {symbol}: drift {drift:.2%} < threshold {threshold:.2%}")
                continue
            
            # Calculate target value
            target_value = total_value * Decimal(str(target_weight))
            
            # Find current position
            current_pos = next((p for p in current_positions if p.symbol == symbol), None)
            current_value = current_pos.market_value if current_pos else Decimal("0")
            
            # Calculate trade value
            trade_value = target_value - current_value
            
            # Skip small trades
            if abs(trade_value) < self.min_trade_value:
                logger.debug(f"Skipping {symbol}: trade value {trade_value:,.0f} below minimum")
                continue
            
            # Determine side and quantity
            if trade_value > 0:
                # Need to buy
                side = "buy"
                if current_pos and current_pos.current_price and current_pos.current_price > 0:
                    price = current_pos.current_price
                elif current_prices and symbol in current_prices and current_prices[symbol] > 0:
                    price = current_prices[symbol]
                else:
                    reason = f"no current price available for buy trade"
                    logger.warning(f"Skipping {symbol}: {reason}")
                    skipped_symbols.append(symbol)
                    skipped_reasons[symbol] = reason
                    continue
                quantity = int(trade_value / price)
            else:
                # Need to sell
                side = "sell"
                if not current_pos or not current_pos.current_price or current_pos.current_price <= 0:
                    reason = f"no current price available for sell trade"
                    logger.warning(f"Skipping {symbol}: {reason}")
                    skipped_symbols.append(symbol)
                    skipped_reasons[symbol] = reason
                    continue
                price = current_pos.current_price
                quantity = int(abs(trade_value) / price)
            
            if quantity > 0:
                trade = RebalancingTrade(
                    symbol=symbol,
                    side=side,
                    quantity=quantity,
                    price=price,
                    value=abs(trade_value),
                    current_weight=current_weight,
                    target_weight=target_weight,
                    drift=drift
                )
                
                trades.append(trade)
        
        # Second pass: sell positions not in target allocation (should be fully liquidated)
        for pos in current_positions:
            if pos.symbol not in target_allocation:
                current_weight = current_allocation.get(pos.symbol, 0.0)
                drift = current_weight  # 100% drift from target weight of 0%
                
                if drift < threshold:
                    continue
                
                market_value = getattr(pos, 'market_value', None)
                if market_value is None and pos.current_price:
                    market_value = pos.current_price * pos.quantity
                
                if market_value and abs(market_value) < self.min_trade_value:
                    continue
                
                if pos.current_price and pos.current_price > 0:
                    trade = RebalancingTrade(
                        symbol=pos.symbol,
                        side="sell",
                        quantity=pos.quantity,
                        price=pos.current_price,
                        value=market_value or Decimal("0"),
                        current_weight=current_weight,
                        target_weight=0.0,
                        drift=drift,
                    )
                    trades.append(trade)
        
        # Calculate totals
        total_buy_value = sum((t.value for t in trades if t.side == "buy"), Decimal("0"))
        total_sell_value = sum((t.value for t in trades if t.side == "sell"), Decimal("0"))
        estimated_fees = (total_buy_value + total_sell_value) * Decimal(str(self.fee_rate))
        net_impact = total_sell_value - total_buy_value - estimated_fees
        cash_required = total_buy_value + estimated_fees - total_sell_value
        
        # Check if sufficient cash
        if available_cash is not None and cash_required > available_cash:
            logger.warning(
                f"Insufficient cash: need {cash_required:,.0f}, have {available_cash:,.0f}"
            )
            # Adjust trades to fit cash constraint
            trades = self._adjust_for_cash_constraint(
                trades, available_cash, total_sell_value
            )
            # Recalculate summary after cash constraint adjustment
            total_buy_value = sum((t.value for t in trades if t.side == "buy"), Decimal("0"))
            total_sell_value = sum((t.value for t in trades if t.side == "sell"), Decimal("0"))
            estimated_fees = (total_buy_value + total_sell_value) * Decimal(str(self.fee_rate))
            net_impact = total_sell_value - total_buy_value - estimated_fees
            cash_required = total_buy_value + estimated_fees - total_sell_value
        
        # Sort trades: sells first, then buys
        trades.sort(key=lambda t: (t.side != "sell", -t.drift))
        
        plan = RebalancingPlan(
            trades=trades,
            total_buy_value=total_buy_value,
            total_sell_value=total_sell_value,
            estimated_fees=estimated_fees,
            net_impact=net_impact,
            cash_required=cash_required,
            skipped_symbols=skipped_symbols,
            skipped_reasons=skipped_reasons
        )
        
        logger.info(
            f"Calculated {len(trades)} trades: "
            f"buy {total_buy_value:,.0f}, sell {total_sell_value:,.0f}, "
            f"fees {estimated_fees:,.0f}, net {net_impact:,.0f}"
        )
        
        return plan
    
    def _adjust_for_cash_constraint(
        self,
        trades: List[RebalancingTrade],
        available_cash: Decimal,
        total_sell_value: Decimal
    ) -> List[RebalancingTrade]:
        """
        Adjust trades to fit cash constraint
        
        Prioritizes trades with highest drift
        
        Args:
            trades: Original trades
            available_cash: Available cash
            total_sell_value: Total value from sell orders
        
        Returns:
            Adjusted trades
        """
        # Calculate available cash after sells
        cash_after_sells = available_cash + total_sell_value
        
        # Separate buy and sell trades
        sell_trades = [t for t in trades if t.side == "sell"]
        buy_trades = [t for t in trades if t.side == "buy"]
        
        # Sort buy trades by drift (prioritize highest drift)
        buy_trades.sort(key=lambda t: t.drift, reverse=True)
        
        # Add buy trades until cash runs out
        adjusted_buys = []
        remaining_cash = cash_after_sells
        
        for trade in buy_trades:
            trade_cost = trade.value + (trade.value * Decimal(str(self.fee_rate)))
            
            if trade_cost <= remaining_cash:
                adjusted_buys.append(trade)
                remaining_cash -= trade_cost
            else:
                # Partial fill
                affordable_quantity = int(remaining_cash / (trade.price * (Decimal("1") + Decimal(str(self.fee_rate)))))
                
                if affordable_quantity > 0:
                    adjusted_trade = RebalancingTrade(
                        symbol=trade.symbol,
                        side=trade.side,
                        quantity=affordable_quantity,
                        price=trade.price,
                        value=affordable_quantity * trade.price,
                        current_weight=trade.current_weight,
                        target_weight=trade.target_weight,
                        drift=trade.drift
                    )
                    adjusted_buys.append(adjusted_trade)
                
                break
        
        return sell_trades + adjusted_buys
    
    def calculate_drift(
        self,
        current_positions: List[CurrentPosition],
        target_allocation: Dict[str, float]
    ) -> Dict[str, float]:
        """
        Calculate drift for each position
        
        Args:
            current_positions: Current positions
            target_allocation: Target allocation
        
        Returns:
            Dictionary of symbol -> drift
        """
        drifts = {}
        
        for symbol, target_weight in target_allocation.items():
            current_pos = next((p for p in current_positions if p.symbol == symbol), None)
            current_weight = current_pos.weight if current_pos else 0.0
            
            drifts[symbol] = abs(target_weight - current_weight)
        
        return drifts
    
    def should_rebalance(
        self,
        current_positions: List[CurrentPosition],
        target_allocation: Dict[str, float],
        threshold: Optional[float] = None
    ) -> bool:
        """
        Determine if portfolio should be rebalanced
        
        Args:
            current_positions: Current positions
            target_allocation: Target allocation
            threshold: Custom threshold
        
        Returns:
            True if any position drifts beyond threshold
        """
        threshold = threshold or self.rebalancing_threshold
        
        drifts = self.calculate_drift(current_positions, target_allocation)
        
        max_drift = max(drifts.values()) if drifts else 0.0
        
        logger.info(f"Max drift: {max_drift:.2%}, threshold: {threshold:.2%}")
        
        return max_drift >= threshold
    
    def optimize_for_taxes(
        self,
        trades: List[RebalancingTrade],
        tax_lots: Dict[str, List[Dict]],
        recent_buys: Optional[Dict[str, List[Dict]]] = None,
        reference_date: Optional[date] = None,
    ) -> List[RebalancingTrade]:
        """
        Optimise trade execution for tax efficiency using HIFO lot selection
        and wash-sale rule detection.

        HIFO (Highest In, First Out) sells lots with the highest cost basis
        first, minimising realised capital gains (or maximising losses that
        can offset other gains).

        Wash-sale rule: if a *substantially identical* security was purchased
        within 30 calendar days before **or** after a loss-realising sale, the
        loss is disallowed for tax purposes.  We flag such trades so the
        caller can warn the user or adjust execution.

        Args:
            trades: Original rebalancing trades.
            tax_lots: Tax-lot information per symbol.
                Each lot dict must contain:
                  - cost_basis  (Decimal | float): per-share cost basis
                  - quantity    (int):              shares in the lot
                  - acquired    (str|date):         acquisition date (ISO)
                Optional:
                  - lot_id      (str):              identifier for audit trail
            recent_buys: Optional mapping of symbol ➔ list of recent buy
                records (each with "date" and optional "quantity" keys).
                Used for wash-sale lookback.  If ``None``, wash-sale
                detection is skipped.
            reference_date: Date to use for wash-sale window calculation.
                Defaults to ``date.today()``.

        Returns:
            Trades with ``selected_lots`` populated for sell orders and
            ``wash_sale_disallowed`` set to the disallowed loss amount
            (``Decimal("0")`` when no wash-sale applies).
        """
        ref_date = reference_date or date.today()
        wash_window = timedelta(days=30)

        optimised: List[RebalancingTrade] = []

        for trade in trades:
            if trade.side != "sell":
                # Buy trades pass through unchanged
                optimised.append(trade)
                continue

            lots = tax_lots.get(trade.symbol, [])
            if not lots:
                logger.debug(
                    f"No tax lots for {trade.symbol} -- skipping HIFO"
                )
                optimised.append(trade)
                continue

            # ----------------------------------------------------------
            # 1. Sort lots by cost_basis descending (HIFO)
            # ----------------------------------------------------------
            sorted_lots = sorted(
                lots,
                key=lambda lot: Decimal(str(lot.get("cost_basis", 0))),
                reverse=True,
            )

            remaining_qty = trade.quantity
            selected: List[Dict] = []
            total_cost_basis_value = Decimal("0")

            for lot in sorted_lots:
                if remaining_qty <= 0:
                    break

                lot_qty = int(lot.get("quantity", 0))
                lot_cost = Decimal(str(lot.get("cost_basis", 0)))

                sell_qty = min(remaining_qty, lot_qty)

                selected.append({
                    "lot_id": lot.get("lot_id", ""),
                    "cost_basis": lot_cost,
                    "quantity": sell_qty,
                    "acquired": str(lot.get("acquired", "")),
                })

                total_cost_basis_value += lot_cost * sell_qty
                remaining_qty -= sell_qty

            # ----------------------------------------------------------
            # 2. Wash-sale detection
            # ----------------------------------------------------------
            wash_sale_disallowed = Decimal("0")

            if recent_buys and trade.symbol in recent_buys:
                # Realised P/L for the sold lots
                sale_proceeds = trade.price * trade.quantity
                realised_pl = sale_proceeds - total_cost_basis_value

                if realised_pl < 0:
                    # Loss - check if any buy within 30 days
                    loss_amount = abs(realised_pl)

                    for buy_record in recent_buys[trade.symbol]:
                        buy_date_raw = buy_record.get("date")
                        if buy_date_raw is None:
                            continue
                        if isinstance(buy_date_raw, str):
                            try:
                                buy_date = date.fromisoformat(buy_date_raw)
                            except ValueError:
                                continue
                        else:
                            buy_date = buy_date_raw

                        if abs((buy_date - ref_date).days) <= wash_window.days:
                            # Wash sale triggered
                            wash_sale_disallowed = loss_amount
                            logger.warning(
                                f"Wash-sale detected for {trade.symbol}: "
                                f"buy on {buy_date} within 30-day window. "
                                f"Disallowed loss: {loss_amount:,.0f}"
                            )
                            break  # One match is sufficient to flag

            # ----------------------------------------------------------
            # 3. Build optimised trade
            # ----------------------------------------------------------
            optimised_trade = RebalancingTrade(
                symbol=trade.symbol,
                side=trade.side,
                quantity=trade.quantity,
                price=trade.price,
                value=trade.value,
                current_weight=trade.current_weight,
                target_weight=trade.target_weight,
                drift=trade.drift,
                selected_lots=selected,
                wash_sale_disallowed=wash_sale_disallowed,
            )
            optimised.append(optimised_trade)

        sell_count = sum(1 for t in optimised if t.selected_lots)
        wash_count = sum(
            1 for t in optimised if t.wash_sale_disallowed > 0
        )
        logger.info(
            f"Tax optimisation complete: {sell_count} sell trades with "
            f"HIFO lot selection, {wash_count} wash-sale warnings"
        )

        return optimised
