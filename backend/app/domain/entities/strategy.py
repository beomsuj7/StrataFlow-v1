"""
Strategy Domain Entity

Represents a trading strategy configuration.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class StrategyType(str, Enum):
    """Strategy type enumeration"""
    MOMENTUM = "MOMENTUM"
    MEAN_REVERSION = "MEAN_REVERSION"
    BREAKOUT = "BREAKOUT"
    ARBITRAGE = "ARBITRAGE"
    PAIRS_TRADING = "PAIRS_TRADING"
    NEWS_BASED = "NEWS_BASED"
    AI_DRIVEN = "AI_DRIVEN"
    META_STRATEGY = "META_STRATEGY"
    CUSTOM = "CUSTOM"


class StrategyStatus(str, Enum):
    """Strategy status enumeration"""
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    ARCHIVED = "ARCHIVED"


@dataclass
class StrategyParameter:
    """Strategy parameter definition"""
    name: str
    value: Any
    data_type: str  # int, float, str, bool, list, dict
    description: Optional[str] = None
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None


@dataclass
class StrategyPerformance:
    """Strategy performance metrics"""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: Decimal = Decimal("0")
    win_rate: Decimal = Decimal("0")
    average_win: Decimal = Decimal("0")
    average_loss: Decimal = Decimal("0")
    profit_factor: Decimal = Decimal("0")
    sharpe_ratio: Optional[Decimal] = None
    max_drawdown: Decimal = Decimal("0")
    last_calculated: datetime = field(default_factory=_now_kst)


@dataclass
class Strategy:
    """
    Domain entity representing a trading strategy.
    
    Pure business logic without infrastructure dependencies.
    """
    # Required fields first
    name: str
    strategy_type: StrategyType
    
    # Identity
    id: UUID = field(default_factory=uuid4)
    
    # Strategy details
    description: Optional[str] = None
    version: str = "1.0.0"
    
    # Configuration
    parameters: List[StrategyParameter] = field(default_factory=list)
    target_symbols: List[str] = field(default_factory=list)
    
    # Risk management
    max_position_size: Optional[Decimal] = None
    max_daily_loss: Optional[Decimal] = None
    max_drawdown_limit: Optional[Decimal] = None
    position_sizing_method: str = "FIXED"  # FIXED, PERCENTAGE, KELLY, etc.
    
    # Status and control
    status: StrategyStatus = StrategyStatus.DRAFT
    is_enabled: bool = False
    is_backtest_validated: bool = False
    
    # Performance
    performance: StrategyPerformance = field(default_factory=StrategyPerformance)
    
    # Timestamps
    created_at: datetime = field(default_factory=_now_kst)
    updated_at: datetime = field(default_factory=_now_kst)
    activated_at: Optional[datetime] = None
    last_executed: Optional[datetime] = None
    
    # Metadata
    created_by: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        """Validate strategy after initialization"""
        self.validate()
    
    def validate(self):
        """Validate strategy business rules"""
        if not self.name:
            raise ValueError("Strategy name is required")
        
        if not self.strategy_type:
            raise ValueError("Strategy type is required")
        
        if self.max_position_size is not None and self.max_position_size <= 0:
            raise ValueError("Max position size must be positive")
        
        if self.max_daily_loss is not None and self.max_daily_loss <= 0:
            raise ValueError("Max daily loss must be positive")
        
        if self.max_drawdown_limit is not None and self.max_drawdown_limit <= 0:
            raise ValueError("Max drawdown limit must be positive")
    
    def add_parameter(
        self,
        name: str,
        value: Any,
        data_type: str,
        description: Optional[str] = None,
        min_value: Optional[Any] = None,
        max_value: Optional[Any] = None
    ):
        """
        Add a parameter to the strategy.
        
        Args:
            name: Parameter name
            value: Parameter value
            data_type: Data type (int, float, str, bool, list, dict)
            description: Parameter description
            min_value: Minimum allowed value
            max_value: Maximum allowed value
        """
        # Check if parameter already exists
        existing = next((p for p in self.parameters if p.name == name), None)
        if existing:
            raise ValueError(f"Parameter '{name}' already exists")
        
        param = StrategyParameter(
            name=name,
            value=value,
            data_type=data_type,
            description=description,
            min_value=min_value,
            max_value=max_value
        )
        
        self.parameters.append(param)
        self.updated_at = _now_kst()
    
    def update_parameter(self, name: str, value: Any):
        """
        Update parameter value.
        
        Args:
            name: Parameter name
            value: New value
        """
        param = next((p for p in self.parameters if p.name == name), None)
        if not param:
            raise ValueError(f"Parameter '{name}' not found")
        
        # Validate against min/max if set
        if param.min_value is not None and value < param.min_value:
            raise ValueError(f"Value {value} below minimum {param.min_value}")
        
        if param.max_value is not None and value > param.max_value:
            raise ValueError(f"Value {value} above maximum {param.max_value}")
        
        param.value = value
        self.updated_at = _now_kst()
    
    def get_parameter(self, name: str) -> Optional[Any]:
        """Get parameter value by name"""
        param = next((p for p in self.parameters if p.name == name), None)
        return param.value if param else None
    
    def add_target_symbol(self, symbol: str):
        """Add a symbol to target list"""
        if symbol not in self.target_symbols:
            self.target_symbols.append(symbol)
            self.updated_at = _now_kst()
    
    def remove_target_symbol(self, symbol: str):
        """Remove a symbol from target list"""
        if symbol in self.target_symbols:
            self.target_symbols.remove(symbol)
            self.updated_at = _now_kst()
    
    def activate(self):
        """Activate the strategy for live trading"""
        if self.status == StrategyStatus.ACTIVE:
            raise ValueError("Strategy is already active")
        
        if not self.is_backtest_validated:
            raise ValueError("Strategy must be backtest validated before activation")
        
        if not self.target_symbols:
            raise ValueError("Strategy must have at least one target symbol")
        
        self.status = StrategyStatus.ACTIVE
        self.is_enabled = True
        self.activated_at = _now_kst()
        self.updated_at = _now_kst()
    
    def pause(self):
        """Pause strategy execution"""
        if self.status != StrategyStatus.ACTIVE:
            raise ValueError("Only active strategies can be paused")
        
        self.status = StrategyStatus.PAUSED
        self.is_enabled = False
        self.updated_at = _now_kst()
    
    def resume(self):
        """Resume paused strategy"""
        if self.status != StrategyStatus.PAUSED:
            raise ValueError("Only paused strategies can be resumed")
        
        self.status = StrategyStatus.ACTIVE
        self.is_enabled = True
        self.updated_at = _now_kst()
    
    def stop(self):
        """Stop strategy permanently"""
        self.status = StrategyStatus.STOPPED
        self.is_enabled = False
        self.updated_at = _now_kst()
    
    def archive(self):
        """Archive the strategy"""
        if self.status == StrategyStatus.ACTIVE:
            raise ValueError("Cannot archive active strategy")
        
        self.status = StrategyStatus.ARCHIVED
        self.is_enabled = False
        self.updated_at = _now_kst()
    
    def mark_as_validated(self):
        """Mark strategy as backtest validated"""
        self.is_backtest_validated = True
        self.updated_at = _now_kst()
    
    def record_execution(self):
        """Record that strategy was executed"""
        self.last_executed = _now_kst()
        self.updated_at = _now_kst()
    
    def update_performance(
        self,
        total_trades: int,
        winning_trades: int,
        losing_trades: int,
        total_pnl: Decimal,
        sharpe_ratio: Optional[Decimal] = None,
        max_drawdown: Optional[Decimal] = None
    ):
        """
        Update strategy performance metrics.
        
        Args:
            total_trades: Total number of trades
            winning_trades: Number of winning trades
            losing_trades: Number of losing trades
            total_pnl: Total profit/loss
            sharpe_ratio: Sharpe ratio
            max_drawdown: Maximum drawdown
        """
        self.performance.total_trades = total_trades
        self.performance.winning_trades = winning_trades
        self.performance.losing_trades = losing_trades
        self.performance.total_pnl = total_pnl
        
        # Calculate derived metrics
        if total_trades > 0:
            self.performance.win_rate = (
                Decimal(winning_trades) / Decimal(total_trades) * Decimal("100")
            )
        
        if sharpe_ratio is not None:
            self.performance.sharpe_ratio = sharpe_ratio
        
        if max_drawdown is not None:
            self.performance.max_drawdown = max_drawdown
        
        self.performance.last_calculated = _now_kst()
        self.updated_at = _now_kst()
    
    @property
    def is_active(self) -> bool:
        """Check if strategy is currently active"""
        return self.status == StrategyStatus.ACTIVE and self.is_enabled
    
    @property
    def can_execute(self) -> bool:
        """Check if strategy can execute trades"""
        return self.is_active and self.target_symbols
    
    @property
    def risk_check_enabled(self) -> bool:
        """Check if risk limits are configured"""
        return any([
            self.max_position_size is not None,
            self.max_daily_loss is not None,
            self.max_drawdown_limit is not None
        ])
    
    def __repr__(self) -> str:
        return (
            f"Strategy(name={self.name}, type={self.strategy_type}, "
            f"status={self.status}, symbols={len(self.target_symbols)}, "
            f"performance={self.performance.total_pnl})"
        )
