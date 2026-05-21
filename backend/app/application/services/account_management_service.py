"""Account management application service.

Orchestrates account balance queries, position listing, and ownership
verification through injected repositories.  All database access goes
through domain repository interfaces.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from shared.core.exceptions import RecordNotFoundError
from shared.core.logger import get_logger

from app.domain.entities.account import Account
from app.domain.entities.account_management import (
    AccountBalanceView,
    AccountPositionView,
    build_balance_view,
    build_position_view,
    validate_account_ownership,
)
from app.domain.repositories.account_repository import IAccountRepository
from app.domain.repositories.position_repository import IPositionRepository

logger = get_logger(__name__)


class AccountManagementService:
    """Application service for account balance and position queries.

    Args:
        account_repo: Account repository (domain interface).
        position_repo: Position repository (domain interface).
        stock_name_resolver: Async callable that maps a list of symbols to a
            dict of {symbol: name}.  Optional -- when not provided, positions
            will fall back to showing the symbol code as the name.
    """

    def __init__(
        self,
        account_repo: IAccountRepository,
        position_repo: IPositionRepository,
        stock_name_resolver: Optional[
            Callable[[List[str]], "__builtins__"]
        ] = None,
    ) -> None:
        self._account_repo = account_repo
        self._position_repo = position_repo
        self._stock_name_resolver = stock_name_resolver

    # -- helpers -------------------------------------------------------------

    async def _get_verified_account(
        self,
        account_number: str,
        user_id: int,
    ) -> Account:
        """Fetch an account and verify the caller owns it.

        Args:
            account_number: Account identifier string.
            user_id: Authenticated user's database PK.

        Returns:
            :class:`Account` entity.

        Raises:
            RecordNotFoundError: Account does not exist.
            AuthenticationError: Caller does not own the account.
        """
        account = await self._account_repo.get_by_account_number(account_number)
        if account is None:
            raise RecordNotFoundError(
                entity="Account",
                identifier=account_number,
            )
        validate_account_ownership(account, user_id)
        return account

    # -- public API ---------------------------------------------------------

    async def get_balance(
        self,
        account_number: str,
        user_id: int,
    ) -> AccountBalanceView:
        """Return the current balance summary for an account.

        Args:
            account_number: Account identifier.
            user_id: Authenticated user's database PK.

        Returns:
            Frozen :class:`AccountBalanceView`.

        Raises:
            RecordNotFoundError: Account not found.
            AuthenticationError: Ownership mismatch.
        """
        account = await self._get_verified_account(account_number, user_id)
        positions = await self._position_repo.list_by_account(
            account_id=account.id,
            include_closed=False,
        )
        logger.info("Balance retrieved for account %s", account_number)
        return build_balance_view(account, positions)

    async def get_positions(
        self,
        account_number: str,
        user_id: int,
        include_closed: bool = False,
    ) -> List[AccountPositionView]:
        """Return positions for an account.

        Args:
            account_number: Account identifier.
            user_id: Authenticated user's database PK.
            include_closed: Whether to include closed positions.

        Returns:
            List of frozen :class:`AccountPositionView`.

        Raises:
            RecordNotFoundError: Account not found.
            AuthenticationError: Ownership mismatch.
        """
        account = await self._get_verified_account(account_number, user_id)

        positions = await self._position_repo.list_by_account(
            account_id=account.id,
            include_closed=include_closed,
        )

        # Resolve stock names (N+1 prevention: batch lookup)
        stock_names: Dict[str, str] = {}
        if self._stock_name_resolver and positions:
            symbols = [pos.symbol for pos in positions]
            try:
                stock_names = await self._stock_name_resolver(symbols)
            except Exception:
                logger.warning("Stock name resolution failed; using symbol codes")

        views = [
            build_position_view(pos, account_number, stock_names.get(pos.symbol, ""))
            for pos in positions
        ]
        logger.info(
            "Positions retrieved for account %s (%d items)",
            account_number,
            len(views),
        )
        return views

    async def verify_ownership(
        self,
        account_number: str,
        user_id: int,
    ) -> Account:
        """Verify account ownership (used by sync endpoint).

        Args:
            account_number: Account identifier.
            user_id: Authenticated user's database PK.

        Returns:
            Verified :class:`Account` entity.

        Raises:
            RecordNotFoundError: Account not found.
            AuthenticationError: Ownership mismatch.
        """
        return await self._get_verified_account(account_number, user_id)

    async def ensure_account(
        self,
        account_number: str,
        user_id: int,
    ) -> Account:
        """계좌가 DB에 없으면 자동 생성한 뒤 반환한다.

        KIS 설정에서 계좌번호를 저장한 뒤 동기화/조회를 시도할 때,
        아직 DB에 해당 계좌가 없으면 자동으로 생성한다.

        Args:
            account_number: KIS 계좌번호.
            user_id: 인증된 사용자의 DB PK.

        Returns:
            기존 또는 새로 생성된 :class:`Account` 엔티티.
        """
        existing = await self._account_repo.get_by_account_number(account_number)
        if existing is not None:
            validate_account_ownership(existing, user_id)
            return existing

        # 계좌가 없으면 새로 생성
        from shared.core.config import settings

        is_real = settings.kis_mode == "real"
        _mode_label = {"real": "실전투자", "paper": "모의투자", "local": "로컬 시뮬레이션"}.get(settings.kis_mode, "모의투자")
        new_account = Account(
            account_number=account_number,
            user_id=user_id,
            account_name=f"KIS {_mode_label} 계좌",
            account_type="STOCK",
            broker="KIS",
            is_real_account=is_real,
        )
        created = await self._account_repo.create(new_account)
        logger.info(
            "Auto-created account %s for user %d",
            account_number,
            user_id,
        )
        return created
