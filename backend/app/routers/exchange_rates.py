"""Exchange rate endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import Currency
from app.models import ExchangeRate
from app.schemas import RateOut, RatesListOut, RatesUpdateIn
from app.services.conversion import get_missing_rates
from app.services.exchange_rates import (
    get_base_currency,
    get_rates,
    update_rates,
)


router = APIRouter(prefix="/api/rates", tags=["rates"])

ORDER = [Currency.CUP, Currency.USD, Currency.MLC, Currency.EUR]


def _build_list(db: Session) -> RatesListOut:
    rates_map = get_rates(db)
    base = get_base_currency(db)
    rows = {r.currency: r for r in db.query(ExchangeRate).all()}
    out: list[RateOut] = []
    for c in ORDER:
        row = rows.get(c)
        out.append(
            RateOut(
                currency=c,
                cup_per_unit=row.cup_per_unit if row else None,
                updated_at=row.updated_at if row else None,
                configured=bool(row and row.cup_per_unit is not None),
            )
        )
    return RatesListOut(
        rates=out,
        base_currency=base,
        missing=get_missing_rates(rates_map),
    )


@router.get("", response_model=RatesListOut)
def list_rates(db: Session = Depends(get_db)):
    return _build_list(db)


@router.put("", response_model=RatesListOut)
def update_rates_endpoint(body: RatesUpdateIn, db: Session = Depends(get_db)):
    new_rates: dict[Currency, object] = {}
    for c in Currency:
        v = getattr(body, c.value, None)
        if v is not None:
            new_rates[c] = v
    try:
        update_rates(db, new_rates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.commit()
    return _build_list(db)
