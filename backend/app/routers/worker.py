"""Internal worker protocol (server-side Chrome)."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas.jobs import (
    WorkerCompleteIn,
    WorkerHeartbeatIn,
    WorkerItemResultIn,
)
from app.services import jobs as jobs_service


router = APIRouter(prefix="/api/worker", tags=["worker"])


def require_worker(request: Request) -> None:
    if not settings.worker_token:
        raise HTTPException(503, "Worker token no configurado")
    provided = request.headers.get("X-Worker-Token", "")
    if not secrets.compare_digest(provided, settings.worker_token):
        raise HTTPException(401, "Worker no autorizado")


@router.post("/heartbeat")
def heartbeat_endpoint(
    payload: WorkerHeartbeatIn,
    db: Session = Depends(get_db),
    _: None = Depends(require_worker),
):
    jobs_service.heartbeat(db, payload)
    db.commit()
    return {"ok": True}


@router.post("/jobs/claim")
def claim_endpoint(
    response: Response,
    worker_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(require_worker),
):
    try:
        payload = jobs_service.claim_job(db, worker_id)
        db.commit()
    except IntegrityError:
        db.rollback()
        response.status_code = 204
        return None
    if payload is None:
        response.status_code = 204
        return None
    return payload


@router.post("/jobs/{job_id}/items/{item_id}/result")
def item_result_endpoint(
    job_id: int,
    item_id: int,
    payload: WorkerItemResultIn,
    db: Session = Depends(get_db),
    _: None = Depends(require_worker),
):
    job = jobs_service.report_item(db, job_id, item_id, payload)
    if job is None:
        raise HTTPException(404, "Job/item not found")
    db.commit()
    return {"ok": True}


@router.post("/jobs/{job_id}/complete")
def complete_endpoint(
    job_id: int,
    payload: WorkerCompleteIn,
    db: Session = Depends(get_db),
    _: None = Depends(require_worker),
):
    job = jobs_service.complete_job(db, job_id, payload)
    if job is None:
        raise HTTPException(404, "Job not found")
    db.commit()
    return {"ok": True, "status": job.status}
