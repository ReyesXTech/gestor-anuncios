"""Team, invitations and role schemas."""

import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROLES = {"owner", "admin", "operator", "viewer"}


class InvitationIn(BaseModel):
    email: str
    role: str = "operator"

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("email inválido")
        return v

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in ROLES:
            raise ValueError(f"role debe ser uno de: {', '.join(sorted(ROLES))}")
        return v


class InvitationOut(BaseModel):
    id: UUID
    email: str
    role: str
    expires_at: datetime
    accepted_at: datetime | None = None
    created_at: datetime


class InvitationCreatedOut(InvitationOut):
    token: str
    invite_url: str


class MemberOut(BaseModel):
    user_id: UUID
    email: str
    full_name: str | None = None
    role: str
    joined_at: datetime


class MemberRoleIn(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in ROLES:
            raise ValueError(f"role debe ser uno de: {', '.join(sorted(ROLES))}")
        return v


class AcceptInvitationIn(BaseModel):
    token: str = Field(min_length=10)
    password: str = Field(min_length=8, max_length=200)
    full_name: str | None = Field(default=None, max_length=200)
