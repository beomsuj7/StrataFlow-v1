"""
Risk Management System
======================

Advanced portfolio-level risk controls.

Features:
- Daily drawdown stops
- Sector exposure limits
- Position concentration limits
- Risk rule framework

Usage:
    from shared.risk import RiskManager, DailyDrawdownRule, SectorExposureRule
    
    risk_mgr = RiskManager()
    risk_mgr.add_rule(DailyDrawdownRule(max_daily_loss_pct=3.0))
    risk_mgr.add_rule(SectorExposureRule(max_sector_pct=30.0))
    
    allowed, violations = risk_mgr.can_open_position(
        portfolio_state=portfolio,
        symbol="005930",
        quantity=100,
        price=73000,
        side="BUY"
    )
"""

from .rules import (
    RiskManager,
    RiskRule,
    RiskViolation,
    RiskViolationType,
    DailyDrawdownRule,
    SectorExposureRule,
    PositionConcentrationRule
)

__all__ = [
    "RiskManager",
    "RiskRule",
    "RiskViolation",
    "RiskViolationType",
    "DailyDrawdownRule",
    "SectorExposureRule",
    "PositionConcentrationRule",
]

__version__ = "1.0.0"
