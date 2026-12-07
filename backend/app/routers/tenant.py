"""Tenant administration endpoints (API keys)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.auth import ApiKeyCreatedOut, ApiKeyIn, ApiKeyOut
from app.schemas.onboarding import TenantSettingsIn, TenantSettingsOut
from app.services import audit as audit_service
from app.services import auth as auth_service
from app.services import onboarding as onboarding_service


router = APIRouter(prefix="/api/tenant", tags=["tenant"])


def require_roles(*roles: str):
    def dependency(request: Request):
        role = getattr(request.state, "role", None)
        if role not in roles:
            raise HTTPException(403, "No tienes permiso para esta acción")
        return role

    return dependency


@router.get("/settings", response_model=TenantSettingsOut)
def get_settings_endpoint(
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator", "viewer")),
):
    return onboarding_service.get_tenant_settings(db, request.state.tenant_id)


@router.put("/settings", response_model=TenantSettingsOut)
def update_settings_endpoint(
    payload: TenantSettingsIn,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    result = onboarding_service.update_tenant_settings(
        db, request.state.tenant_id, payload
    )
    audit_service.record(
        db, request.state.tenant_id, getattr(request.state, "user_id", None),
        "tenant.settings", "tenant", request.state.tenant_id,
        {"name": payload.name, "currency": payload.currency,
         "timezone": payload.timezone},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return result


@router.get("/api-keys", response_model=list[ApiKeyOut])
def list_api_keys_endpoint(
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    tenant_id: UUID = request.state.tenant_id
    return auth_service.list_api_keys(db, tenant_id)


@router.post("/api-keys", response_model=ApiKeyCreatedOut, status_code=201)
def create_api_key_endpoint(
    payload: ApiKeyIn,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    tenant_id: UUID = request.state.tenant_id
    result = auth_service.create_api_key(db, tenant_id, payload)
    audit_service.record(
        db, tenant_id, getattr(request.state, "user_id", None),
        "api_key.create", "api_key", result.id,
        {"name": payload.name, "scopes": payload.scopes},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return result


@router.delete("/api-keys/{key_id}", status_code=204)
def revoke_api_key_endpoint(
    key_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    tenant_id: UUID = request.state.tenant_id
    if not auth_service.revoke_api_key(db, tenant_id, key_id):
        raise HTTPException(404, "API key not found")
    audit_service.record(
        db, tenant_id, getattr(request.state, "user_id", None),
        "api_key.revoke", "api_key", key_id,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return None
