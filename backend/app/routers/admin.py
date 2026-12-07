"""Platform superadmin: tenant limits and status."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Tenant, User
from app.schemas.jobs import TenantAdminOut, TenantLimitsIn, TenantStatusIn
from app.services import audit as audit_service
from app.services import jobs as jobs_service


router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_superadmin(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = getattr(request.state, "user_id", None)
    if user_id is None:
        raise HTTPException(403, "Superadmin requerido")
    user = db.get(User, user_id)
    if user is None or not user.is_superadmin:
        raise HTTPException(403, "Superadmin requerido")
    return user


@router.get("/tenants", response_model=list[TenantAdminOut])
def list_tenants_endpoint(
    db: Session = Depends(get_db),
    _user: User = Depends(require_superadmin),
):
    return [
        TenantAdminOut(
            id=t.id,
            name=t.name,
            slug=t.slug,
            status=t.status,
            plan_code=t.plan_code,
            limits_json=t.limits_json or {},
        )
        for t in jobs_service.list_tenants_admin(db)
    ]


@router.put("/tenants/{tenant_id}/limits", response_model=TenantAdminOut)
def update_limits_endpoint(
    tenant_id: UUID,
    payload: TenantLimitsIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_superadmin),
):
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    limits = dict(tenant.limits_json or {})
    for key, value in payload.model_dump(exclude_none=True).items():
        if key == "plan_code":
            tenant.plan_code = value
        else:
            limits[key] = value
    tenant.limits_json = limits
    audit_service.record(
        db, tenant.id, user.id, "admin.limits", "tenant", tenant.id,
        payload.model_dump(exclude_none=True),
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return TenantAdminOut(
        id=tenant.id, name=tenant.name, slug=tenant.slug, status=tenant.status,
        plan_code=tenant.plan_code, limits_json=tenant.limits_json or {},
    )


@router.put("/tenants/{tenant_id}/status", response_model=TenantAdminOut)
def update_status_endpoint(
    tenant_id: UUID,
    payload: TenantStatusIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_superadmin),
):
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    tenant.status = payload.status
    audit_service.record(
        db, tenant.id, user.id, "admin.status", "tenant", tenant.id,
        {"status": payload.status},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return TenantAdminOut(
        id=tenant.id, name=tenant.name, slug=tenant.slug, status=tenant.status,
        plan_code=tenant.plan_code, limits_json=tenant.limits_json or {},
    )
