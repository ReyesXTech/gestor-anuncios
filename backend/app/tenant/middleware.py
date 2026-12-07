"""Resolve the tenant and principal for every /api request."""

import secrets

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.config import DEFAULT_TENANT_ID, settings
from app.database import SessionLocal
from app.models import Tenant
from app.services.auth import resolve_api_key
from app.tenant.context import clear_current_tenant, set_current_tenant
from app.tenant.security import decode_access_token

PUBLIC_PATHS = {
    "/api/health",
    "/api/auth/status",
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/refresh",
    "/api/auth/logout",
    "/api/auth/accept-invitation",
}


def _unauthorized(detail: str = "Unauthorized") -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={"ok": False, "error": detail},
    )


async def tenant_middleware(request: Request, call_next):
    path = request.url.path
    if (
        request.method == "OPTIONS"
        or not path.startswith("/api/")
        or path in PUBLIC_PATHS
        or path.startswith("/api/worker/")
    ):
        return await call_next(request)

    tenant_id = None
    user_id = None
    role = None
    auth_header = request.headers.get("Authorization", "")
    api_key = request.headers.get("X-API-Key", "").strip()

    # 1. JWT (dashboard / API clients with a user session)
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = decode_access_token(token)
        except Exception:
            return _unauthorized("Token inválido o expirado")
        tenant_id = payload["tenant_id"]
        user_id = payload["user_id"]
        role = payload.get("role", "operator")

    # 2. Static local API key (legacy compatibility)
    elif api_key and settings.api_key and secrets.compare_digest(
        api_key, settings.api_key
    ):
        tenant_id = DEFAULT_TENANT_ID
        role = "api"

    # 3. Per-tenant API key
    elif api_key:
        db = SessionLocal()
        try:
            row = resolve_api_key(db, api_key)
        finally:
            db.close()
        if row is None:
            return _unauthorized("API key inválida")
        tenant_id = row.tenant_id
        role = "api"

    # 4. No credentials
    else:
        if settings.auth_mode == "required" or settings.api_key:
            return _unauthorized("Autenticación requerida")

        # Legacy: only safe while there is exactly one workspace.
        db = SessionLocal()
        try:
            count = db.scalar(select(func.count(Tenant.id))) or 0
        finally:
            db.close()
        if count == 0:
            return JSONResponse(
                status_code=503,
                content={"ok": False, "error": "No hay workspace inicial"},
            )
        if count > 1:
            return _unauthorized(
                "Hay varios workspaces; activa AUTH_MODE=required e inicia sesión"
            )
        tenant_id = DEFAULT_TENANT_ID
        role = "owner"

    # Fail closed if a token points to a deleted tenant.
    db = SessionLocal()
    try:
        exists = db.get(Tenant, tenant_id)
    finally:
        db.close()
    if exists is None:
        return _unauthorized("Workspace inexistente")

    request.state.tenant_id = tenant_id
    request.state.user_id = user_id
    request.state.role = role
    set_current_tenant(tenant_id)
    try:
        return await call_next(request)
    finally:
        clear_current_tenant()
