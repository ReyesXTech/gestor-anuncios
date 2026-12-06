"""Schemas for the publish endpoint.

Minimal public shape: only what the buying public needs.
Excludes: provider details, commissions, native profits, exchange rates,
snapshots, sales aggregates.
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.enums import Currency, PaymentMethod
from app.schemas.category import CategoryBrief


class VariantBrief(BaseModel):
    name: str
    price: Decimal
    currency: Currency
    stock: int | None = None


class PublishableImage(BaseModel):
    """Three ways to reach the same file, so the client picks what it needs."""

    path: str          # "uploads/abc.webp" — relative to the project root
    url: str           # "/uploads/abc.webp" — for HTTP with a known base
    absolute_url: str  # full URL
    sort_order: int
    send_to_facebook: bool = True


class PublishTarget(BaseModel):
    """Facebook page resolved by the backend for this listing."""

    page_id: int
    page_name: str
    source: Literal["category", "default"]


class PublishableListing(BaseModel):
    id: int
    title: str
    description: str
    publish_price: Decimal
    publish_currency: Currency
    contact_phone: str | None = None
    extra_phones: list[str] = Field(default_factory=list)
    identifier: str | None = None
    variants: list[VariantBrief] = Field(default_factory=list)
    min_order_quantity: int | None = None
    min_order_unit: str | None = None
    pack_size: int | None = None
    price_is_fixed: bool = False

    images: list[PublishableImage] = Field(default_factory=list)
    payment_methods: list[PaymentMethod] = Field(default_factory=list)

    has_messaging: bool
    messaging_included: bool
    effective_messaging: str | None = None

    category: CategoryBrief | None = None
    publish_target: PublishTarget | None = None

    created_at: datetime


class SkippedItem(BaseModel):
    id: int
    title: str
    reason: str


class PublishableListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    has_more: bool
    listings: list[PublishableListing] = Field(default_factory=list)
    skipped_count: int = 0
    skipped_preview: list[SkippedItem] = Field(default_factory=list)
