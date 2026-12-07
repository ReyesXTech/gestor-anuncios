"""Authentication, workspaces and tenant API keys."""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import DEFAULT_TENANT_ID, settings
from app.models import Membership, RefreshToken, Tenant, TenantApiKey, User
from app.schemas.auth import (
    ApiKeyCreatedOut,
    ApiKeyIn,
    ApiKeyOut,
    AuthStatusOut,
    MeOut,
    RegisterIn,
    TenantBrief,
    TokenOut,
    UserOut,
    WorkspaceOut,
)
from app.services.categories import slugify
from app.tenant.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_api_key,
    new_refresh_token,
    verify_password,
)
from app.utils.logger import logger


class AuthError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class WorkspaceSelectionRequired(Exception):
    def __init__(self, workspaces: list[WorkspaceOut]):
        self.workspaces = workspaces
        super().__init__("Workspace selection required")


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.execute(
        select(User).where(func.lower(User.email) == _normalize_email(email))
    ).scalar_one_or_none()


def _slug_available(db: Session, base: str) -> str:
    slug = slugify(base)[:100] or "workspace"
    candidate = slug
    counter = 2
    while db.execute(
        select(Tenant.id).where(Tenant.slug == candidate)
    ).scalar_one_or_none() is not None:
        candidate = f"{slug[:110]}-{counter}"
        counter += 1
    return candidate


def _workspaces_for_user(db: Session, user_id: UUID) -> list[WorkspaceOut]:
    rows = db.execute(
        select(Membership, Tenant)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(Membership.user_id == user_id)
        .order_by(Tenant.name.asc())
    ).all()
    return [
        WorkspaceOut(
            id=tenant.id,
            name=tenant.name,
            slug=tenant.slug,
            role=membership.role,
        )
        for membership, tenant in rows
    ]


def _membership(
    db: Session, user_id: UUID, tenant_id: UUID
) -> Membership | None:
    return db.execute(
        select(Membership)
        .where(Membership.user_id == user_id)
        .where(Membership.tenant_id == tenant_id)
    ).scalar_one_or_none()


def _tenant(db: Session, tenant_id: UUID) -> Tenant | None:
    return db.get(Tenant, tenant_id)


def _issue_tokens(
    db: Session,
    user: User,
    tenant: Tenant,
    role: str,
    workspaces: list[WorkspaceOut],
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenOut:
    access = create_access_token(user.id, tenant.id, role)
    raw_refresh = new_refresh_token()
    db.add(
        RefreshToken(
            id=uuid4(),
            user_id=user.id,
            tenant_id=tenant.id,
            token_hash=hash_token(raw_refresh),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.refresh_token_days),
            user_agent=(user_agent or "")[:300] or None,
            ip=ip,
        )
    )
    db.flush()
    return TokenOut(
        access_token=access,
        expires_in=settings.access_token_minutes * 60,
        refresh_token=raw_refresh,
        user=UserOut(
            id=user.id, email=user.email, full_name=user.full_name,
            is_superadmin=user.is_superadmin,
        ),
        tenant=TenantBrief(id=tenant.id, name=tenant.name, slug=tenant.slug),
        role=role,
        workspaces=workspaces,
    )


def register(
    db: Session,
    data: RegisterIn,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenOut:
    if get_user_by_email(db, data.email) is not None:
        raise AuthError(409, "Ya existe una cuenta con ese email")

    slug = _slug_available(db, data.tenant_slug or data.tenant_name)
    tenant = Tenant(
        id=uuid4(),
        name=data.tenant_name,
        slug=slug,
        status="active",
        plan_code="trial",
        currency="USD",
    )
    user = User(
        id=uuid4(),
        email=_normalize_email(data.email),
        password_hash=hash_password(data.password),
        full_name=(data.full_name or "").strip() or None,
        is_active=True,
    )
    membership = Membership(
        tenant_id=tenant.id,
        user_id=user.id,
        role="owner",
    )
    # Flush parents first: Membership has FKs to both and no ORM
    # relationships, so the unit of work cannot infer the order.
    db.add(tenant)
    db.add(user)
    db.flush()
    db.add(membership)
    db.flush()
    logger.info("Tenant registered: slug=%r user=%r", tenant.slug, user.email)
    return _issue_tokens(
        db, user, tenant, "owner", _workspaces_for_user(db, user.id),
        user_agent=user_agent, ip=ip,
    )


def login(
    db: Session,
    data,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenOut:
    user = get_user_by_email(db, data.email)
    if user is None or not user.is_active or not verify_password(
        user.password_hash, data.password
    ):
        raise AuthError(401, "Email o contraseña incorrectos")

    workspaces = _workspaces_for_user(db, user.id)
    if not workspaces:
        raise AuthError(403, "La cuenta no pertenece a ningún workspace")

    tenant_id = data.tenant_id
    if tenant_id is None:
        if len(workspaces) > 1:
            raise WorkspaceSelectionRequired(workspaces)
        tenant_id = workspaces[0].id

    role = next((w.role for w in workspaces if w.id == tenant_id), None)
    if role is None:
        raise AuthError(403, "No perteneces a ese workspace")

    tenant = _tenant(db, tenant_id)
    if tenant is None:
        raise AuthError(404, "Workspace no encontrado")

    user.last_login_at = datetime.now(timezone.utc)
    db.flush()
    return _issue_tokens(
        db, user, tenant, role, workspaces, user_agent=user_agent, ip=ip
    )


def refresh(
    db: Session,
    raw_token: str,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenOut:
    row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token))
    ).scalar_one_or_none()
    if row is None or row.revoked_at is not None:
        raise AuthError(401, "Refresh token inválido")
    if row.expires_at <= datetime.now(timezone.utc):
        raise AuthError(401, "Refresh token expirado")

    user = db.get(User, row.user_id)
    membership = _membership(db, row.user_id, row.tenant_id)
    tenant = _tenant(db, row.tenant_id)
    if user is None or not user.is_active or membership is None or tenant is None:
        raise AuthError(401, "Sesión inválida")

    row.revoked_at = datetime.now(timezone.utc)
    db.flush()
    return _issue_tokens(
        db, user, tenant, membership.role,
        _workspaces_for_user(db, user.id), user_agent=user_agent, ip=ip,
    )


