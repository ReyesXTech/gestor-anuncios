"""Schemas para comisiones específicas por moneda."""

from decimal import Decimal

from pydantic import BaseModel, Field

from app.enums import CommissionType, Currency
from app.schemas.common import OrmBase


class CommissionRateIn(BaseModel):
    currency: Currency
    commission_type: CommissionType
    commission_value: Decimal = Field(ge=0)


class CommissionRateOut(OrmBase):
    id: int
    listing_id: int
    currency: Currency
    commission_type: CommissionType
    commission_value: Decimal
