"""
ValidateOrderUseCase -- Application-layer orchestrator for order pre-validation.

Extracts the multi-step orchestration logic (connect broker -> fetch balance ->
fetch positions -> fetch market price -> run validation) that previously lived
inside the trading router, keeping the router a thin HTTP adapter.

All infrastructure dependencies are injected as **callables** so this use case
can be tested without HTTP or real broker connections.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Awaitable, Callable, Dict, Optional, Tuple

from shared.core.logger import get_logger
from shared.core.exceptions import BrokerUnavailableError
from app.application.services.order_validation import (
    OrderValidationRequest,
    OrderValidationResponse,
    OrderValidationService,
)

logger = get_logger(__name__)


class ValidateOrderUseCase:
    """Orchestrate pre-trade validation with injected infrastructure callables.

    Constructor Parameters:
        connect_broker_fn:
            ``async () -> None`` -- establish/refresh broker (KIS) connection.
        fetch_balance_fn:
            ``async () -> (Decimal, Decimal)`` -- returns
            ``(account_balance, portfolio_value)``.
        fetch_positions_fn:
            ``async () -> Dict[str, Dict[str, Any]]`` -- returns current
            positions keyed by symbol.
        fetch_market_price_fn:
            ``async (symbol: str) -> Optional[Decimal]`` -- returns the
            latest market price for *symbol*, or ``None``.
        validation_service:
            Pre-configured :class:`OrderValidationService` (pure domain
            validation, no I/O).
    """

    def __init__(
        self,
        *,
        connect_broker_fn: Callable[[], Awaitable[None]],
        fetch_balance_fn: Callable[[], Awaitable[Tuple[Decimal, Decimal]]],
        fetch_positions_fn: Callable[[], Awaitable[Dict[str, Dict[str, Any]]]],
        fetch_market_price_fn: Callable[[str], Awaitable[Optional[Decimal]]],
        validation_service: OrderValidationService | None = None,
    ) -> None:
        self._connect_broker = connect_broker_fn
        self._fetch_balance = fetch_balance_fn
        self._fetch_positions = fetch_positions_fn
        self._fetch_market_price = fetch_market_price_fn
        self._validation_service = validation_service or OrderValidationService()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def execute(
        self,
        request: OrderValidationRequest,
        *,
        current_time: Optional[datetime] = None,
    ) -> OrderValidationResponse:
        """Run the full validation pipeline.

        Steps:
            1. Connect to broker (idempotent).
            2. Fetch account balance & portfolio value.
            3. Fetch current positions.
            4. Fetch latest market price for the requested symbol.
            5. Delegate to :pyclass:`OrderValidationService` for pure
               domain validation.

        Raises:
            BrokerUnavailableError: If broker connection or data fetch fails.
        """
        # 1. Broker connection (idempotent reconnect / token refresh)
        await self._connect_broker()

        # 2 & 3. Balance + Positions (independent, could be parallelised)
        account_balance, portfolio_value = await self._fetch_balance()
        current_positions = await self._fetch_positions()

        # 4. Market price -- graceful fallback to request.price or zero
        current_market_price = await self._safe_fetch_market_price(
            request.symbol, fallback_price=request.price,
        )

        # 5. Pure domain validation (no I/O)
        response = await self._validation_service.validate_order(
            request=request,
            account_balance=account_balance,
            current_positions=current_positions,
            current_market_price=current_market_price,
            portfolio_value=portfolio_value,
            current_time=current_time,
        )

        return response

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _safe_fetch_market_price(
        self,
        symbol: str,
        *,
        fallback_price: Optional[Decimal],
    ) -> Decimal:
        """Fetch market price with graceful degradation.

        If the broker price feed fails we fall back to the price the
        caller specified in the request, or ``Decimal("0")`` as last resort.
        """
        try:
            price = await self._fetch_market_price(symbol)
            if price is not None:
                return price
        except Exception as exc:
            logger.warning(
                "Failed to fetch market price via broker",
                symbol=symbol,
                error=str(exc),
            )

        return fallback_price if fallback_price else Decimal("0")


# BrokerUnavailableError imported from shared.core.exceptions
# (ServiceUnavailableError subclass -> global handler maps to 503)
