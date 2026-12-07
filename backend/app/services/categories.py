"""Category service: slug generation, CRUD, name uniqueness.

Rules:
- Name is case-insensitively unique.
- Slug is auto-generated from name, unique, and only regenerated on name
  change (never silently overwritten otherwise).
- Delete uses ON DELETE SET NULL at DB level: listings become uncategorized.
"""

import re
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Category, Listing
from app.schemas.category import CategoryIn
from app.utils.logger import logger


SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(name: str) -> str:
    """Convert a name to a URL-safe slug.

    - lowercase
    - strips accents (NFKD)
    - non-alphanumeric → hyphen
    - collapses consecutive hyphens
    - trims leading/trailing hyphens
    """
    normalized = unicodedata.normalize("NFKD", name)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    lowered = ascii_only.lower()
    slug = SLUG_RE.sub("-", lowered).strip("-")
    return slug or "categoria"


def _unique_slug(db: Session, base: str, exclude_id: int | None = None) -> str:
    """Return a slug that is not used yet. If taken, appends -2, -3, ..."""
    slug = base
    counter = 2
    while True:
        stmt = select(Category.id).where(Category.slug == slug)
        if exclude_id is not None:
            stmt = stmt.where(Category.id != exclude_id)
        existing = db.execute(stmt).scalar_one_or_none()
        if existing is None:
            return slug
        slug = f"{base}-{counter}"
        counter += 1


def _check_name_available(
    db: Session, name: str, exclude_id: int | None = None
) -> None:
    """Raise ValueError if another category uses this name (case-insensitive)."""
    stmt = select(Category.id).where(func.lower(Category.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(Category.id != exclude_id)
    existing = db.execute(stmt).scalar_one_or_none()
    if existing is not None:
        raise ValueError(f"Ya existe una categoría con el nombre '{name}'")


# ----------------------------------------------------------------------
# CRUD
# ----------------------------------------------------------------------
def list_categories(db: Session) -> list[dict]:
    """Return all categories with listing_count, ordered by sort_order, name."""
    count_subq = (
        select(Listing.category_id, func.count(Listing.id).label("cnt"))
        .where(Listing.category_id.isnot(None))
        .group_by(Listing.category_id)
        .subquery()
    )
    stmt = (
        select(Category, func.coalesce(count_subq.c.cnt, 0))
        .options(joinedload(Category.facebook_page))
        .outerjoin(count_subq, count_subq.c.category_id == Category.id)
        .order_by(Category.sort_order.asc(), Category.name.asc())
    )
    result = []
    for cat, cnt in db.execute(stmt).all():
        d = {
            "id": cat.id,
            "name": cat.name,
            "slug": cat.slug,
            "color": cat.color,
            "description": cat.description,
            "sort_order": cat.sort_order,
            "facebook_page": cat.facebook_page,
            "created_at": cat.created_at,
            "listing_count": int(cnt or 0),
        }
        result.append(d)
    return result


def get_category(db: Session, category_id: int) -> Category | None:
    return db.get(Category, category_id)


def get_category_with_count(db: Session, category_id: int) -> dict | None:
    cat = db.get(Category, category_id)
    if cat is None:
        return None
    cnt = db.scalar(
        select(func.count(Listing.id)).where(Listing.category_id == category_id)
    ) or 0
    return {
        "id": cat.id,
        "name": cat.name,
        "slug": cat.slug,
        "color": cat.color,
        "description": cat.description,
        "sort_order": cat.sort_order,
        "facebook_page": cat.facebook_page,
        "created_at": cat.created_at,
        "listing_count": int(cnt),
    }


def create_category(db: Session, data: CategoryIn) -> Category:
    _check_name_available(db, data.name)
    slug = _unique_slug(db, slugify(data.name))
    cat = Category(
        name=data.name,
        slug=slug,
        color=data.color,
        description=data.description,
        sort_order=data.sort_order,
    )
    db.add(cat)
    db.flush()
    logger.info("Category created: id=%d name=%r slug=%r", cat.id, cat.name, cat.slug)
    return cat


def update_category(
    db: Session, category: Category, data: CategoryIn
) -> Category:
    _check_name_available(db, data.name, exclude_id=category.id)

    if data.name != category.name:
        category.slug = _unique_slug(
            db, slugify(data.name), exclude_id=category.id
        )

    category.name = data.name
    category.color = data.color
    category.description = data.description
    category.sort_order = data.sort_order
    db.flush()
    logger.info("Category updated: id=%d name=%r", category.id, category.name)
    return category


def delete_category(db: Session, category: Category) -> None:
    cid = category.id
    db.delete(category)
    logger.info("Category deleted: id=%d (listings set to NULL)", cid)
