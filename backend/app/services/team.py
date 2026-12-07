"""Team members, roles and invitations."""

import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invitation, Membership, Tenant, User
from app.schemas.auth import TokenOut
from app.schemas.team import (
    AcceptInvitationIn,
    InvitationCreatedOut,
    InvitationIn,
    InvitationOut,
    MemberOut,
)
from app.services.auth import (
    AuthError,
    _issue_tokens,
    _workspaces_for_user,
    get_user_by_email,
)
from app.tenant.security import hash_password, hash_token, verify_password
from app.utils.logger import logger

ROLES = {"owner", "admin", "operator", "viewer"}
INVITATION_DAYS = 7


def list_members(db: Session, tenant_id: UUID) -> list[MemberOut]:
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == tenant_id)
        .order_by(User.email.asc())
    ).all()
    return [
        MemberOut(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=membership.role,
            joined_at=membership.created_at,
        )
        for membership, user in rows
    ]


def _owner_count(db: Session, tenant_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.tenant_id == tenant_id)
            .where(Membership.role == "owner")
        )
        or 0
    )


def update_member_role(
    db: Session, tenant_id: UUID, user_id: UUID, role: str
) -> MemberOut:
    if role not in ROLES:
        raise AuthError(400, "Rol inválido")
    membership = db.execute(
        select(Membership)
        .where(Membership.tenant_id == tenant_id)
        .where(Membership.user_id == user_id)
    ).scalar_one_or_none()
    if membership is None:
        raise AuthError(404, "Miembro no encontrado")
    if membership.role == "owner" and role != "owner":
        if _owner_count(db, tenant_id) <= 1:
            raise AuthError(409, "El workspace debe tener al menos un owner")
    membership.role = role
    db.flush()
    user = db.get(User, user_id)
    return MemberOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        joined_at=membership.created_at,
    )


def remove_member(db: Session, tenant_id: UUID, user_id: UUID) -> None:
    membership = db.execute(
        select(Membership)
        .where(Membership.tenant_id == tenant_id)
        .where(Membership.user_id == user_id)
    ).scalar_one_or_none()
    if membership is None:
        raise AuthError(404, "Miembro no encontrado")
    if membership.role == "owner" and _owner_count(db, tenant_id) <= 1:
        raise AuthError(409, "No puedes eliminar al único owner")
    db.delete(membership)
    db.flush()
    logger.info("Membership removed: tenant=%s user=%s", tenant_id, user_id)


def _serialize_invitation(inv: Invitation) -> dict:
    return {
        "id": inv.id,
        "email": inv.email,
        "role": inv.role,
        "expires_at": inv.expires_at,
        "accepted_at": inv.accepted_at,
        "created_at": inv.created_at,
    }


def list_invitations(db: Session, tenant_id: UUID) -> list[InvitationOut]:
    rows = db.execute(
        select(Invitation)
        .where(Invitation.tenant_id == tenant_id)
        .where(Invitation.accepted_at.is_(None))
        .where(Invitation.revoked_at.is_(None))
        .order_by(Invitation.created_at.desc())
    ).scalars().all()
    return [InvitationOut(**_serialize_invitation(inv)) for inv in rows]


def create_invitation(
    db: Session,
    tenant_id: UUID,
    data: InvitationIn,
    created_by: UUID | None,
) -> tuple[InvitationCreatedOut, str]:
    user = get_user_by_email(db, data.email)
    if user is not None:
        existing = db.execute(
            select(Membership)
            .where(Membership.tenant_id == tenant_id)
            .where(Membership.user_id == user.id)
        ).scalar_one_or_none()
        if existing is not None:
            raise AuthError(409, "Ese email ya pertenece al workspace")

    pending = db.execute(
        select(Invitation)
        .where(Invitation.tenant_id == tenant_id)
        .where(Invitation.email == data.email)
        .where(Invitation.accepted_at.is_(None))
        .where(Invitation.revoked_at.is_(None))
        .where(Invitation.expires_at > datetime.now(timezone.utc))
    ).scalar_one_or_none()
    if pending is not None:
        raise AuthError(409, "Ya hay una invitación pendiente para ese email")

    raw = secrets.token_urlsafe(32)
    invitation = Invitation(
        id=uuid4(),
        tenant_id=tenant_id,
        email=data.email,
        role=data.role,
        token_hash=hash_token(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=INVITATION_DAYS),
        created_by_user_id=created_by,
    )
    db.add(invitation)
    db.flush()
    logger.info(
        "Invitation created: tenant=%s email=%r role=%s",
        tenant_id, data.email, data.role,
    )
    out = InvitationCreatedOut(
        **_serialize_invitation(invitation),
        token=raw,
        invite_url="",
    )
    return out, raw


def revoke_invitation(db: Session, tenant_id: UUID, invitation_id: UUID) -> bool:
    inv = db.execute(
        select(Invitation)
        .where(Invitation.id == invitation_id)
        .where(Invitation.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if inv is None:
        return False
    inv.revoked_at = datetime.now(timezone.utc)
    db.flush()
    return True


def accept_invitation(
    db: Session, data: AcceptInvitationIn
) -> TokenOut:
    invitation = db.execute(
        select(Invitation).where(
            Invitation.token_hash == hash_token(data.token)
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if (
        invitation is None
        or invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= now
    ):
        raise AuthError(400, "Invitación inválida o expirada")

    tenant = db.get(Tenant, invitation.tenant_id)
    if tenant is None:
        raise AuthError(404, "Workspace no encontrado")

    user = get_user_by_email(db, invitation.email)
    if user is None:
        user = User(
            id=uuid4(),
            email=invitation.email,
            password_hash=hash_password(data.password),
            full_name=(data.full_name or "").strip() or None,
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        if not verify_password(user.password_hash, data.password):
            raise AuthError(401, "Contraseña incorrecta para esa cuenta")

    existing = db.execute(
        select(Membership)
        .where(Membership.tenant_id == tenant.id)
        .where(Membership.user_id == user.id)
    ).scalar_one_or_none()
    if existing is not None:
        raise AuthError(409, "Ya perteneces a ese workspace")

    db.add(
        Membership(
            tenant_id=tenant.id,
            user_id=user.id,
            role=invitation.role,
        )
    )
    invitation.accepted_at = now
    user.last_login_at = now
    db.flush()
    logger.info(
        "Invitation accepted: tenant=%s email=%r role=%s",
        tenant.id, invitation.email, invitation.role,
    )
    return _issue_tokens(
        db,
        user,
        tenant,
        invitation.role,
        _workspaces_for_user(db, user.id),
    )
