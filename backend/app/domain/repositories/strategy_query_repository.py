"""
Strategy Query Repository Interface

Defines the contract for supplementary strategy queries
(account resolution, order fills, account-scoped listing)
that are not covered by the core IStrategyRepository.

Domain layer -- no infrastructure dependencies.
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from ..entities.strategy import Strategy, StrategyStatus
from ..entities.strategy_computation import OrderFillData


class IStrategyQueryRepository(ABC):
    """Supplementary query operations for strategy workflows."""

    @abstractmethod
    async def get_account_id_for_user(self, user_id: str) -> Optional[int]:
        """Return the first database account ID for the given user.

        Args:
            user_id: External user identifier.

        Returns:
            Integer account ID, or ``None`` if no account exists.
        """
        ...

    @abstractmethod
    async def get_account_ids_for_user(self, user_id: str) -> List[int]:
        """Return all database account IDs for the given user.

        Args:
            user_id: External user identifier.

        Returns:
            List of integer account IDs (may be empty).
        """
        ...

    @abstractmethod
    async def get_order_fills_for_strategy(
        self, strategy_id: str,
    ) -> List[OrderFillData]:
        """Fetch chronologically-ordered order fills for a strategy.

        Args:
            strategy_id: Strategy UUID as string.

        Returns:
            List of :class:`OrderFillData` value objects.
        """
        ...

    @abstractmethod
    async def count_active_strategies_for_account(
        self, account_id: int,
    ) -> int:
        """Count ACTIVE strategies for a specific account.

        Args:
            account_id: Database account ID.

        Returns:
            Number of active strategies.
        """
        ...

    @abstractmethod
    async def get_account_id_for_strategy(
        self, strategy_id: str,
    ) -> Optional[int]:
        """Return the account_id that owns the given strategy.

        Args:
            strategy_id: Strategy UUID as string.

        Returns:
            Integer account ID, or ``None`` if not found.
        """
        ...

    @abstractmethod
    async def list_strategies_by_account_ids(
        self,
        account_ids: List[int],
        status_filter: Optional[StrategyStatus] = None,
    ) -> List[Strategy]:
        """List strategies owned by the given accounts.

        Args:
            account_ids: Database account IDs to scope by.
            status_filter: Optional status filter.

        Returns:
            List of :class:`Strategy` domain entities ordered by
            ``created_at`` descending.
        """
        ...

    @abstractmethod
    async def get_watchlist_symbols_for_account(
        self, account_id: int,
    ) -> List[str]:
        """Return default watchlist symbols for the account's owner.

        Resolution: account → user → default watchlist → symbols.

        Args:
            account_id: Database account ID.

        Returns:
            List of symbol codes (may be empty).
        """
        ...
