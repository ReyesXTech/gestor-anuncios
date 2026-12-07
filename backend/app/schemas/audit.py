"""Audit log schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AuditLogOut(BaseModel):
    id: int
    tenant_id: UUID
    user_id: UUID | None = None
    action: str
    entity: str | None = None
    entity_id: str | None = None
    payload_json: dict = Field(default_factory=dict)
    ip: str | None = None
    created_at: datetime
