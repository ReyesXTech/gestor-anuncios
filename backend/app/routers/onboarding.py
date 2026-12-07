"""Onboarding status and starter data."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.tenant import require_roles
from app.schemas.onboarding import OnboardingStatusOut
from app.services import audit as audit_service
from app.services import onboarding as onboarding_service


router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


@router.get("/status", response_model=OnboardingStatusOut)
def status_endpoint(request: Request, db: Session = Depends(get_db)):
    return onboarding_service.get_status(db, request.state.tenant_id)


@router.post("/seed-categories")
def seed_categories_endpoint(
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    created = onboarding_service.seed_categories(db)
    db.commit()
    return {"created": created}


@router.post("/complete", status_code=204)
def complete_endpoint(
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    onboarding_service.complete(db)
    audit_service.record(
        db, request.state.tenant_id, getattr(request.state, "user_id", None),
        "onboarding.complete", "tenant", request.state.tenant_id,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return None
