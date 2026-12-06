"""Sales schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.enums import CollectionStatus, CommissionType, Currency, PaymentMethod
from app.schemas.common import OrmBase


class SaleIn(BaseModel):
    listing_id: int
    sale_date: datetime
    quantity: Annotated[int, Field(ge=1)]
    unit_price: Annotated[Decimal, Field(gt=0)]
    price_currency: Currency
    payment_method: PaymentMethod | None = None
    collection_status: CollectionStatus = CollectionStatus.pending
    notes: str | None = None
    commission_value_chosen: Decimal | None = None
    variant_id: int | None = None


class SaleUpdateIn(BaseModel):
    sale_date: datetime | None = None
    quantity: Annotated[int | None, Field(ge=1)] = None
    unit_price: Annotated[Decimal | None, Field(gt=0)] = None
    price_currency: Currency | None = None
    payment_method: PaymentMethod | None = None
    collection_status: CollectionStatus | None = None
    notes: str | None = None


class SaleOut(OrmBase):
    id: int
    listing_id: int | None
    listing_title_snapshot: str
    base_unit_price_snapshot: Decimal | None = None
    provider_id_snapshot: int | None
    provider_name_snapshot: str | None
    provider_business_name_snapshot: str | None
    sale_date: datetime
    quantity: int
    unit_price: Decimal
    price_currency: Currency
    commission_type: CommissionType
    commission_value: Decimal
    commission_currency: Currency
    commission_total: Decimal
    payment_method: PaymentMethod | None
    collection_status: CollectionStatus
    notes: str | None
    created_at: datetime
    iso_year: int
    iso_week: int
    commission_value_chosen: Decimal | None = None
    variant_id: int | None = None
    variant_name_snapshot: str | None = None

    # Computed
    revenue_total: Decimal
    revenue_equiv_cup: Decimal | None = None
    revenue_equiv_usd: Decimal | None = None
    used_provider_rates: bool = False
    base_currency: Currency


class CurrencyAmount(BaseModel):
    currency: Currency
    total: Decimal
    count: int


class GroupedProduct(BaseModel):
    listing_id: int | None
    title: str
    quantity: int
    commission_by_currency: list[CurrencyAmount] = Field(default_factory=list)


class GroupedProvider(BaseModel):
    provider_id: int | None
    name: str | None
    business_name: str | None
    count: int
    quantity: int
    commission_by_currency: list[CurrencyAmount] = Field(default_factory=list)


class SalesSummaryOut(BaseModel):
    total_count: int
    total_quantity: int
    revenue_by_currency: list[CurrencyAmount] = Field(default_factory=list)
    commission_by_currency: list[CurrencyAmount] = Field(default_factory=list)
    pending_by_currency: list[CurrencyAmount] = Field(default_factory=list)
    collected_by_currency: list[CurrencyAmount] = Field(default_factory=list)
    top_products: list[GroupedProduct] = Field(default_factory=list)
    top_providers: list[GroupedProvider] = Field(default_factory=list)


class WeeklySummaryOut(BaseModel):
    year: int
    week: int
    previous_year: int
    previous_week: int
    current: SalesSummaryOut
    previous: SalesSummaryOut
    delta_percent: float | None = None
