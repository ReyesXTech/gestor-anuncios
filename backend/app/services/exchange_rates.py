"""Exchange rate and global preference access.

Wraps reads/writes on `ExchangeRate` and the `base_currency` setting.
No commits here: routers own the transaction boundary.
"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import Currency
from app.models import ExchangeRate, Provider, Setting
from app.utils.logger import logger


BASE_CURRENCY_KEY = "base_currency"


def get_rates(db: Session) -> dict[Currency, Decimal | None]:
    """Snapshot of all rates as {currency: cup_per_unit}."""
    rows = db.execute(select(ExchangeRate)).scalars().all()
    return {r.currency: r.cup_per_unit for r in rows}


def _get_setting(db: Session, key: str) -> Setting | None:
    return db.execute(
        select(Setting).where(Setting.key == key)
    ).scalar_one_or_none()


def get_base_currency(db: Session) -> Currency:
    """Current base currency, defaulting to USD if missing/invalid."""
    row = _get_setting(db, BASE_CURRENCY_KEY)
    if row is None:
        return Currency.USD
    try:
        return Currency(row.value)
    except ValueError:
        logger.warning(
            "Invalid base_currency in DB: %r, falling back to USD", row.value
        )
        return Currency.USD


def set_base_currency(db: Session, currency: Currency) -> None:
    """Update the global base currency preference. Caller commits."""
    row = _get_setting(db, BASE_CURRENCY_KEY)
    if row is None:
        row = Setting(key=BASE_CURRENCY_KEY, value=currency.value)
        db.add(row)
    else:
        old = row.value
        row.value = currency.value
        if old != currency.value:
            logger.info("Base currency changed: %s -> %s", old, currency.value)


def update_rates(
    db: Session,
    new_rates: dict[Currency, Decimal | None],
) -> None:
    """Update several rates at once.

    CUP is silently ignored: it's fixed to 1 and not editable.
    Raises ValueError for non-positive values.
    Caller commits.
    """
    if Currency.CUP in new_rates:
        logger.warning("Ignoring attempt to change CUP rate")
        new_rates = {k: v for k, v in new_rates.items() if k != Currency.CUP}

    for currency, value in new_rates.items():
        if value is not None and value <= 0:
            raise ValueError(
                f"Exchange rate for {currency.value} must be > 0 or None"
            )

        row = db.execute(
            select(ExchangeRate).where(ExchangeRate.currency == currency)
        ).scalar_one_or_none()
        if row is None:
            db.add(ExchangeRate(currency=currency, cup_per_unit=value))
            logger.info("Rate %s created: %s", currency.value, value)
        else:
            old = row.cup_per_unit
            if old != value:
                logger.info(
                    "Rate %s changed: %s -> %s", currency.value, old, value
                )
            row.cup_per_unit = value

# ----------------------------------------------------------------------
# Effective rates (respect provider overrides)
# ----------------------------------------------------------------------
def get_effective_rates(
    db: Session, provider_id: int | None = None
) -> dict[Currency, Decimal | None]:
    """Return the rates to use for a given provider.

    App-wide rates, but any non-null override on the provider wins for its
    corresponding currency. CUP is always 1.
    """
    base = get_rates(db)
    if provider_id is None:
        return base
    provider = db.get(Provider, provider_id)
    if provider is None:
        return base
    result = dict(base)
    if provider.cup_per_usd_override is not None:
        result[Currency.USD] = provider.cup_per_usd_override
    if provider.cup_per_mlc_override is not None:
        result[Currency.MLC] = provider.cup_per_mlc_override
    if provider.cup_per_eur_override is not None:
        result[Currency.EUR] = provider.cup_per_eur_override
    return result


def load_effective_rates_for_providers(
    db: Session, provider_ids: set[int]
) -> dict[int | None, dict[Currency, Decimal | None]]:
    """Batch version: {provider_id_or_None: rates_map}.

    None key holds the app-wide rates. Each provider id in the input that
    exists in the DB gets its own effective rates entry.
    """
    global_rates = get_rates(db)
    result: dict[int | None, dict[Currency, Decimal | None]] = {None: global_rates}
    if not provider_ids:
        return result

    rows = (
        db.execute(select(Provider).where(Provider.id.in_(provider_ids)))
        .scalars()
        .all()
    )
    for p in rows:
        effective = dict(global_rates)
        if p.cup_per_usd_override is not None:
            effective[Currency.USD] = p.cup_per_usd_override
        if p.cup_per_mlc_override is not None:
            effective[Currency.MLC] = p.cup_per_mlc_override
        if p.cup_per_eur_override is not None:
            effective[Currency.EUR] = p.cup_per_eur_override
        result[p.id] = effective

    return result

