"""Category schemas."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import OrmBase
from app.schemas.facebook_page import FacebookPageBrief


COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"


class CategoryIn(BaseModel):
    """Payload for creating/updating a category."""

    name: Annotated[str, Field(min_length=1, max_length=100)]
    color: Annotated[str | None, Field(pattern=COLOR_PATTERN)] = None
    description: Annotated[str | None, Field(max_length=300)] = None
    sort_order: int = 0

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v

    @field_validator("description")
    @classmethod
    def _strip_desc(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("color")
    @classmethod
    def _normalize_color(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class CategoryBrief(OrmBase):
    """Category embedded in listing responses."""

    id: int
    name: str
    slug: str
    color: str | None = None
    facebook_page: FacebookPageBrief | None = None


class CategoryOut(OrmBase):
    """Full category detail."""

    id: int
    name: str
    slug: str
    color: str | None = None
    description: str | None = None
    sort_order: int
    facebook_page: FacebookPageBrief | None = None
    created_at: datetime


class CategoryWithCount(CategoryOut):
    """Category with a listing counter for the manager view."""

    listing_count: int = 0
