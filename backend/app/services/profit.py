"""Commission / profit calculations.

Native profit: the profit expressed in the commission's own currency.
- percentage: `price * value / 100`
- fixed: `value`
- no commission: None

Rounded to 2 decimals. Stored as `Listing.native_profit`.
The converted (base currency) profit is NEVER persisted: it's computed on
read with the current rates so a rate change reflects everywhere at once.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.enums import CommissionType

TWO_PLACES = Decimal("0.01")


def calculate_native_profit(
    price: Decimal,
    commission_type: CommissionType | None,
    commission_value: Decimal | None,
    commission_value_min: Decimal | None = None,
    commission_value_max: Decimal | None = None,
) -> Decimal | None:
    """Return the profit in the commission's own currency, rounded to 2 decimals.

    Returns None when there is no commission.
    """
    # Rango: no hay un valor único, devolver None (se resuelve en venta)
    if commission_value_min is not None or commission_value_max is not None:
        return None

    if commission_type is None or commission_value is None:
        return None

    if commission_type == CommissionType.percentage:
        raw = (price * commission_value) / Decimal(100)
    else:
        raw = commission_value

    return raw.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)