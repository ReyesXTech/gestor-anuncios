"""Summary endpoints."""

from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import Currency
from app.models import Listing, Provider
from app.schemas import CurrencyBreakdown, SummaryOut
from app.services.conversion import convert, get_missing_rates
from app.services.exchange_rates import get_base_currency, get_rates


router = APIRouter(prefix="/api/summary", tags=["summary"])


@router.get("", response_model=SummaryOut)
def summary(
    base: Currency | None = None,
    db: Session = Depends(get_db),
):
    resolved_base = base or get_base_currency(db)
    rates = get_rates(db)

    total_listings = db.scalar(select(func.count(Listing.id))) or 0
    total_providers = db.scalar(select(func.count(Provider.id))) or 0

    breakdown_rows = db.execute(
        select(
            Listing.commission_currency,
            func.sum(Listing.native_profit),
        )
        .where(Listing.native_profit.isnot(None))
        .group_by(Listing.commission_currency)
    ).all()

    breakdown = [
        CurrencyBreakdown(
            currency=c,
            native_profit_sum=s or Decimal("0"),
        )
        for c, s in breakdown_rows
        if c is not None
    ]
    breakdown.sort(key=lambda b: b.currency.value)

    profit_rows = db.execute(
        select(Listing.native_profit, Listing.commission_currency).where(
            Listing.native_profit.isnot(None),
            Listing.commission_currency.isnot(None),
        )
    ).all()

    total_base: Decimal = Decimal("0")
    all_convertible = True
    for amount, cur in profit_rows:
        converted = convert(amount, cur, resolved_base, rates)
        if converted is None:
            all_convertible = False
            break
        total_base += converted

    return SummaryOut(
        total_listings=total_listings,
        total_providers=total_providers,
        base_currency=resolved_base,
        base_profit_total=(
            total_base.quantize(Decimal("0.01"))
            if all_convertible
            else None
        ),
        breakdown=breakdown,
        missing_rates=get_missing_rates(rates),
    )
