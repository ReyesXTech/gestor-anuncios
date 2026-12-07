"""Global preference endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas import BaseCurrencyUpdateIn, PreferencesOut
from app.services.exchange_rates import get_base_currency, set_base_currency


router = APIRouter(prefix="/api/preferences", tags=["preferences"])


@router.get("", response_model=PreferencesOut)
def get_preferences(db: Session = Depends(get_db)):
    return PreferencesOut(
        base_currency=get_base_currency(db),
        user_phone=settings.user_phone,
    )


@router.put("/base-currency", response_model=PreferencesOut)
def update_base_currency(
    body: BaseCurrencyUpdateIn,
    db: Session = Depends(get_db),
):
    set_base_currency(db, body.base_currency)
    db.commit()
    return PreferencesOut(
        base_currency=get_base_currency(db),
        user_phone=settings.user_phone,
    )
