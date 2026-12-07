"""Provider schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import OrmBase
from app.schemas.provider_voucher import ProviderVoucherOut
from app.schemas.provider_asset import ProviderAssetOut


PHONE_PATTERN = r"^\+53\d{8}$"
Phone = Annotated[str, Field(pattern=PHONE_PATTERN)]


class ProviderIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    business_name: Annotated[str | None, Field(max_length=200)] = None
    phone: Phone
    business_hours: str | None = None
    notes: str | None = None
    payment_voucher: str | None = None
    messaging_list: str | None = None

    # Optional per-currency overrides. All positive or null.
    cup_per_usd_override: Annotated[Decimal | None, Field(gt=0)] = None
    cup_per_mlc_override: Annotated[Decimal | None, Field(gt=0)] = None
    cup_per_eur_override: Annotated[Decimal | None, Field(gt=0)] = None
    extra_phones: list[Phone] = Field(default_factory=list)
    is_community: bool = False

    @field_validator("extra_phones")
    @classmethod
    def _dedup(cls, v: list[str]) -> list[str]:
        seen, out = set(), []
        for p in v:
            if p not in seen:
                seen.add(p); out.append(p)
        return out

    @field_validator(
        "business_name", "business_hours", "notes",
        "payment_voucher", "messaging_list",
    )
    @classmethod
    def _strip_text(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class ProviderOut(OrmBase):
    id: int
    name: str
    business_name: str | None = None
    phone: str
    business_hours: str | None = None
    notes: str | None = None
    payment_voucher: str | None = None
    messaging_list: str | None = None
    cup_per_usd_override: Decimal | None = None
    cup_per_mlc_override: Decimal | None = None
    cup_per_eur_override: Decimal | None = None
    extra_phones: list[str] = Field(default_factory=list)
    is_community: bool = False
    created_at: datetime


class ProviderWithCount(ProviderOut):
    listing_count: int = 0
    vouchers: list[ProviderVoucherOut] = Field(default_factory=list)
    assets: list[ProviderAssetOut] = Field(default_factory=list)


class ProviderVoucherUpdate(BaseModel):
    payment_voucher: str | None = None


class ProviderMessagingUpdate(BaseModel):
    messaging_list: str | None = None
