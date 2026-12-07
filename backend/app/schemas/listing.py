"""Schemas for listings."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator

from app.enums import CommissionType, Currency, PaymentMethod, PlantaType
from app.schemas.category import CategoryBrief
from app.schemas.listing_commission_rate import CommissionRateIn, CommissionRateOut
from app.schemas.listing_variant import ListingVariantIn, ListingVariantOut
from app.schemas.common import OrmBase


PHONE_PATTERN = r"^\+53\d{8}$"
Phone = Annotated[str, Field(pattern=PHONE_PATTERN)]


class ListingIn(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=300)]
    description: str | None = None
    price: Annotated[Decimal, Field(gt=0)]
    price_currency: Currency
    contact_phone: Annotated[str | None, Field(pattern=PHONE_PATTERN)] = None
    provider_id: int | None = None
    category_id: int | None = None

    commission_type: CommissionType | None = None
    commission_value: Decimal | None = Field(default=None, ge=0)
    commission_currency: Currency | None = None

    # Only used when there is no commission.
    # Price at which the customer buys. Must be >= price.
    retail_price: Decimal | None = Field(default=None, gt=0)

    payment_methods: list[PaymentMethod] = Field(default_factory=list)

    has_messaging: bool = False
    messaging_included: bool = False
    messaging_list: str | None = None

    # Fase 1 — campos nuevos
    internal_notes: str | None = None
    identifier: Annotated[str | None, Field(max_length=50)] = None
    is_active: bool = True
    price_is_fixed: bool = False
    min_order_quantity: Annotated[int | None, Field(ge=1)] = None
    min_order_unit: Annotated[str | None, Field(max_length=20)] = None
    pack_size: Annotated[int | None, Field(ge=1)] = None
    commission_value_min: Annotated[Decimal | None, Field(ge=0)] = None
    commission_value_max: Annotated[Decimal | None, Field(ge=0)] = None
    commission_requires_min_qty: bool = False
    extra_phones: list[Phone] = Field(default_factory=list)
    ubicacion: Annotated[str | None, Field(max_length=200)] = None
    planta: PlantaType | None = None
    num_cuartos: Annotated[int | None, Field(ge=0)] = None
    commission_rates: list[CommissionRateIn] = Field(default_factory=list)
    variants: list[ListingVariantIn] = Field(default_factory=list)
    images_send_to_facebook: dict[int, bool] = Field(default_factory=dict)

    @field_validator("images_send_to_facebook", mode="before")
    @classmethod
    def _normalize_image_flags(cls, v):
        """JSON convierte las claves a string. Las pasamos a int."""
        if not v:
            return {}
        if not isinstance(v, dict):
            return {}
        return {int(k): bool(val) for k, val in v.items()}

    @field_validator("description", "messaging_list", "internal_notes")
    @classmethod
    def _strip_text(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("identifier", "min_order_unit")
    @classmethod
    def _strip_short(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("ubicacion")
    @classmethod
    def _strip_ubicacion(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("extra_phones")
    @classmethod
    def _dedup_phones(cls, v: list[str]) -> list[str]:
        seen = set()
        out = []
        for p in v:
            if p not in seen:
                seen.add(p)
                out.append(p)
        return out

    @model_validator(mode="after")
    def _validate_consistency(self) -> "ListingIn":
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
                "commission_type, commission_value and commission_currency "
                "must be set together or all omitted"
            )

        if (
            self.commission_type == CommissionType.percentage
            and self.commission_value is not None
            and self.commission_value > 100
        ):
            raise ValueError("percentage commission cannot exceed 100")

        if (
            self.commission_type == CommissionType.percentage
            and self.commission_currency is not None
            and self.commission_currency != self.price_currency
        ):
            raise ValueError(
                "percentage commission must use the same currency as price"
            )

        # retail_price only makes sense without commission.
        if self.retail_price is not None:
            if has_any:
                raise ValueError(
                    "retail_price cannot be set when the listing has a commission"
                )
            if self.retail_price < self.price:
                raise ValueError(
                    "retail_price must be greater than or equal to price"
                )

        if not self.has_messaging:
            self.messaging_included = False
            self.messaging_list = None

        # Rango de comisión
        has_min = self.commission_value_min is not None
        has_max = self.commission_value_max is not None
        if has_min != has_max:
            raise ValueError(
                "commission_value_min y commission_value_max deben ir juntos"
            )
        if has_min and has_max:
            if has_any:
                raise ValueError(
                    "No se puede combinar commission_value con el rango min/max"
                )
            if self.commission_value_min > self.commission_value_max:
                raise ValueError(
                    "commission_value_min no puede ser mayor que commission_value_max"
                )

        # Comisión condicionada a mínimo
        if self.commission_requires_min_qty and self.min_order_quantity is None:
            raise ValueError(
                "commission_requires_min_qty requiere min_order_quantity"
            )

        # Precio fijo incompatible con retail_price
        if self.price_is_fixed and self.retail_price is not None:
            raise ValueError(
                "price_is_fixed no es compatible con retail_price"
            )

        return self


class ListingOrderIn(BaseModel):
    order_tokens: list[str] = Field(default_factory=list)


class ImageOut(OrmBase):
    id: int
    url: str
    relative_path: str
    sort_order: int
    send_to_facebook: bool = True


class ProviderBrief(OrmBase):
    id: int
    name: str
    business_name: str | None = None
    phone: str


class SalesCommission(BaseModel):
    currency: Currency
    total: Decimal


class ListingOut(OrmBase):
    id: int
    title: str
    price: Decimal
    price_currency: Currency
    contact_phone: str | None = None

    commission_type: CommissionType | None = None
    commission_value: Decimal | None = None
    commission_currency: Currency | None = None
    commission_text: str | None = None
    native_profit: Decimal | None = None

    # Only set when there is no commission.
    retail_price: Decimal | None = None
    retail_profit_per_unit: Decimal | None = None

    payment_methods: list[PaymentMethod] = Field(default_factory=list)

    has_messaging: bool
    messaging_included: bool
    messaging_list: str | None = None
    effective_messaging: str | None = None
    messaging_source: str | None = None

    created_at: datetime
    updated_at: datetime | None = None

    # Fase 1 — campos nuevos
    internal_notes: str | None = None
    identifier: str | None = None
    is_active: bool = True
    price_is_fixed: bool = False
    min_order_quantity: int | None = None
    min_order_unit: str | None = None
    pack_size: int | None = None
    commission_value_min: Decimal | None = None
    commission_value_max: Decimal | None = None
    commission_requires_min_qty: bool = False
    extra_phones: list[str] = Field(default_factory=list)
    ubicacion: str | None = None
    planta: PlantaType | None = None
    num_cuartos: int | None = None
    commission_rates: list[CommissionRateOut] = Field(default_factory=list)
    variants: list[ListingVariantOut] = Field(default_factory=list)

    images: list[ImageOut] = Field(default_factory=list)
    provider: ProviderBrief | None = None
    category: CategoryBrief | None = None
    orphan: bool = False

    # Per-listing sales aggregates
    sales_count: int = 0
    sales_quantity_total: int = 0
    sales_pending_count: int = 0
    sales_commission: list[SalesCommission] = Field(default_factory=list)
    sales_pending_commission: list[SalesCommission] = Field(default_factory=list)

    base_currency: Currency
    base_price: Decimal | None = None
    base_profit: Decimal | None = None
    missing_rate_for: Currency | None = None

    # Focused conversion lines shown in the detail modal:
    #   price in USD/MLC/EUR -> equivalent in CUP
    #   price in CUP         -> equivalent in USD
    # Computed with the provider's effective rate (override or app-wide).
    equivalent_to_cup: Decimal | None = None
    equivalent_to_usd: Decimal | None = None
    used_provider_rates: bool = False


class ListingDetailOut(ListingOut):
    description: str | None = None
    provider_notes: str | None = None
    provider_business_hours: str | None = None
