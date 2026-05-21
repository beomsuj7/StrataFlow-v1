"""
Unit Tests -- Domain Value Objects (primitives.py)
==================================================
"""
from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError
from decimal import Decimal

from app.domain.value_objects.primitives import Money, Price, Quantity, Symbol

pytestmark = pytest.mark.unit


# =============================================================================
# Price
# =============================================================================

class TestPrice:
    """Tests for the Price value object."""

    def test_create_from_decimal(self):
        p = Price(Decimal("52300"))
        assert p.value == Decimal("52300")

    def test_create_from_int(self):
        p = Price(100)
        assert p.value == Decimal("100")

    def test_create_from_float(self):
        p = Price(99.5)
        assert p.value == Decimal("99.5")

    def test_create_from_str(self):
        p = Price("12345.67")
        assert p.value == Decimal("12345.67")

    def test_zero_price_allowed(self):
        p = Price(Decimal("0"))
        assert p.value == Decimal("0")

    def test_negative_price_raises(self):
        with pytest.raises(ValueError, match="non-negative"):
            Price(Decimal("-1"))

    def test_add_two_prices(self):
        result = Price(Decimal("100")) + Price(Decimal("50"))
        assert result == Decimal("150")

    def test_add_price_and_decimal(self):
        result = Price(Decimal("100")) + Decimal("25")
        assert result == Decimal("125")

    def test_sub_prices(self):
        result = Price(Decimal("200")) - Price(Decimal("50"))
        assert result == Decimal("150")

    def test_mul_price_by_int(self):
        result = Price(Decimal("500")) * 10
        assert result == Decimal("5000")

    def test_mul_price_by_decimal(self):
        result = Price(Decimal("500")) * Decimal("1.5")
        assert result == Decimal("750.0")

    def test_float_conversion(self):
        assert float(Price(Decimal("123.45"))) == 123.45

    def test_str_representation(self):
        assert str(Price(Decimal("52300"))) == "52300"

    def test_repr(self):
        assert repr(Price(Decimal("52300"))) == "Price(52300)"

    def test_frozen(self):
        p = Price(Decimal("100"))
        with pytest.raises(FrozenInstanceError):
            p.value = Decimal("200")

    def test_equality(self):
        assert Price(Decimal("100")) == Price(Decimal("100"))

    def test_inequality(self):
        assert Price(Decimal("100")) != Price(Decimal("200"))

    def test_invalid_value_raises(self):
        with pytest.raises(ValueError):
            Price("not_a_number")


# =============================================================================
# Quantity
# =============================================================================

class TestQuantity:
    """Tests for the Quantity value object."""

    def test_create_positive(self):
        q = Quantity(10)
        assert q.value == 10

    def test_zero_raises(self):
        with pytest.raises(ValueError, match="positive"):
            Quantity(0)

    def test_negative_raises(self):
        with pytest.raises(ValueError, match="positive"):
            Quantity(-5)

    def test_add_two_quantities(self):
        result = Quantity(10) + Quantity(5)
        assert result == 15

    def test_add_quantity_and_int(self):
        result = Quantity(10) + 3
        assert result == 13

    def test_sub_quantities(self):
        result = Quantity(10) - Quantity(3)
        assert result == 7

    def test_sub_below_zero_returns_negative_int(self):
        # Subtraction returns a raw int; caller must validate
        result = Quantity(3) - Quantity(10)
        assert result == -7

    def test_int_conversion(self):
        assert int(Quantity(42)) == 42

    def test_str(self):
        assert str(Quantity(7)) == "7"

    def test_repr(self):
        assert repr(Quantity(7)) == "Quantity(7)"

    def test_frozen(self):
        q = Quantity(10)
        with pytest.raises(FrozenInstanceError):
            q.value = 20

    def test_equality(self):
        assert Quantity(5) == Quantity(5)


# =============================================================================
# Symbol
# =============================================================================

