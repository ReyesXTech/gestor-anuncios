"""Recurring publish schedule endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.tenant import require_roles
from app.schemas.schedules import ScheduleIn, ScheduleOut
from app.services import audit as audit_service
from app.services import schedules as schedules_service


router = APIRouter(prefix="/api/schedules", tags=["schedules"])


@router.get("", response_model=list[ScheduleOut])
def list_endpoint(
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator", "viewer")),
):
    return schedules_service.list_schedules(db, request.state.tenant_id)


@router.post("", response_model=ScheduleOut, status_code=201)
def create_endpoint(
    payload: ScheduleIn,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator")),
):
    result = schedules_service.create_schedule(
        db,
        request.state.tenant_id,
        payload,
        created_by=getattr(request.state, "user_id", None),
    )
    audit_service.record(
        db, request.state.tenant_id, getattr(request.state, "user_id", None),
        "schedule.create", "publish_schedule", result.id,
        {"interval_minutes": payload.interval_minutes, "dry_run": payload.dry_run},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return result


@router.put("/{schedule_id}", response_model=ScheduleOut)
def update_endpoint(
    schedule_id: int,
    payload: ScheduleIn,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator")),
):
    result = schedules_service.update_schedule(
        db, request.state.tenant_id, schedule_id, payload
    )
    if result is None:
        raise HTTPException(404, "Schedule not found")
    audit_service.record(
        db, request.state.tenant_id, getattr(request.state, "user_id", None),
        "schedule.update", "publish_schedule", schedule_id,
        {"interval_minutes": payload.interval_minutes, "is_active": payload.is_active},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return result


@router.delete("/{schedule_id}", status_code=204)
def delete_endpoint(
    schedule_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator")),
):
    if not schedules_service.delete_schedule(
        db, request.state.tenant_id, schedule_id
    ):
        raise HTTPException(404, "Schedule not found")
    audit_service.record(
        db, request.state.tenant_id, getattr(request.state, "user_id", None),
        "schedule.delete", "publish_schedule", schedule_id,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return None