def logout(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token))
    ).scalar_one_or_none()
    if row is not None and row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.flush()


def select_workspace(
    db: Session,
    user_id: UUID,
    tenant_id: UUID,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenOut:
    membership = _membership(db, user_id, tenant_id)
    tenant = _tenant(db, tenant_id)
    user = db.get(User, user_id)
    if membership is None or tenant is None or user is None:
        raise AuthError(403, "No perteneces a ese workspace")
    return _issue_tokens(
        db, user, tenant, membership.role,
        _workspaces_for_user(db, user.id), user_agent=user_agent, ip=ip,
    )


def list_workspaces(db: Session, user_id: UUID) -> list[WorkspaceOut]:
    return _workspaces_for_user(db, user_id)


def me(db: Session, user_id: UUID, tenant_id: UUID, role: str) -> MeOut:
    user = db.get(User, user_id)
    tenant = _tenant(db, tenant_id)
    if user is None or tenant is None:
        raise AuthError(404, "Usuario o workspace no encontrado")
    return MeOut(
        user=UserOut(
            id=user.id, email=user.email, full_name=user.full_name,
            is_superadmin=user.is_superadmin,
        ),
        tenant=TenantBrief(id=tenant.id, name=tenant.name, slug=tenant.slug),
        role=role,
        auth_mode=settings.auth_mode,
        workspaces=_workspaces_for_user(db, user.id),
    )


def status(db: Session) -> AuthStatusOut:
    count = db.scalar(select(func.count(User.id))) or 0
    return AuthStatusOut(
        auth_mode=settings.auth_mode,
        needs_setup=count == 0,
        default_tenant_id=DEFAULT_TENANT_ID,
    )


def list_api_keys(db: Session, tenant_id: UUID) -> list[ApiKeyOut]:
    rows = db.execute(
        select(TenantApiKey)
        .where(TenantApiKey.tenant_id == tenant_id)
        .order_by(TenantApiKey.created_at.desc())
    ).scalars().all()
    return [
        ApiKeyOut(
            id=r.id, name=r.name, prefix=r.prefix, scopes=r.scopes,
            last_used_at=r.last_used_at, revoked_at=r.revoked_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


def create_api_key(
    db: Session, tenant_id: UUID, data: ApiKeyIn
) -> ApiKeyCreatedOut:
    raw, key_hash, prefix = new_api_key()
    row = TenantApiKey(
        id=uuid4(),
        tenant_id=tenant_id,
        name=data.name,
        key_hash=key_hash,
        prefix=prefix,
        scopes=data.scopes,
    )
    db.add(row)
    db.flush()
    logger.info("Tenant API key created: tenant=%s prefix=%s", tenant_id, prefix)
    return ApiKeyCreatedOut(
        id=row.id, name=row.name, prefix=row.prefix, scopes=row.scopes,
        last_used_at=None, revoked_at=None, created_at=row.created_at,
        key=raw,
    )


def revoke_api_key(db: Session, tenant_id: UUID, key_id: UUID) -> bool:
    row = db.execute(
        select(TenantApiKey)
        .where(TenantApiKey.id == key_id)
        .where(TenantApiKey.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if row is None:
        return False
    row.revoked_at = datetime.now(timezone.utc)
    db.flush()
    return True


def resolve_api_key(db: Session, raw_key: str) -> TenantApiKey | None:
    return db.execute(
        select(TenantApiKey)
        .where(TenantApiKey.key_hash == hash_token(raw_key))
        .where(TenantApiKey.revoked_at.is_(None))
    ).scalar_one_or_none()
