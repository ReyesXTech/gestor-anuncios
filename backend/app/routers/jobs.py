"""Publish job endpoints for the dashboard."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.tenant import require_roles
from app.schemas.jobs import PublishJobIn, PublishJobOut
from app.services import audit as audit_service
from app.services import jobs as jobs_service


router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.post("", response_model=PublishJobOut, status_code=201)
def create_endpoint(
    payload: PublishJobIn,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator")),
):
    try:
        job = jobs_service.create_job(
            db,
            request.state.tenant_id,
            payload,
            requested_by=getattr(request.state, "user_id", None),
        )
    except jobs_service.JobError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    audit_service.record(
        db, request.state.tenant_id, getattr(request.state, "user_id", None),
        "job.create", "publish_job", job.id,
        {"total": job.total, "dry_run": job.dry_run},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return jobs_service.get_job(db, request.state.tenant_id, job.id)


@router.get("", response_model=list[PublishJobOut])
def list_endpoint(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator", "viewer")),
):
    return jobs_service.list_jobs(
        db, request.state.tenant_id, limit=limit, offset=offset
    )


@router.get("/{job_id}", response_model=PublishJobOut)
def get_endpoint(
    job_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator", "viewer")),
):
    job = jobs_service.get_job(db, request.state.tenant_id, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


@router.post("/{job_id}/cancel", status_code=204)
def cancel_endpoint(
    job_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator")),
):
    if not jobs_service.cancel_job(db, request.state.tenant_id, job_id):
        raise HTTPException(404, "Job not found or not cancellable")
    audit_service.record(
        db, request.state.tenant_id, getattr(request.state, "user_id", None),
        "job.cancel", "publish_job", job_id,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return None
