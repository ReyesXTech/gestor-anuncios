"""Audit log writer/reader."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog
from app.schemas.audit import AuditLogOut


def record(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    action: str,
    entity: str | None = None,
    entity_id: str | None = None,
    payload: dict | None = None,
    ip: str | None = None,
) -> None:
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            payload_json=payload or {},
            ip=ip,
        )
    )


def list_logs(
    db: Session, tenant_id: UUID, limit: int = 100, offset: int = 0
) -> list[AuditLogOut]:
    rows = db.execute(
        select(AuditLog)
        .where(AuditLog.tenant_id == tenant_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()
    return [
        AuditLogOut(
            id=r.id,
            tenant_id=r.tenant_id,
            user_id=r.user_id,
            action=r.action,
            entity=r.entity,
            entity_id=r.entity_id,
            payload_json=r.payload_json or {},
            ip=r.ip,
            created_at=r.created_at,
        )
        for r in rows
    ]
