"""Facebook page service: CRUD, default page and category assignment.

Rules:
- Page name is case-insensitively unique.
- At most one default page (partial unique index in DB).
- A default page must be active.
- Deleting a page sets its categories' facebook_page_id to NULL.
"""

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Category, FacebookPage
from app.schemas.facebook_page import FacebookPageIn
from app.tenant.context import current_tenant_id
from app.utils.logger import logger


def _check_name_available(
    db: Session, name: str, exclude_id: int | None = None
) -> None:
    stmt = select(FacebookPage.id).where(
        func.lower(FacebookPage.name) == name.lower()
    )
    if exclude_id is not None:
        stmt = stmt.where(FacebookPage.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ValueError(f"Ya existe una página con el nombre '{name}'")


def _unset_other_defaults(db: Session, page_id: int | None = None) -> None:
    tenant_id = current_tenant_id()
    if tenant_id is None:
        raise ValueError("No hay tenant activo")
    stmt = (
        update(FacebookPage)
        .where(FacebookPage.tenant_id == tenant_id)
        .values(is_default=False)
    )
    if page_id is not None:
        stmt = stmt.where(FacebookPage.id != page_id)
    db.execute(stmt)


def _category_counts(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(Category.facebook_page_id, func.count(Category.id))
        .where(Category.facebook_page_id.isnot(None))
        .group_by(Category.facebook_page_id)
    ).all()
    return {int(page_id): int(count) for page_id, count in rows}


def _serialize(page: FacebookPage, counts: dict[int, int]) -> dict:
    return {
        "id": page.id,
        "name": page.name,
        "url": page.url,
        "is_default": page.is_default,
        "is_active": page.is_active,
        "sort_order": page.sort_order,
        "created_at": page.created_at,
        "category_count": counts.get(page.id, 0),
    }


def list_pages(db: Session) -> list[dict]:
    pages = db.execute(
        select(FacebookPage).order_by(
            FacebookPage.sort_order.asc(),
            func.lower(FacebookPage.name).asc(),
        )
    ).scalars().all()
    counts = _category_counts(db)
    return [_serialize(page, counts) for page in pages]


def get_page(db: Session, page_id: int) -> FacebookPage | None:
    return db.get(FacebookPage, page_id)


def get_page_with_count(db: Session, page_id: int) -> dict | None:
    page = db.get(FacebookPage, page_id)
    if page is None:
        return None
    return _serialize(page, _category_counts(db))


def create_page(db: Session, data: FacebookPageIn) -> FacebookPage:
    _check_name_available(db, data.name)
    if data.is_default and not data.is_active:
        raise ValueError("Una página predeterminada debe estar activa")

    if data.is_default:
        # Unset before inserting: the partial unique index allows only one.
        _unset_other_defaults(db)

    page = FacebookPage(
        name=data.name,
        url=data.url,
        is_default=bool(data.is_default),
        is_active=bool(data.is_active),
        sort_order=data.sort_order,
    )
    db.add(page)
    db.flush()
    logger.info("Facebook page created: id=%d name=%r", page.id, page.name)
    return page


def update_page(
    db: Session, page: FacebookPage, data: FacebookPageIn
) -> FacebookPage:
    _check_name_available(db, data.name, exclude_id=page.id)
    if data.is_default and not data.is_active:
        raise ValueError("Una página predeterminada debe estar activa")
    if page.is_default and data.is_default and not data.is_active:
        raise ValueError(
            "No puedes desactivar la página predeterminada; asigna otra primero"
        )

    if data.is_default:
        # Unset before marking this one: the partial unique index allows one.
        _unset_other_defaults(db, page.id)

    page.name = data.name
    page.url = data.url
    page.is_active = bool(data.is_active)
    page.sort_order = data.sort_order
    page.is_default = bool(data.is_default)
    db.flush()
    logger.info("Facebook page updated: id=%d name=%r", page.id, page.name)
    return page


def delete_page(db: Session, page: FacebookPage) -> None:
    page_id = page.id
    db.delete(page)
    db.flush()
    logger.info("Facebook page deleted: id=%d (categories set to NULL)", page_id)


def assign_page_to_category(
    db: Session, category: Category, page_id: int | None
) -> Category:
    if page_id is not None:
        page = db.get(FacebookPage, page_id)
        if page is None:
            raise ValueError("La página indicada no existe")
    category.facebook_page_id = page_id
    db.flush()
    logger.info(
        "Category %d assigned to Facebook page %s", category.id, page_id
    )
    return category


def get_default_page(db: Session) -> FacebookPage | None:
    return db.execute(
        select(FacebookPage)
        .where(FacebookPage.is_default.is_(True))
        .where(FacebookPage.is_active.is_(True))
        .order_by(FacebookPage.id.asc())
        .limit(1)
    ).scalar_one_or_none()


def resolve_publish_target(
    listing, default_page: FacebookPage | None
) -> dict | None:
    """Resolve which page this listing should be published to.

    Priority: category page (if active) → active default page → None.
    """
    category = getattr(listing, "category", None)
    page = getattr(category, "facebook_page", None) if category else None
    if page is not None and page.is_active:
        return {
            "page_id": page.id,
            "page_name": page.name,
            "source": "category",
        }
    if default_page is not None and default_page.is_active:
        return {
            "page_id": default_page.id,
            "page_name": default_page.name,
            "source": "default",
        }
    return None
