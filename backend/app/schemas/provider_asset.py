"""Schemas para assets por categoría (proveedor comunidad)."""

from pydantic import BaseModel

from app.schemas.common import OrmBase


class ProviderAssetIn(BaseModel):
    messaging_list: str | None = None
    notes: str | None = None


class ProviderAssetOut(OrmBase):
    id: int
    provider_id: int
    category_id: int
    messaging_list: str | None = None
    notes: str | None = None
