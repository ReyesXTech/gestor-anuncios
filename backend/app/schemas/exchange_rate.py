"""Exchange rate schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.enums import Currency
from app.schemas.common import OrmBase


class RateOut(OrmBase):
    currency: Currency
    cup_per_unit: Decimal | None = None
    updated_at: datetime | None = None
    configured: bool


class RatesListOut(BaseModel):
    rates: list[RateOut]
    base_currency: Currency
    missing: list[Currency] = Field(default_factory=list)


class RatesUpdateIn(BaseModel):
    CUP: Annotated[Decimal | None, Field(gt=0)] = None
    USD: Annotated[Decimal | None, Field(gt=0)] = None
    MLC: Annotated[Decimal | None, Field(gt=0)] = None
    EUR: Annotated[Decimal | None, Field(gt=0)] = None
