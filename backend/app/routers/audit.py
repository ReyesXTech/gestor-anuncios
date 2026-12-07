"""Audit log endpoint (owner/admin)."""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.tenant import require_roles
from app.schemas.audit import AuditLogOut
from app.services import audit as audit_service


router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("", response_model=list[AuditLogOut])
def list_endpoint(
    request: Request,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    return audit_service.list_logs(
        db, request.state.tenant_id, limit=limit, offset=offset
    )
