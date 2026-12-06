"""Endpoints para disparar y monitorear la automatización de Facebook."""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.automation import manager


router = APIRouter(prefix="/api/automation", tags=["automation"])


class PublishIn(BaseModel):
    categories: list[int] = Field(default_factory=list)
    providers: list[int] = Field(default_factory=list)
    order: str = "created_desc"
    max_pages: int = 5
    batch_size: int = Field(0, ge=0, le=50)
    mode: str = Field("resume", pattern="^(fresh|resume)$")


@router.post("/login")
def start_login():
    try:
        job = manager.start_login()
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"job_id": job.job_id, "status": job.status}


@router.post("/publish")
def start_publish(body: PublishIn):
    try:
        job = manager.start_publish(
            categories=[str(c) for c in body.categories] or None,
            providers=[str(p) for p in body.providers] or None,
            order=body.order,
            max_pages=body.max_pages,
            batch_size=body.batch_size,
            mode=body.mode,
        )
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"job_id": job.job_id, "status": job.status}


@router.get("/state")
def get_state():
    """Estado guardado + si se puede retomar/descartar."""
    state = manager.read_state()
    busy = manager._is_busy()
    if state is None:
        return {
            "exists": False,
            "job_vivo": busy,
            "puede_retomar": False,
            "puede_descartar": False,
        }
    completados = state.get("completados", [])
    return {
        "exists": True,
        "version": state.get("version"),
        "completados_count": len(completados),
        "completados": completados,
        "ad_actual_id": state.get("ad_actual_id"),
        "grupos_publicados_count": len(state.get("grupos_publicados", [])),
        "batch_size": state.get("batch_size", 0),
        "ultima_actualizacion": state.get("ultima_actualizacion"),
        "job_vivo": busy,
        "puede_retomar": not busy,
        "puede_descartar": not busy,
    }


@router.delete("/state")
def delete_state():
    if manager._is_busy():
        raise HTTPException(409, "Hay un job en curso")
    ok = manager.clear_state()
    return {"ok": ok}


@router.get("/last-logs")
def get_last_logs(lines: int = Query(1500, ge=1, le=5000)):
    """Últimas N líneas del log del job más reciente (aunque haya terminado)."""
    return {"lines": manager.read_last_logs(lines=lines)}


@router.get("/current")
def get_current():
    data = manager.current()
    if data is None:
        return {"active": None}
    return {"active": data}


@router.get("/status/{job_id}")
def get_status(job_id: str, lines: int = Query(60, ge=1, le=5000)):
    data = manager.get_status(job_id, tail_lines=lines)
    if data is None:
        raise HTTPException(404, "Job not found")
    return data


@router.post("/{job_id}/login-confirm")
def login_confirm(job_id: str):
    if not manager.confirm_login(job_id):
        raise HTTPException(404, "Job not found or not a running login job")
    return {"ok": True}


@router.post("/{job_id}/stop")
def stop_job(job_id: str):
    if not manager.stop(job_id):
        raise HTTPException(404, "Job not found or already stopped")
    return {"ok": True}
