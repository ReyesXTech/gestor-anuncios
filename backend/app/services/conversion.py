"""Currency conversion using the current exchange rates.

Convention: `cup_per_unit[X]` = how many CUP equal 1 X.
CUP is the pivot and is always 1.

Formula: `amount_in_target = amount * cup_per_unit[source] / cup_per_unit[target]`.
If `source == target`, no rate is needed.
If a required rate is missing, return None (never invent values).
"""

from decimal import Decimal

from app.enums import Currency


RatesMap = dict[Currency, Decimal | None]


def convert(
    amount: Decimal,
    from_currency: Currency,
    to_currency: Currency,
    rates: RatesMap,
) -> Decimal | None:
    """Convert `amount` from one currency to another.

    Returns None when a required rate is missing.
    """
    if from_currency == to_currency:
        return amount

    from_rate = rates.get(from_currency)
    to_rate = rates.get(to_currency)

    if from_rate is None or to_rate is None:
        return None
    if to_rate == 0:
        return None

    return (amount * from_rate) / to_rate


def get_missing_rates(rates: RatesMap) -> list[Currency]:
    """Currencies that have no rate configured (CUP excluded: it's always 1)."""
    return sorted(
        [c for c, r in rates.items() if c != Currency.CUP and r is None],
        key=lambda c: c.value,
    )


def needs_rate(currency: Currency, base: Currency, rates: RatesMap) -> bool:
    """True if converting `currency` to `base` requires a rate that is missing."""
    if currency == base:
        return False
    if rates.get(currency) is None:
        return True
    if rates.get(base) is None:
        return True
    return False
