"""Native profit calculation tests."""

from decimal import Decimal

from app.enums import CommissionType
from app.services.profit import calculate_native_profit


def test_percentage_commission():
    assert calculate_native_profit(
        Decimal("1000"), CommissionType.percentage, Decimal("10")
    ) == Decimal("100.00")


def test_percentage_rounding():
    assert calculate_native_profit(
        Decimal("999.99"), CommissionType.percentage, Decimal("7")
    ) == Decimal("70.00")


def test_fixed_commission():
    assert calculate_native_profit(
        Decimal("1000"), CommissionType.fixed, Decimal("5.50")
    ) == Decimal("5.50")


def test_no_commission_returns_none():
    assert calculate_native_profit(Decimal("1000"), None, None) is None


def test_commission_type_without_value_is_none():
    assert calculate_native_profit(Decimal("1000"), CommissionType.fixed, None) is None


def test_fixed_zero_is_zero():
    assert calculate_native_profit(
        Decimal("100"), CommissionType.fixed, Decimal("0")
    ) == Decimal("0.00")
