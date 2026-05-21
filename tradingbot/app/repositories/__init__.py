"""
Paper Trading Repositories
===========================

Repository pattern for paper trading data persistence.

This module implements the repository pattern to decouple the paper trading
engine from direct database access, following Clean Architecture principles.
"""
from .paper_trade_repository import PaperTradeRepository

__all__ = ["PaperTradeRepository"]
