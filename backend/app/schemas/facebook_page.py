"""Facebook page schemas."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import OrmBase


class FacebookPageIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    url: Annotated[str | None, Field(max_length=500)] = None
    is_default: bool = False
    is_active: bool = True
    sort_order: int = 0

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v

    @field_validator("url")
    @classmethod
    def _strip_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class FacebookPageBrief(OrmBase):
    id: int
    name: str
    is_default: bool = False
    is_active: bool = True


class FacebookPageOut(FacebookPageBrief):
    url: str | None = None
    sort_order: int = 0
    created_at: datetime
    category_count: int = 0


class CategoryPageUpdateIn(BaseModel):
    page_id: int | None = None
