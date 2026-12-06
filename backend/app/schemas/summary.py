"""Summary (dashboard) schemas."""

from decimal import Decimal

from pydantic import BaseModel, Field

from app.enums import Currency


class CurrencyBreakdown(BaseModel):
    currency: Currency
    native_profit_sum: Decimal


class SummaryOut(BaseModel):
    total_listings: int
    total_providers: int
    base_currency: Currency
    base_profit_total: Decimal | None = None
    breakdown: list[CurrencyBreakdown] = Field(default_factory=list)
    missing_rates: list[Currency] = Field(default_factory=list)
