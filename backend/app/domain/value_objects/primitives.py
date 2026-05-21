"""
Value Objects -- Domain Primitives
==================================

Immutable value objects that encapsulate domain concepts with built-in
validation.  Used across domain entities to replace bare ``Decimal``,
``int``, and ``str`` fields.

Usage::

    from app.domain.value_objects import Price, Quantity, Symbol, Money

    price = Price(Decimal("52300"))
    qty   = Quantity(10)
    sym   = Symbol("005930")
    cost  = Money(price.value * qty.value)
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Union


# -----------------------------------------------------------------------------
# Price
# -----------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Price:
    """Non-negative monetary price with Decimal precision.

    Raises:
        ValueError: If *value* is negative or not convertible to Decimal.
    """

    value: Decimal

    def __post_init__(self) -> None:
        # Allow construction with int/float/str for convenience
        if not isinstance(self.value, Decimal):
            try:
                object.__setattr__(self, "value", Decimal(str(self.value)))
            except (InvalidOperation, TypeError) as e:
                raise ValueError(f"Cannot convert {self.value!r} to Decimal price") from e
        if self.value < 0:
            raise ValueError(f"Price must be non-negative, got {self.value}")

    # Arithmetic helpers -- return raw Decimal so callers stay flexible
    def __add__(self, other: Union[Price, Decimal]) -> Decimal:
        other_val = other.value if isinstance(other, Price) else Decimal(str(other))
        return self.value + other_val

    def __sub__(self, other: Union[Price, Decimal]) -> Decimal:
        other_val = other.value if isinstance(other, Price) else Decimal(str(other))
        return self.value - other_val

    def __mul__(self, other: Union[int, Decimal]) -> Decimal:
        return self.value * Decimal(str(other))

    def __float__(self) -> float:
        return float(self.value)

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"Price({self.value})"


# -----------------------------------------------------------------------------
# Quantity
# -----------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Quantity:
    """Positive integer share/lot quantity.

    Raises:
        ValueError: If *value* is not a positive integer.
    """

    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.value, int):
            try:
                object.__setattr__(self, "value", int(self.value))
            except (TypeError, ValueError) as e:
                raise ValueError(f"Cannot convert {self.value!r} to integer quantity") from e
        if self.value <= 0:
            raise ValueError(f"Quantity must be positive, got {self.value}")

    def __add__(self, other: Union[Quantity, int]) -> int:
        other_val = other.value if isinstance(other, Quantity) else int(other)
        return self.value + other_val

    def __sub__(self, other: Union[Quantity, int]) -> int:
        other_val = other.value if isinstance(other, Quantity) else int(other)
        return self.value - other_val

    def __int__(self) -> int:
        return self.value

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"Quantity({self.value})"


# -----------------------------------------------------------------------------
# Symbol
# -----------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Symbol:
    """KRX stock symbol (6-digit numeric code).

    Accepts strings like ``"005930"`` (Samsung Electronics).

    Raises:
        ValueError: If *value* is not a 6-digit numeric string.
    """

    value: str

    def __post_init__(self) -> None:
        v = str(self.value).strip()
        if not v.isdigit() or len(v) != 6:
            raise ValueError(
                f"Symbol must be a 6-digit numeric KRX code, got {self.value!r}"
            )
        object.__setattr__(self, "value", v)

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"Symbol('{self.value}')"


# -----------------------------------------------------------------------------
# Money
# -----------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Money:
    """Currency-aware monetary amount (defaults to KRW).

    Unlike :class:`Price`, Money *can* be negative (e.g. losses, costs).

    Raises:
        ValueError: If *amount* is not convertible to Decimal.
    """

    amount: Decimal
    currency: str = "KRW"

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            try:
                object.__setattr__(self, "amount", Decimal(str(self.amount)))
            except (InvalidOperation, TypeError) as e:
                raise ValueError(f"Cannot convert {self.amount!r} to Decimal") from e
        object.__setattr__(self, "currency", self.currency.upper())

    def __add__(self, other: Union[Money, Decimal, int]) -> Money:
        if isinstance(other, Money):
            if self.currency != other.currency:
                raise ValueError(f"Currency mismatch: {self.currency} vs {other.currency}")
            return Money(self.amount + other.amount, self.currency)
        return Money(self.amount + Decimal(str(other)), self.currency)

    def __sub__(self, other: Union[Money, Decimal, int]) -> Money:
        if isinstance(other, Money):
            if self.currency != other.currency:
                raise ValueError(f"Currency mismatch: {self.currency} vs {other.currency}")
            return Money(self.amount - other.amount, self.currency)
        return Money(self.amount - Decimal(str(other)), self.currency)

    def __mul__(self, factor: Union[int, float, Decimal]) -> Money:
        return Money(self.amount * Decimal(str(factor)), self.currency)

    def __neg__(self) -> Money:
        return Money(-self.amount, self.currency)

    def __abs__(self) -> Money:
        return Money(abs(self.amount), self.currency)

    @property
    def is_positive(self) -> bool:
        return self.amount > 0

    @property
    def is_negative(self) -> bool:
        return self.amount < 0

    @property
    def is_zero(self) -> bool:
        return self.amount == 0

    def __float__(self) -> float:
        return float(self.amount)

    def __str__(self) -> str:
        return f"{self.amount:,.0f} {self.currency}"

    def __repr__(self) -> str:
        return f"Money({self.amount}, '{self.currency}')"