class TestSymbol:
    """Tests for the Symbol value object (KRX 6-digit codes)."""

    def test_valid_samsung(self):
        s = Symbol("005930")
        assert s.value == "005930"

    def test_valid_sk_hynix(self):
        s = Symbol("000660")
        assert s.value == "000660"

    def test_too_short_raises(self):
        with pytest.raises(ValueError, match="6-digit"):
            Symbol("0059")

    def test_too_long_raises(self):
        with pytest.raises(ValueError, match="6-digit"):
            Symbol("0059301")

    def test_non_numeric_raises(self):
        with pytest.raises(ValueError, match="6-digit"):
            Symbol("ABCDEF")

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="6-digit"):
            Symbol("")

    def test_mixed_alpha_numeric_raises(self):
        with pytest.raises(ValueError, match="6-digit"):
            Symbol("00593X")

    def test_whitespace_stripped(self):
        s = Symbol("  005930  ")
        assert s.value == "005930"

    def test_str(self):
        assert str(Symbol("005930")) == "005930"

    def test_repr(self):
        assert repr(Symbol("005930")) == "Symbol('005930')"

    def test_frozen(self):
        s = Symbol("005930")
        with pytest.raises(FrozenInstanceError):
            s.value = "000660"

    def test_equality(self):
        assert Symbol("005930") == Symbol("005930")


# =============================================================================
# Money
# =============================================================================

class TestMoney:
    """Tests for the Money value object."""

    def test_create_with_decimal(self):
        m = Money(Decimal("100000"))
        assert m.amount == Decimal("100000")

    def test_default_currency_krw(self):
        m = Money(Decimal("100"))
        assert m.currency == "KRW"

    def test_custom_currency(self):
        m = Money(Decimal("100"), "usd")
        assert m.currency == "USD"  # uppercased

    def test_create_from_int(self):
        m = Money(5000)
        assert m.amount == Decimal("5000")

    def test_add_same_currency(self):
        result = Money(Decimal("100")) + Money(Decimal("50"))
        assert result.amount == Decimal("150")
        assert result.currency == "KRW"

    def test_add_different_currency_raises(self):
        with pytest.raises(ValueError, match="Currency mismatch"):
            Money(Decimal("100"), "KRW") + Money(Decimal("50"), "USD")

    def test_sub_same_currency(self):
        result = Money(Decimal("100")) - Money(Decimal("30"))
        assert result.amount == Decimal("70")

    def test_sub_different_currency_raises(self):
        with pytest.raises(ValueError, match="Currency mismatch"):
            Money(Decimal("100"), "KRW") - Money(Decimal("30"), "USD")

    def test_add_decimal(self):
        result = Money(Decimal("100")) + Decimal("25")
        assert result.amount == Decimal("125")

    def test_sub_int(self):
        result = Money(Decimal("100")) - 10
        assert result.amount == Decimal("90")

    def test_mul(self):
        result = Money(Decimal("100")) * 3
        assert result.amount == Decimal("300")

    def test_negation(self):
        m = -Money(Decimal("100"))
        assert m.amount == Decimal("-100")

    def test_abs_negative(self):
        m = abs(Money(Decimal("-500")))
        assert m.amount == Decimal("500")

    def test_abs_positive(self):
        m = abs(Money(Decimal("500")))
        assert m.amount == Decimal("500")

    def test_is_positive(self):
        assert Money(Decimal("1")).is_positive is True
        assert Money(Decimal("-1")).is_positive is False
        assert Money(Decimal("0")).is_positive is False

    def test_is_negative(self):
        assert Money(Decimal("-1")).is_negative is True
        assert Money(Decimal("1")).is_negative is False

    def test_is_zero(self):
        assert Money(Decimal("0")).is_zero is True
        assert Money(Decimal("1")).is_zero is False

    def test_frozen(self):
        m = Money(Decimal("100"))
        with pytest.raises(FrozenInstanceError):
            m.amount = Decimal("200")

    def test_equality(self):
        assert Money(Decimal("100"), "KRW") == Money(Decimal("100"), "KRW")

    def test_str_format(self):
        assert "KRW" in str(Money(Decimal("10000")))

    def test_repr(self):
        r = repr(Money(Decimal("100"), "KRW"))
        assert "Money" in r
        assert "100" in r
