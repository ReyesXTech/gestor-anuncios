"""Auth and workspace schemas."""

import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=200)
    full_name: str | None = Field(default=None, max_length=200)
    tenant_name: str = Field(min_length=1, max_length=200)
    tenant_slug: str | None = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("email inválido")
        return v

    @field_validator("tenant_name")
    @classmethod
    def _tenant_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("tenant_name cannot be empty")
        return v


class LoginIn(BaseModel):
    email: str
    password: str
    tenant_id: UUID | None = None

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("email inválido")
        return v


class RefreshIn(BaseModel):
    refresh_token: str | None = None


class SelectWorkspaceIn(BaseModel):
    tenant_id: UUID


class WorkspaceOut(BaseModel):
    id: UUID
    name: str
    slug: str
    role: str


class UserOut(BaseModel):
    id: UUID
    email: str
    full_name: str | None = None
    is_superadmin: bool = False


class TenantBrief(BaseModel):
    id: UUID
    name: str
    slug: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str
    user: UserOut
    tenant: TenantBrief
    role: str
    workspaces: list[WorkspaceOut] = Field(default_factory=list)


class MeOut(BaseModel):
    user: UserOut
    tenant: TenantBrief
    role: str
    auth_mode: str
    workspaces: list[WorkspaceOut] = Field(default_factory=list)


class AuthStatusOut(BaseModel):
    auth_mode: str
    needs_setup: bool
    default_tenant_id: UUID


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scopes: str = "publishable:read"


class ApiKeyOut(BaseModel):
    id: UUID
    name: str
    prefix: str
    scopes: str
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class ApiKeyCreatedOut(ApiKeyOut):
    key: str
