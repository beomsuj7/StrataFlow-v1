"""
Advanced Risk Management Rules
===============================

Portfolio-level risk controls:
- Daily Drawdown Stop: Halt trading if daily loss exceeds threshold
- Sector Exposure Limit: Enforce maximum % exposure per sector
- Position Concentration: Limit single position size
- Correlation Risk: Limit correlated positions
- Volatility Scaling: Adjust position sizes based on volatility

Usage:
    from shared.risk import RiskManager, DailyDrawdownRule, SectorExposureRule
    
    risk_manager = RiskManager()
    risk_manager.add_rule(DailyDrawdownRule(max_daily_loss_pct=3.0))
    risk_manager.add_rule(SectorExposureRule(max_sector_pct=30.0))
    
    # Check before order
    if risk_manager.can_open_position(symbol, quantity, price):
        # Execute order
        pass
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from dataclasses import dataclass
from enum import Enum

from shared.core.logger import get_logger
from shared.core.timezone import KST

import numpy as np

logger = get_logger(__name__)


class RiskViolationType(Enum):
    """Types of risk violations"""
    DAILY_DRAWDOWN = "DAILY_DRAWDOWN"
    SECTOR_EXPOSURE = "SECTOR_EXPOSURE"
    POSITION_CONCENTRATION = "POSITION_CONCENTRATION"
    TOTAL_EXPOSURE = "TOTAL_EXPOSURE"
    CORRELATION_RISK = "CORRELATION_RISK"
    VOLATILITY_THRESHOLD = "VOLATILITY_THRESHOLD"


@dataclass
class RiskViolation:
    """Risk rule violation"""
    violation_type: RiskViolationType
    severity: str  # WARNING, CRITICAL
    message: str
    current_value: float
    limit_value: float
    timestamp: datetime
    symbol: Optional[str] = None
    
    def __repr__(self) -> str:
        return (f"RiskViolation({self.violation_type.value}, {self.severity}, "
                f"'{self.message}', current={self.current_value:.2f}, "
                f"limit={self.limit_value:.2f})")


class RiskRule(ABC):
    """
    Abstract base class for risk rules
    """
    
    def __init__(self, name: str, enabled: bool = True):
        """
        Initialize risk rule
        
        Args:
            name: Rule name
            enabled: Whether rule is active
        """
        self.name = name
        self.enabled = enabled
        
    @abstractmethod
    def check(
        self,
        portfolio_state: Dict,
        symbol: str,
        quantity: int,
        price: Decimal,
        side: str
    ) -> Optional[RiskViolation]:
        """
        Check if proposed trade violates rule
        
        Args:
            portfolio_state: Current portfolio state
            symbol: Symbol to trade
            quantity: Trade quantity
            price: Trade price
            side: BUY or SELL
            
        Returns:
            RiskViolation if rule violated, None if OK
        """
        pass
    
    def enable(self) -> None:
        """Enable rule"""
        self.enabled = True
        logger.info(f"Risk rule enabled: {self.name}")
    
    def disable(self) -> None:
        """Disable rule"""
        self.enabled = False
        logger.warning(f"Risk rule disabled: {self.name}")


class DailyDrawdownRule(RiskRule):
    """
    Daily Drawdown Stop
    
    Halts trading if portfolio drops by X% from today's starting equity.
    Resets at market open each day.
    
    Example:
        Start of day: 10M KRW
        Max daily loss: 3%
        Stop threshold: 9.7M KRW
        
        If equity drops below 9.7M, reject all new BUY orders for rest of day.
    """
    
    def __init__(
        self,
        max_daily_loss_pct: float = 3.0,
        allow_closing_only: bool = True,
        reset_time: str = "09:00"
    ):
        """
        Initialize daily drawdown rule
        
        Args:
            max_daily_loss_pct: Maximum daily loss as percentage (e.g., 3.0 = 3%)
            allow_closing_only: Allow closing positions when stopped
            reset_time: Daily reset time (HH:MM)
        """
        super().__init__("Daily Drawdown Stop")
        self.max_daily_loss_pct = max_daily_loss_pct
        self.allow_closing_only = allow_closing_only
        self.reset_time = reset_time
        
        # State tracking
        self.daily_start_equity: Optional[Decimal] = None
        self.current_date: Optional[date] = None
        self.is_stopped = False
        
    def check(
        self,
        portfolio_state: Dict,
        symbol: str,
        quantity: int,
        price: Decimal,
        side: str
    ) -> Optional[RiskViolation]:
        """Check daily drawdown"""
        if not self.enabled:
            return None
        
        current_equity = Decimal(str(portfolio_state.get('equity', 0)))
        timestamp = portfolio_state.get('timestamp', datetime.now(KST))
        today = timestamp.date()
        
        # Reset daily tracking
        if self.current_date != today:
            self._reset_daily(current_equity, today)
        
        # Calculate daily P&L
        if self.daily_start_equity is None or self.daily_start_equity == 0:
            return None  # Can't calculate yet
        
        daily_pnl_pct = float((current_equity - self.daily_start_equity) / self.daily_start_equity * 100)
        
        # Check if drawdown exceeded
        if daily_pnl_pct < -self.max_daily_loss_pct:
            if not self.is_stopped:
                logger.critical(f"DAILY DRAWDOWN STOP TRIGGERED: "
                              f"{daily_pnl_pct:.2f}% loss (limit: {self.max_daily_loss_pct}%)")
                self.is_stopped = True
            
            # Allow closing positions if configured
            if self.allow_closing_only and side == "SELL":
                return None  # Allow exit
            
            # Block all trades (BUY and SELL)
            return RiskViolation(
                violation_type=RiskViolationType.DAILY_DRAWDOWN,
                severity="CRITICAL",
                message=f"Daily drawdown stop active: {daily_pnl_pct:.2f}% loss",
                current_value=-daily_pnl_pct,
                limit_value=self.max_daily_loss_pct,
                timestamp=timestamp,
                symbol=symbol
            )
        
        return None
    
    def _reset_daily(self, current_equity: Decimal, today: date) -> None:
        """Reset daily tracking"""
        self.daily_start_equity = current_equity
        self.current_date = today
        self.is_stopped = False
        logger.info(f"Daily drawdown rule reset: start_equity={current_equity:,.0f}")
    
    @property
    def daily_pnl_pct(self) -> Optional[float]:
        """Get current daily P&L percentage"""
        if self.daily_start_equity is None:
            return None
        # Would need current equity from portfolio
        return None


class SectorExposureRule(RiskRule):
    """
    Sector Exposure Limit
    
    Limits maximum portfolio exposure to any single sector.
    
    Example:
        Max sector exposure: 30%
        If Technology already = 28%, reject new tech stock BUY.
    """
    
    def __init__(
        self,
        max_sector_pct: float = 30.0,
        sector_mapping: Optional[Dict[str, str]] = None
    ):
        """
        Initialize sector exposure rule
        
        Args:
            max_sector_pct: Maximum % of portfolio in one sector
            sector_mapping: Dict of symbol -> sector (e.g., {"005930": "Technology"})
        """
        super().__init__("Sector Exposure Limit")
        self.max_sector_pct = max_sector_pct
        self.sector_mapping = sector_mapping or {}
        
        # Cache sector exposures
        self.sector_exposures: Dict[str, float] = {}
        
    def set_sector_mapping(self, mapping: Dict[str, str]) -> None:
        """Update sector mapping"""
        self.sector_mapping.update(mapping)
    
    def update_exposure(self, symbol: str, value: Decimal, total_value: Decimal) -> None:
        """Update sector exposure calculation for a single symbol"""
        sector = self.sector_mapping.get(symbol, "Unknown")
        exposure_pct = float(value / total_value * 100) if total_value > 0 else 0
        self.sector_exposures[sector] = exposure_pct

    def reset_exposures(self) -> None:
        """Reset cached sector exposures for recalculation"""
        self.sector_exposures.clear()
    
    def check(
        self,
        portfolio_state: Dict,
        symbol: str,
        quantity: int,
        price: Decimal,
        side: str
    ) -> Optional[RiskViolation]:
        """Check sector exposure"""
        if not self.enabled or side == "SELL":
            return None  # Only check on BUY
        
        # Get sector
        sector = self.sector_mapping.get(symbol, "Unknown")
        if sector == "Unknown":
            logger.warning(f"No sector mapping for {symbol}")
            return None
        
        # Calculate new exposure if trade executes
        total_equity = Decimal(str(portfolio_state.get('equity', 1)))
        trade_value = price * Decimal(quantity)
        
        # Current sector exposure
        current_exposure = self._calculate_sector_exposure(
            portfolio_state, sector, total_equity
        )
        
        # Proposed new exposure
        new_exposure_pct = current_exposure + float(trade_value / total_equity * 100)
        
        # Check limit
        if new_exposure_pct > self.max_sector_pct:
            return RiskViolation(
                violation_type=RiskViolationType.SECTOR_EXPOSURE,
                severity="WARNING",
                message=f"Sector {sector} exposure would exceed limit: "
                       f"{new_exposure_pct:.1f}% > {self.max_sector_pct}%",
                current_value=new_exposure_pct,
                limit_value=self.max_sector_pct,
                timestamp=portfolio_state.get('timestamp', datetime.now(KST)),
                symbol=symbol
            )
        
        return None
    
    def _calculate_sector_exposure(
        self,
        portfolio_state: Dict,
        sector: str,
        total_equity: Decimal
    ) -> float:
        """Calculate current sector exposure percentage"""
        positions = portfolio_state.get('positions', {})
        sector_value = Decimal('0')
        
        for sym, pos in positions.items():
            if self.sector_mapping.get(sym) == sector:
                position_value = Decimal(str(pos.get('market_value', 0)))
                sector_value += position_value
        
        exposure_pct = float(sector_value / total_equity * 100) if total_equity > 0 else 0
        return exposure_pct


class PositionConcentrationRule(RiskRule):
    """
    Position Concentration Limit
    
    Limits single position size as % of portfolio.
    
    Example:
        Max position size: 20%
        Portfolio: 10M
        Max position value: 2M
    """
    
    def __init__(
        self,
        max_position_pct: float = 20.0,
        include_unrealized: bool = True
    ):
        """
        Initialize position concentration rule
        
        Args:
            max_position_pct: Max position size as % of portfolio
            include_unrealized: Include unrealized P&L in calculation
        """
        super().__init__("Position Concentration Limit")
        self.max_position_pct = max_position_pct
        self.include_unrealized = include_unrealized
    
    def check(
        self,
        portfolio_state: Dict,
        symbol: str,
        quantity: int,
        price: Decimal,
        side: str
    ) -> Optional[RiskViolation]:
        """Check position concentration"""
        if not self.enabled or side == "SELL":
            return None
        
        total_equity = Decimal(str(portfolio_state.get('equity', 1)))
        max_position_value = total_equity * Decimal(str(self.max_position_pct / 100))
        
        # Current position value
        positions = portfolio_state.get('positions', {})
        current_position = positions.get(symbol, {})
        current_qty = current_position.get('quantity', 0)
        current_value = Decimal(str(current_position.get('market_value', 0)))
        
        # Proposed new position
        new_qty = current_qty + quantity
        new_value = price * Decimal(new_qty)
        new_position_pct = float(new_value / total_equity * 100)
        
        # Check limit
        if new_value > max_position_value:
            return RiskViolation(
                violation_type=RiskViolationType.POSITION_CONCENTRATION,
                severity="WARNING",
                message=f"Position size would exceed limit: "
                       f"{new_position_pct:.1f}% > {self.max_position_pct}%",
                current_value=new_position_pct,
                limit_value=self.max_position_pct,
                timestamp=portfolio_state.get('timestamp', datetime.now(KST)),
                symbol=symbol
            )
        
        return None


class CorrelationRiskRule(RiskRule):
    """
    Correlation Risk Limit

    Prevents adding a new position that is highly correlated with an
    existing position, thereby reducing inadvertent concentration.

    ``price_history`` must be fed externally (symbol -> list[float] of 
    recent close prices).  When fewer than ``min_observations`` data 
    points exist for either symbol, the check is skipped (fail-open).

    Example:
        max_correlation = 0.85
        If Samsung (005930) and SK Hynix (000660) have ρ = 0.92,
        reject new BUY for 000660 when 005930 is already held.
    """

    def __init__(
        self,
        max_correlation: float = 0.85,
        min_observations: int = 20,
    ) -> None:
        super().__init__("Correlation Risk")
        self.max_correlation = max_correlation
        self.min_observations = min_observations
        # symbol -> list[float] -- injected by engine / orchestrator
        self.price_history: Dict[str, List[float]] = {}

    def set_price_history(self, history: Dict[str, List[float]]) -> None:
        """Update the price-history snapshot used for correlation calc."""
        self.price_history = history

    def check(
        self,
        portfolio_state: Dict,
        symbol: str,
        quantity: int,
        price: Decimal,
        side: str,
    ) -> Optional[RiskViolation]:
        if not self.enabled or side == "SELL":
            return None

        positions = portfolio_state.get("positions", {})
        new_prices = self.price_history.get(symbol)
        if new_prices is None or len(new_prices) < self.min_observations:
            return None  # Not enough data -- fail-open

        for held_sym in positions:
            if held_sym == symbol:
                continue
            held_prices = self.price_history.get(held_sym)
            if held_prices is None or len(held_prices) < self.min_observations:
                continue

            # Truncate to same length
            n = min(len(new_prices), len(held_prices))
            a = np.array(new_prices[-n:])
            b = np.array(held_prices[-n:])

            # Pearson correlation (suppress divide-by-zero for flat series)
            with np.errstate(divide="ignore", invalid="ignore"):
                corr_matrix = np.corrcoef(a, b)
            corr = float(corr_matrix[0, 1]) if corr_matrix.shape == (2, 2) else 0.0

            if np.isnan(corr):
                continue

            if abs(corr) > self.max_correlation:
                return RiskViolation(
                    violation_type=RiskViolationType.CORRELATION_RISK,
                    severity="WARNING",
                    message=(
                        f"High correlation with existing position: "
                        f"ρ({symbol}, {held_sym}) = {corr:.3f} > {self.max_correlation}"
                    ),
                    current_value=abs(corr),
                    limit_value=self.max_correlation,
                    timestamp=portfolio_state.get("timestamp", datetime.now(KST)),
                    symbol=symbol,
                )
        return None


class VolatilityScalingRule(RiskRule):
    """
    Volatility-Based Position Scaling

    Scales position size down when the symbol's recent volatility exceeds
    a threshold.  If the proposed *quantity × price* violates the scaled
    limit, a RISK_VIOLATION is returned.

    ``recent_volatility`` is injected externally as a dict of
    symbol -> annualised standard deviation (σ) of daily returns.

    Example:
        base_max_pct = 20%          (max position when vol is LOW)
        vol_threshold = 0.30        (30% annualised)
        scale_factor  = 0.5         (halve limit when vol >= threshold)
    """

    def __init__(
        self,
        base_max_position_pct: float = 20.0,
        vol_threshold: float = 0.30,
        high_vol_scale: float = 0.5,
    ) -> None:
        super().__init__("Volatility Scaling")
        self.base_max_pct = base_max_position_pct
        self.vol_threshold = vol_threshold
        self.high_vol_scale = high_vol_scale
        # symbol -> annualised σ -- injected by engine
        self.recent_volatility: Dict[str, float] = {}

    def set_volatility(self, volatility: Dict[str, float]) -> None:
        """Update the per-symbol volatility snapshot."""
        self.recent_volatility = volatility

    def check(
        self,
        portfolio_state: Dict,
        symbol: str,
        quantity: int,
        price: Decimal,
        side: str,
    ) -> Optional[RiskViolation]:
        if not self.enabled or side == "SELL":
            return None

        vol = self.recent_volatility.get(symbol)
        if vol is None:
            return None  # Unknown vol -- fail-open

        # Determine effective limit
        effective_max_pct = self.base_max_pct
        if vol >= self.vol_threshold:
            effective_max_pct = self.base_max_pct * self.high_vol_scale

        total_equity = Decimal(str(portfolio_state.get("equity", 1)))
        max_value = total_equity * Decimal(str(effective_max_pct / 100))

        # Existing + proposed
        positions = portfolio_state.get("positions", {})
        current_value = Decimal(str(positions.get(symbol, {}).get("market_value", 0)))
        proposed_value = current_value + price * Decimal(quantity)
        pct = float(proposed_value / total_equity * 100) if total_equity > 0 else 0

        if proposed_value > max_value:
            return RiskViolation(
                violation_type=RiskViolationType.VOLATILITY_THRESHOLD,
                severity="WARNING",
                message=(
                    f"Position scaled by volatility: σ={vol:.2%}, "
                    f"effective limit={effective_max_pct:.1f}%, "
                    f"proposed={pct:.1f}%"
                ),
                current_value=pct,
                limit_value=effective_max_pct,
                timestamp=portfolio_state.get("timestamp", datetime.now(KST)),
                symbol=symbol,
            )
        return None


class RiskManager:
    """
    Centralized risk management system
    
    Manages multiple risk rules and enforces portfolio-level constraints.
    """
    
    def __init__(self, strict_mode: bool = True):
        """
        Initialize risk manager
        
        Args:
            strict_mode: Block trades on any violation (vs. warning only)
        """
        self.strict_mode = strict_mode
        self.rules: List[RiskRule] = []
        self.violations: List[RiskViolation] = []
        
    def add_rule(self, rule: RiskRule) -> None:
        """Add risk rule"""
        self.rules.append(rule)
        logger.info(f"Risk rule added: {rule.name}")
    
    def remove_rule(self, rule_name: str) -> None:
        """Remove risk rule by name"""
        self.rules = [r for r in self.rules if r.name != rule_name]
        logger.info(f"Risk rule removed: {rule_name}")
    
    def can_open_position(
        self,
        portfolio_state: Dict,
        symbol: str,
        quantity: int,
        price: Decimal,
        side: str = "BUY"
    ) -> Tuple[bool, List[RiskViolation]]:
        """
        Check if trade is allowed
        
        Args:
            portfolio_state: Current portfolio state
            symbol: Symbol to trade
            quantity: Trade quantity
            price: Trade price
            side: BUY or SELL
            
        Returns:
            (allowed: bool, violations: List[RiskViolation])
        """
        violations = []
        
        # Check all rules
        for rule in self.rules:
            if not rule.enabled:
                continue
            
            violation = rule.check(portfolio_state, symbol, quantity, price, side)
            if violation:
                violations.append(violation)
                
                # Log violation
                if violation.severity == "CRITICAL":
                    logger.critical(f"Risk violation: {violation}")
                else:
                    logger.warning(f"Risk violation: {violation}")
        
        # Store violations
        self.violations.extend(violations)
        
        # Determine if trade allowed
        if self.strict_mode:
            # Block on any violation
            allowed = len(violations) == 0
        else:
            # Block only on CRITICAL violations
            critical_violations = [v for v in violations if v.severity == "CRITICAL"]
            allowed = len(critical_violations) == 0
        
        return allowed, violations
    
    def get_recent_violations(self, hours: int = 24) -> List[RiskViolation]:
        """Get violations in last N hours"""
        cutoff = datetime.now(KST) - timedelta(hours=hours)
        return [v for v in self.violations if v.timestamp >= cutoff]
    
    def reset_violations(self) -> None:
        """Clear violation history"""
        self.violations = []
        logger.info("Risk violations reset")

