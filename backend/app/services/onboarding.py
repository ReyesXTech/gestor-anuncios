"""Onboarding checklist and starter data."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category, FacebookPage, Listing, Setting, Tenant
from app.schemas.category import CategoryIn
from app.schemas.onboarding import (
    OnboardingStatusOut,
    OnboardingStep,
    TenantSettingsIn,
    TenantSettingsOut,
)
from app.services.categories import create_category
from app.utils.logger import logger

COMPLETED_KEY = "onboarding_completed_at"

STARTER_CATEGORIES = [
    ("Casas", "#26a69a"),
    ("Vehículos Eléctricos", "#1e88e5"),
    ("Electrodomésticos", "#7cb342"),
    ("Paneles e Inversores", "#fbc02d"),
    ("Alimentos", "#ef5350"),
    ("Combustibles", "#ff7043"),
    ("Estaciones de Energía", "#8e24aa"),
]


def _setting(db: Session, key: str) -> Setting | None:
    return db.execute(
        select(Setting).where(Setting.key == key)
    ).scalar_one_or_none()


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def get_status(db: Session, tenant_id: UUID) -> OnboardingStatusOut:
    tenant = db.get(Tenant, tenant_id)
    pages = _count(db, FacebookPage)
    categories = _count(db, Category)
    listings = _count(db, Listing)
    completed = _setting(db, COMPLETED_KEY) is not None

    workspace_done = bool(tenant and tenant.name and tenant.currency)
    pages_done = pages > 0
    categories_done = categories > 0
    listings_done = listings > 0
    core_done = pages_done and categories_done and listings_done

    steps = [
        OnboardingStep(
            key="workspace",
            label="Datos del workspace",
            done=workspace_done,
            hint="Nombre, moneda y zona horaria.",
        ),
        OnboardingStep(
            key="pages",
            label="Páginas de Facebook",
            done=pages_done,
            hint="Añade al menos una página y marca la predeterminada.",
        ),
        OnboardingStep(
            key="categories",
            label="Categorías",
            done=categories_done,
            hint="Crea tus categorías o usa las sugeridas.",
        ),
        OnboardingStep(
            key="listings",
            label="Primer anuncio",
            done=listings_done,
            hint="Carga tu primer anuncio con fotos y precio.",
        ),
        OnboardingStep(
            key="complete",
            label="Listo para publicar",
            done=completed or core_done,
            hint="Configura tu agente de publicación cuando esté disponible.",
        ),
    ]

    return OnboardingStatusOut(
        needs_onboarding=not completed and not core_done,
        completed=completed,
        counts={
            "pages": pages,
            "categories": categories,
            "listings": listings,
        },
        steps=steps,
    )


def complete(db: Session) -> None:
    row = _setting(db, COMPLETED_KEY)
    if row is None:
        row = Setting(key=COMPLETED_KEY, value=datetime.now(timezone.utc).isoformat())
        db.add(row)
    else:
        row.value = datetime.now(timezone.utc).isoformat()
    db.flush()


def seed_categories(db: Session) -> list[str]:
    created: list[str] = []
    for name, color in STARTER_CATEGORIES:
        existing = db.execute(
            select(Category.id).where(func.lower(Category.name) == name.lower())
        ).scalar_one_or_none()
        if existing is not None:
            continue
        create_category(
            db,
            CategoryIn(name=name, color=color, sort_order=0),
        )
        created.append(name)
    db.flush()
    if created:
        logger.info("Onboarding starter categories created: %s", created)
    return created


def get_tenant_settings(db: Session, tenant_id: UUID) -> TenantSettingsOut:
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError("Workspace no encontrado")
    return TenantSettingsOut(
        id=tenant.id,
        name=tenant.name,
        slug=tenant.slug,
        currency=tenant.currency,
        timezone=tenant.timezone,
        plan_code=tenant.plan_code,
        status=tenant.status,
    )


def update_tenant_settings(
    db: Session, tenant_id: UUID, data: TenantSettingsIn
) -> TenantSettingsOut:
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError("Workspace no encontrado")
    tenant.name = data.name
    tenant.currency = data.currency
    tenant.timezone = data.timezone
    db.flush()
    logger.info("Tenant settings updated: id=%s name=%r", tenant.id, tenant.name)
    return get_tenant_settings(db, tenant_id)
