"""Publish schedule schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ScheduleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    interval_minutes: int = Field(ge=5, le=10080)
    max_items: int = Field(default=50, ge=1, le=200)
    dry_run: bool = False
    is_active: bool = True


class ScheduleOut(BaseModel):
    id: int
    tenant_id: UUID
    name: str
    interval_minutes: int
    max_items: int
    dry_run: bool
    is_active: bool
    next_run_at: datetime
    last_run_at: datetime | None = None
    created_at: datetime
