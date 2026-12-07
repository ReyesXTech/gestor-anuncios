"""Auth endpoints: register, login, refresh, workspace selection, me."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas.auth import (
    AuthStatusOut,
    LoginIn,
    MeOut,
    RefreshIn,
    RegisterIn,
    SelectWorkspaceIn,
    TokenOut,
    WorkspaceOut,
)
from app.schemas.team import AcceptInvitationIn
from app.services import audit as audit_service
from app.services import auth as auth_service
from app.services import team as team_service


router = APIRouter(prefix="/api/auth", tags=["auth"])
REFRESH_COOKIE = "refresh_token"


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    ua = request.headers.get("user-agent")
    ip = request.client.host if request.client else None
    return ua, ip


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        path="/api/auth",
        httponly=True,
        samesite="lax",
        secure=settings.auth_cookie_secure,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")


@router.get("/status", response_model=AuthStatusOut)
def status_endpoint(db: Session = Depends(get_db)):
    return auth_service.status(db)


@router.post("/register", response_model=TokenOut, status_code=201)
def register_endpoint(
    payload: RegisterIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ua, ip = _client_meta(request)
    try:
        result = auth_service.register(db, payload, user_agent=ua, ip=ip)
    except auth_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    db.commit()
    _set_refresh_cookie(response, result.refresh_token)
    return result


@router.post("/login", response_model=TokenOut)
def login_endpoint(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ua, ip = _client_meta(request)
    try:
        result = auth_service.login(db, payload, user_agent=ua, ip=ip)
    except auth_service.WorkspaceSelectionRequired as e:
        db.rollback()
        raise HTTPException(
            409,
            {
                "error": "workspace_selection_required",
                "workspaces": [w.model_dump(mode="json") for w in e.workspaces],
            },
        )
    except auth_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    db.commit()
    _set_refresh_cookie(response, result.refresh_token)
    return result


@router.post("/refresh", response_model=TokenOut)
def refresh_endpoint(
    request: Request,
    response: Response,
    body: RefreshIn | None = None,
    db: Session = Depends(get_db),
):
    raw = (body.refresh_token if body else None) or request.cookies.get(
        REFRESH_COOKIE
    )
    if not raw:
        raise HTTPException(401, "Falta el refresh token")
    ua, ip = _client_meta(request)
    try:
        result = auth_service.refresh(db, raw, user_agent=ua, ip=ip)
    except auth_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    db.commit()
    _set_refresh_cookie(response, result.refresh_token)
    return result


@router.post("/logout", status_code=204)
def logout_endpoint(
    request: Request,
    response: Response,
    body: RefreshIn | None = None,
    db: Session = Depends(get_db),
):
    raw = (body.refresh_token if body else None) or request.cookies.get(
        REFRESH_COOKIE
    )
    auth_service.logout(db, raw)
    db.commit()
    _clear_refresh_cookie(response)
    return None


@router.get("/me", response_model=MeOut)
def me_endpoint(request: Request, db: Session = Depends(get_db)):
    user_id = getattr(request.state, "user_id", None)
    tenant_id = getattr(request.state, "tenant_id", None)
    role = getattr(request.state, "role", None)
    if user_id is None or tenant_id is None:
        raise HTTPException(401, "Autenticación requerida")
    try:
        return auth_service.me(db, user_id, tenant_id, role)
    except auth_service.AuthError as e:
        raise HTTPException(e.status_code, e.detail)


@router.get("/workspaces", response_model=list[WorkspaceOut])
def workspaces_endpoint(request: Request, db: Session = Depends(get_db)):
    user_id = getattr(request.state, "user_id", None)
    if user_id is None:
        raise HTTPException(401, "Autenticación requerida")
    return auth_service.list_workspaces(db, user_id)


@router.post("/accept-invitation", response_model=TokenOut)
def accept_invitation_endpoint(
    payload: AcceptInvitationIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    try:
        result = team_service.accept_invitation(db, payload)
    except team_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    audit_service.record(
        db, result.tenant.id, result.user.id,
        "invitation.accept", "invitation", None,
        {"role": result.role},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    _set_refresh_cookie(response, result.refresh_token)
    return result


@router.post("/select-workspace", response_model=TokenOut)
def select_workspace_endpoint(
    payload: SelectWorkspaceIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    user_id = getattr(request.state, "user_id", None)
    if user_id is None:
        raise HTTPException(401, "Autenticación requerida")
    ua, ip = _client_meta(request)
    try:
        result = auth_service.select_workspace(
            db, user_id, payload.tenant_id, user_agent=ua, ip=ip
        )
    except auth_service.AuthError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.detail)
    db.commit()
    _set_refresh_cookie(response, result.refresh_token)
    return result
