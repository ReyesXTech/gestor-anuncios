"""Global preference schemas."""

from pydantic import BaseModel

from app.enums import Currency


class PreferencesOut(BaseModel):
    base_currency: Currency
    user_phone: str


class BaseCurrencyUpdateIn(BaseModel):
    base_currency: Currency
