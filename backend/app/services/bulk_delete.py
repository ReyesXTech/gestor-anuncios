# -*- coding: utf-8 -*-
"""
Eliminación masiva de anuncios por categoría o proveedor.

Reglas:
- Se borran los listings, sus imágenes (BD + disco), variantes y
  comisiones por moneda.
- Las ventas (sale) NO se borran: quedan huérfanas (listing_id=NULL).
- Nunca se borra sin confirmación explícita por parte del router.
"""
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Listing
from app.services.images import delete_relative
from app.utils.logger import logger


@dataclass
class BulkDeletePreview:
    affected_count: int
    image_count: int
    variant_count: int
    commission_rate_count: int
    listings: list[dict]           # [{id, title, identifier}, ...]
    image_paths: list[str]         # rutas relativas a borrar del disco


def _query_listings(db: Session, category_id: int | None, provider_id: int | None):
    stmt = select(Listing)
    if category_id is not None:
        stmt = stmt.where(Listing.category_id == category_id)
    if provider_id is not None:
        stmt = stmt.where(Listing.provider_id == provider_id)
    return list(db.execute(stmt).scalars().all())


def preview_bulk_delete(
    db: Session,
    category_id: int | None = None,
    provider_id: int | None = None,
) -> BulkDeletePreview:
    """Devuelve qué se borraría sin tocar nada."""
    listings = _query_listings(db, category_id, provider_id)

    image_count = 0
    variant_count = 0
    commission_rate_count = 0
    image_paths: list[str] = []
    items: list[dict] = []

    for l in listings:
        img_list = list(l.images or [])
        var_list = list(l.variants or [])
        cr_list = list(l.commission_rates or [])
        image_count += len(img_list)
        variant_count += len(var_list)
        commission_rate_count += len(cr_list)
        image_paths.extend([img.relative_path for img in img_list])
        items.append({
            "id": l.id,
            "title": l.title,
            "identifier": l.identifier,
        })

    return BulkDeletePreview(
        affected_count=len(listings),
        image_count=image_count,
        variant_count=variant_count,
        commission_rate_count=commission_rate_count,
        listings=items,
        image_paths=image_paths,
    )


def execute_bulk_delete(
    db: Session,
    category_id: int | None = None,
    provider_id: int | None = None,
) -> BulkDeletePreview:
    """
    Ejecuta el borrado:
      1. Recoge rutas de imágenes (para borrar del disco tras el commit).
      2. Borra listings en una transacción (cascadas se encargan del resto).
      3. Borra los archivos físicos del disco.
    Devuelve el preview original (con los datos que se borraron).
    """
    preview = preview_bulk_delete(db, category_id, provider_id)

    if preview.affected_count == 0:
        return preview

    listings = _query_listings(db, category_id, provider_id)
    for l in listings:
        db.delete(l)

    db.commit()
    logger.info(
        "Bulk delete: %d listings borrados (category=%s, provider=%s)",
        preview.affected_count, category_id, provider_id,
    )

    # Borrar archivos del disco. Tolerante a fallos.
    files_deleted = 0
    for rel in preview.image_paths:
        try:
            delete_relative(rel)
            files_deleted += 1
        except Exception as e:
            logger.warning("No se pudo borrar archivo %s: %s", rel, e)

    logger.info(
        "Bulk delete: %d/%d archivos borrados del disco",
        files_deleted, len(preview.image_paths),
    )

    return preview
