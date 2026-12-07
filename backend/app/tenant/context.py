"""Per-request tenant context.

`TenantScoped` is a marker: every business model that must be isolated
inherits it (directly or through TenantMixin). The ORM filter in
`app.database` uses it to apply `tenant_id` criteria to every SELECT.
"""

from contextvars import ContextVar
from typing import Any
from uuid import UUID

from app.config import DEFAULT_TENANT_ID

_current_tenant: ContextVar[UUID | None] = ContextVar(
    "current_tenant", default=None
)


class TenantNotResolved(Exception):
    """Raised when a tenant-scoped query runs without a tenant."""


class CrossTenantWrite(Exception):
    """Raised when an UPDATE tries to move a row to another tenant."""


class TenantScoped:
    """Marker base for tenant-isolated models."""

    tenant_id: Any


def set_current_tenant(tenant_id: UUID | None) -> None:
    _current_tenant.set(tenant_id)


def current_tenant_id() -> UUID | None:
    return _current_tenant.get()


def clear_current_tenant() -> None:
    _current_tenant.set(None)
