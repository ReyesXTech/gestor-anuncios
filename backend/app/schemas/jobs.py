"""Publish job and worker schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class PublishJobIn(BaseModel):
    listing_ids: list[int] = Field(default_factory=list)
    all_publishable: bool = False
    limit: int = Field(default=50, ge=1, le=200)
    dry_run: bool = False


class PublishJobItemOut(BaseModel):
    id: int
    listing_id: int | None = None
    page_id: int | None = None
    page_name: str
    status: str
    attempts: int
    error: str | None = None
    external_url: str | None = None
    duration_ms: int | None = None


class PublishJobOut(BaseModel):
    id: int
    tenant_id: UUID
    status: str
    mode: str
    dry_run: bool
    total: int
    succeeded: int
    failed: int
    error: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    items: list[PublishJobItemOut] = Field(default_factory=list)


class WorkerItemResultIn(BaseModel):
    status: str = Field(pattern="^(success|failed|skipped)$")
    error: str | None = None
    external_url: str | None = None
    duration_ms: int | None = None


class WorkerCompleteIn(BaseModel):
    error: str | None = None


class WorkerHeartbeatIn(BaseModel):
    worker_id: str = Field(min_length=1, max_length=100)
    status: str = Field(pattern="^(idle|busy|dead)$")
    current_tenant_id: UUID | None = None
    current_job_id: int | None = None
    chrome_pid: int | None = None


class TenantAdminOut(BaseModel):
    id: UUID
    name: str
    slug: str
    status: str
    plan_code: str
    limits_json: dict = Field(default_factory=dict)


class TenantLimitsIn(BaseModel):
    plan_code: str | None = None
    max_active_listings: int | None = None
    max_pages: int | None = None
    max_jobs_day: int | None = None
    max_jobs_month: int | None = None
    max_storage_mb: int | None = None


class TenantStatusIn(BaseModel):
    status: str = Field(pattern="^(active|suspended|cancelled|trial)$")
