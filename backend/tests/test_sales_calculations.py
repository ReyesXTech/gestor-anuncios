"""Unit tests for sale commission math and ISO week navigation."""

from decimal import Decimal

from app.enums import CommissionType
from app.services.sales import _previous_iso_week, compute_commission_total


def test_commission_percentage_total():
    assert compute_commission_total(
        Decimal("1000"), 2, CommissionType.percentage, Decimal("10")
    ) == Decimal("200.00")


def test_commission_fixed_total():
    assert compute_commission_total(
        Decimal("1000"), 3, CommissionType.fixed, Decimal("5.50")
    ) == Decimal("16.50")


def test_commission_rounding_half_up():
    # 999.99 * 7% = 69.9993 -> 70.00
    assert compute_commission_total(
        Decimal("999.99"), 1, CommissionType.percentage, Decimal("7")
    ) == Decimal("70.00")


def test_previous_iso_week_crosses_year_boundary():
    # 2021-W01 -> 2020-W53
    assert _previous_iso_week(2021, 1) == (2020, 53)


def test_previous_iso_week_normal():
    assert _previous_iso_week(2026, 10) == (2026, 9)
