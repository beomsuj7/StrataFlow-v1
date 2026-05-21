"""
Trading Strategy Configuration
"""
from pydantic import Field


class TradingConfigMixin:
    """Trading strategy parameter fields."""

    strategy_initial_capital: int = Field(default=10_000_000, alias="STRATEGY_INITIAL_CAPITAL")
    strategy_max_positions: int = Field(default=10, alias="STRATEGY_MAX_POSITIONS")
    strategy_commission_rate: float = Field(default=0.003, alias="STRATEGY_COMMISSION_RATE")  # KRXFeeRates.BACKTEST
    strategy_risk_pct: float = Field(default=0.04, alias="STRATEGY_RISK_PCT")
    strategy_max_allocation: float = Field(default=0.20, alias="STRATEGY_MAX_ALLOCATION")
    strategy_slippage: float = Field(default=0.0030, alias="STRATEGY_SLIPPAGE")

    # Universe Filtering
    strategy_min_trading_value: int = Field(default=500_000_000, alias="STRATEGY_MIN_TRADING_VALUE")
    strategy_min_price: int = Field(default=1000, alias="STRATEGY_MIN_PRICE")

    # Strategy Parameters
    strategy_min_adx: int = Field(default=20, alias="STRATEGY_MIN_ADX")
    strategy_atr_sl: float = Field(default=1.5, alias="STRATEGY_ATR_SL")
    strategy_atr_tp: float = Field(default=8.0, alias="STRATEGY_ATR_TP")

    # Pyramiding & Averaging
    strategy_enable_add_on: bool = Field(default=False, alias="STRATEGY_ENABLE_ADD_ON")
    strategy_max_pyramid: int = Field(default=2, alias="STRATEGY_MAX_PYRAMID")
    strategy_max_water: int = Field(default=1, alias="STRATEGY_MAX_WATER")
    strategy_pyramid_trigger: float = Field(default=0.03, alias="STRATEGY_PYRAMID_TRIGGER")
    strategy_water_trigger: float = Field(default=-0.05, alias="STRATEGY_WATER_TRIGGER")
