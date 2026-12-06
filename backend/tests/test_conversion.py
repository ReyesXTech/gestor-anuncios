"""Currency conversion tests."""

from decimal import Decimal

from app.enums import Currency
from app.services.conversion import convert, get_missing_rates, needs_rate


RATES = {
    Currency.CUP: Decimal("1"),
    Currency.USD: Decimal("770"),
    Currency.MLC: Decimal("840"),
    Currency.EUR: None,
}


def test_same_currency_no_rate_needed():
    assert convert(Decimal("100"), Currency.EUR, Currency.EUR, RATES) == Decimal("100")


def test_usd_to_cup():
    # 100 USD * 770 / 1 = 77000 CUP
    assert convert(Decimal("100"), Currency.USD, Currency.CUP, RATES) == Decimal("77000")


def test_cup_to_usd():
    # 770 CUP * 1 / 770 = 1 USD
    assert convert(Decimal("770"), Currency.CUP, Currency.USD, RATES) == Decimal("1")


def test_mlc_to_cup():
    # 100 MLC * 840 / 1 = 84000 CUP
    assert convert(Decimal("100"), Currency.MLC, Currency.CUP, RATES) == Decimal("84000")


def test_missing_rate_returns_none():
    assert convert(Decimal("100"), Currency.USD, Currency.EUR, RATES) is None


def test_get_missing_rates():
    assert get_missing_rates(RATES) == [Currency.EUR]


def test_needs_rate_same():
    assert needs_rate(Currency.USD, Currency.USD, RATES) is False


def test_needs_rate_available():
    assert needs_rate(Currency.USD, Currency.CUP, RATES) is False


def test_needs_rate_missing():
    assert needs_rate(Currency.USD, Currency.EUR, RATES) is True
