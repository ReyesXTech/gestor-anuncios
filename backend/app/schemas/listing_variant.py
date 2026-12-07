"""Schemas para variantes de un anuncio."""

from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.enums import CommissionType, Currency
from app.schemas.common import OrmBase


class ListingVariantIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    price: Decimal = Field(gt=0)
    currency: Currency
    stock: int | None = Field(default=None, ge=0)
    sort_order: int = 0
    commission_type: CommissionType | None = None
    commission_value: Decimal | None = Field(default=None, ge=0)
    commission_currency: Currency | None = None

    @model_validator(mode="after")
    def _check_commission_consistent(self) -> "ListingVariantIn":
        has_any = (
            self.commission_type is not None
            or self.commission_value is not None
            or self.commission_currency is not None
        )
        has_all = (
            self.commission_type is not None
            and self.commission_value is not None
            and self.commission_currency is not None
        )
        if has_any and not has_all:
            raise ValueError(
                "Los 3 campos de comisión de la variante deben ir juntos "
                "o los 3 deben estar vacíos"
            )
        return self


class ListingVariantOut(OrmBase):
    id: int
    listing_id: int
    name: str
    price: Decimal
    currency: Currency
    stock: int | None
    sort_order: int
    commission_type: CommissionType | None = None
    commission_value: Decimal | None = None
    commission_currency: Currency | None = None
