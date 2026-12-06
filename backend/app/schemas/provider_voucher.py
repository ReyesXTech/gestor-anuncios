"""Schemas para vouchers de proveedores."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import OrmBase


class ProviderVoucherIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    content: Annotated[str, Field(min_length=1)]
    category_id: int | None = None
    sort_order: int = 0


class ProviderVoucherOut(OrmBase):
    id: int
    provider_id: int
    name: str
    content: str
    category_id: int | None = None
    sort_order: int
    created_at: datetime
