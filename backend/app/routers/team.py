"""Team members, roles and invitations."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.tenant import require_roles
from app.schemas.team import (
    InvitationCreatedOut,
    InvitationIn,
    InvitationOut,
    MemberOut,
    MemberRoleIn,
)
from app.services import audit as audit_service
from app.services import team as team_service


router = APIRouter(prefix="/api/team", tags=["team"])


def _audit(request: Request, db: Session, action: str, entity: str | None,
           entity_id=None, payload: dict | None = None):
    audit_service.record(
        db,
        request.state.tenant_id,
        getattr(request.state, "user_id", None),
        action,
        entity=entity,
        entity_id=entity_id,
        payload=payload,
        ip=request.client.host if request.client else None,
    )


@router.get("/members", response_model=list[MemberOut])
def list_members_endpoint(
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin", "operator", "viewer")),
):
    return team_service.list_members(db, request.state.tenant_id)


@router.put("/members/{user_id}/role", response_model=MemberOut)
def update_member_endpoint(
    user_id: UUID,
    payload: MemberRoleIn,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    try:
        result = team_service.update_member_role(
            db, request.state.tenant_id, user_id, payload.role
        )
    except team_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    _audit(request, db, "member.role", "user", user_id, {"role": payload.role})
    db.commit()
    return result


@router.delete("/members/{user_id}", status_code=204)
def remove_member_endpoint(
    user_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    try:
        team_service.remove_member(db, request.state.tenant_id, user_id)
    except team_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    _audit(request, db, "member.remove", "user", user_id)
    db.commit()
    return None


@router.get("/invitations", response_model=list[InvitationOut])
def list_invitations_endpoint(
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    return team_service.list_invitations(db, request.state.tenant_id)


@router.post("/invitations", response_model=InvitationCreatedOut, status_code=201)
def create_invitation_endpoint(
    payload: InvitationIn,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    try:
        out, raw = team_service.create_invitation(
            db,
            request.state.tenant_id,
            payload,
            created_by=getattr(request.state, "user_id", None),
        )
    except team_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    _audit(
        request, db, "invitation.create", "invitation", out.id,
        {"email": payload.email, "role": payload.role},
    )
    db.commit()
    base = str(request.base_url).rstrip("/")
    return out.model_copy(update={"invite_url": f"{base}/?invite={raw}"})


@router.delete("/invitations/{invitation_id}", status_code=204)
def revoke_invitation_endpoint(
    invitation_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    _role: str = Depends(require_roles("owner", "admin")),
):
    if not team_service.revoke_invitation(
        db, request.state.tenant_id, invitation_id
    ):
        raise HTTPException(404, "Invitación no encontrada")
    _audit(request, db, "invitation.revoke", "invitation", invitation_id)
    db.commit()
    return None
