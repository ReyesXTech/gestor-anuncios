"""Listing CRUD endpoints."""

import json
from decimal import Decimal

from sqlalchemy import select, or_
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
import subprocess
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import Currency, PaymentMethod, PlantaType
from app.models import Listing
from app.schemas import ListingDetailOut, ListingIn, ListingOut
from app.schemas.publishable import (
    PublishableListResponse,
    PublishableListing,
    SkippedItem,
)
from app.services.publication import (
    is_publishable,
    serialize_publishable,
)
from app.services.exchange_rates import (
    get_base_currency,
    get_effective_rates,
    get_rates,
    load_effective_rates_for_providers,
)
from app.services.facebook_pages import get_default_page, resolve_publish_target
from app.services.images import ImageValidationError
from app.services.sales import get_listing_sales_aggregates
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import joinedload
from app.models import Provider, Category, Image, ListingVariant, ListingCommissionRate

from app.services.listings import (
    ListingData,
    ListingFilters,
    create_listing,
    delete_listing,
    list_listings,
    serialize_listing,
    update_listing,
)


router = APIRouter(prefix="/api/listings", tags=["listings"])


def _to_data(payload: ListingIn) -> ListingData:
    return ListingData(
        title=payload.title,
        description=payload.description,
        price=payload.price,
        price_currency=payload.price_currency,
        contact_phone=payload.contact_phone,
        provider_id=payload.provider_id,
        category_id=payload.category_id,
        commission_type=payload.commission_type,
        commission_value=payload.commission_value,
        commission_currency=payload.commission_currency,
        retail_price=payload.retail_price,
        payment_methods=payload.payment_methods,
        has_messaging=payload.has_messaging,
        messaging_included=payload.messaging_included,
        messaging_list=payload.messaging_list,
        internal_notes=payload.internal_notes,
        identifier=payload.identifier,
        is_active=payload.is_active,
        price_is_fixed=payload.price_is_fixed,
        min_order_quantity=payload.min_order_quantity,
        min_order_unit=payload.min_order_unit,
        pack_size=payload.pack_size,
        commission_value_min=payload.commission_value_min,
        commission_value_max=payload.commission_value_max,
        commission_requires_min_qty=payload.commission_requires_min_qty,
        extra_phones=payload.extra_phones,
        ubicacion=payload.ubicacion,
        planta=payload.planta,
        num_cuartos=payload.num_cuartos,
        commission_rates=payload.commission_rates,
        variants=payload.variants,
        images_send_to_facebook=payload.images_send_to_facebook,
    )


def _get_or_404(db: Session, listing_id: int) -> Listing:
    listing = db.get(Listing, listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing


@router.get("", response_model=list[ListingOut])
def list_endpoint(
    q: str | None = None,
    base: Currency | None = None,
    price_op: str | None = Query(None, pattern="^(gt|eq|lt)$"),
    price_val: Decimal | None = None,
    profit_op: str | None = Query(None, pattern="^(gt|eq|lt)$"),
    profit_val: Decimal | None = None,
    providers: str | None = None,
    categories: str | None = None,
    payment_methods: str | None = None,
    currency: Currency | None = None,
    is_active: bool | None = None,
    ubicacion: str | None = None,
    plantas: str | None = None,
    cuartos_min: int | None = Query(None, ge=0),
    cuartos_max: int | None = Query(None, ge=0),
    order: str = Query(
        "default",
        pattern="^(default|price_asc|price_desc|profit_asc|profit_desc)$",
    ),
    limit: int | None = Query(None, ge=1),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    resolved_base = base or get_base_currency(db)

    provider_ids: list[int] | None = None
    include_orphans = False
    if providers:
        provider_ids = []
        for tok in providers.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if tok == "orphan":
                include_orphans = True
            else:
                try:
                    provider_ids.append(int(tok))
                except ValueError:
                    raise HTTPException(400, f"Invalid provider id: {tok}")

    category_ids: list[int] | None = None
    include_uncategorized = False
    if categories:
        category_ids = []
        for tok in categories.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if tok == "uncategorized":
                include_uncategorized = True
            else:
                try:
                    category_ids.append(int(tok))
                except ValueError:
                    raise HTTPException(400, f"Invalid category id: {tok}")

    pms: list[PaymentMethod] | None = None
    if payment_methods:
        try:
            pms = [
                PaymentMethod(t.strip())
                for t in payment_methods.split(",")
                if t.strip()
            ]
        except ValueError as e:
            raise HTTPException(400, f"Invalid payment method: {e}")

    plantas_list: list[PlantaType] | None = None
    if plantas:
        try:
            plantas_list = [
                PlantaType(t.strip()) for t in plantas.split(",") if t.strip()
            ]
        except ValueError as e:
            raise HTTPException(400, f"Invalid planta: {e}")

    filters = ListingFilters(
        q=q,
        base_currency=resolved_base,
        price_op=price_op,
        price_val=price_val,
        profit_op=profit_op,
        profit_val=profit_val,
        provider_ids=provider_ids,
        include_orphans=include_orphans,
        category_ids=category_ids,
        include_uncategorized=include_uncategorized,
        payment_methods=pms,
        currency=currency,
        is_active=is_active,
        ubicacion=ubicacion,
        plantas=plantas_list,
        cuartos_min=cuartos_min,
        cuartos_max=cuartos_max,
        order=order,
        limit=limit,
        offset=offset,
    )

    listings = list_listings(db, filters)

    # Batch-load effective rates per provider
    provider_ids = {l.provider_id for l in listings if l.provider_id is not None}
    rates_by_provider = load_effective_rates_for_providers(db, provider_ids)

    # Batch-load sales aggregates
    listing_ids = [l.id for l in listings]
    sales_aggs = get_listing_sales_aggregates(db, listing_ids)

    def _rates_for(listing):
        return rates_by_provider.get(listing.provider_id) or rates_by_provider[None]

    return [
        serialize_listing(
            item,
            resolved_base,
            _rates_for(item),
            detail=False,
            sales_agg=sales_aggs.get(item.id),
        )
        for item in listings
    ]


@router.get("/publishable", response_model=PublishableListResponse)
def publishable_list_endpoint(
    q: str | None = None,
    categories: str | None = None,
    providers: str | None = None,
    currency: Currency | None = None,
    order: str = Query(
        "created_desc",
        pattern="^(created_desc|created_asc|price_asc|price_desc)$",
    ),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    require_page: bool = False,
    db: Session = Depends(get_db),
):
    """Paginated list of publishable listings.

    Only includes listings with: title, description, price > 0.
    With `require_page=true`, listings without a Facebook destination are
    counted as skipped with reason "Sin página configurada".
    Invalid listings are counted in `skipped_count` and previewed in
    `skipped_preview`. They do NOT count towards `total` or pagination.
    """
    resolved_base = get_base_currency(db)
    default_page = get_default_page(db)

    # --- Parse filters ---
    provider_ids: list[int] | None = None
    include_orphans = False
    if providers:
        provider_ids = []
        for tok in providers.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if tok == "orphan":
                include_orphans = True
            else:
                try:
                    provider_ids.append(int(tok))
                except ValueError:
                    raise HTTPException(400, f"Invalid provider id: {tok}")

    category_ids: list[int] | None = None
    include_uncategorized = False
    if categories:
        category_ids = []
        for tok in categories.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if tok == "uncategorized":
                include_uncategorized = True
            else:
                try:
                    category_ids.append(int(tok))
                except ValueError:
                    raise HTTPException(400, f"Invalid category id: {tok}")

    # --- Build filter for publishable ---
    order_map = {
        "created_desc": "default",
        "created_asc": "default",
        "price_asc": "price_asc",
        "price_desc": "price_desc",
    }

    filters = ListingFilters(
        q=q,
        base_currency=resolved_base,
        provider_ids=provider_ids,
        include_orphans=include_orphans,
        category_ids=category_ids,
        include_uncategorized=include_uncategorized,
        currency=currency,
        order=order_map.get(order, "default"),
        only_publishable=True,
        limit=None,
        offset=0,
    )
    all_publishable = list_listings(db, filters)

    # For created_asc we need to reverse the default order
    if order == "created_asc":
        all_publishable = list(reversed(all_publishable))

    # With require_page, a listing without destination is not publishable
    # for a browser-driven publisher (but stays visible to generic clients).
    page_skipped: list[Listing] = []
    if require_page:
        with_page = []
        for listing in all_publishable:
            if resolve_publish_target(listing, default_page) is not None:
                with_page.append(listing)
            else:
                page_skipped.append(listing)
        all_publishable = with_page

    total = len(all_publishable)
    paginated = all_publishable[offset : offset + limit]
    has_more = offset + limit < total

    # --- Count skipped (whole filtered dataset) ---
    # We need to know total invalid listings under the same base filters,
    # so we count listings WITHOUT the only_publishable flag and then subtract.
    broad_filters = ListingFilters(
        q=q,
        base_currency=resolved_base,
        provider_ids=provider_ids,
        include_orphans=include_orphans,
        category_ids=category_ids,
        include_uncategorized=include_uncategorized,
        currency=currency,
        order="default",
        only_publishable=False,
        limit=None,
        offset=0,
    )
    broad_listings = list_listings(db, broad_filters)
    invalid_listings = [l for l in broad_listings if not is_publishable(l)[0]]

    skipped_preview: list[SkippedItem] = []
    for lst in invalid_listings[:20]:
        _ok, reason = is_publishable(lst)
        skipped_preview.append(
            SkippedItem(id=lst.id, title=lst.title or "", reason=reason or "Desconocido")
        )
    for lst in page_skipped[:20]:
        skipped_preview.append(
            SkippedItem(
                id=lst.id,
                title=lst.title or "",
                reason="Sin página configurada",
            )
        )
    skipped_preview = skipped_preview[:20]

    # --- Serialize ---
    items = [serialize_publishable(lst, default_page) for lst in paginated]

    return PublishableListResponse(
        total=total,
        limit=limit,
        offset=offset,
        has_more=has_more,
        listings=items,
        skipped_count=len(invalid_listings) + len(page_skipped),
        skipped_preview=skipped_preview,
    )


@router.get("/publishable/{listing_id}", response_model=PublishableListing)
def publishable_one_endpoint(
    listing_id: int,
    require_page: bool = False,
    db: Session = Depends(get_db),
):
    """Return a single publishable listing. 404 if not found, 422 if not publishable."""
    listing = db.get(Listing, listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")

    ok, reason = is_publishable(listing)
    if not ok:
        raise HTTPException(status_code=422, detail=f"Not publishable: {reason}")

    default_page = get_default_page(db)
    if require_page and resolve_publish_target(listing, default_page) is None:
        raise HTTPException(
            status_code=422, detail="Not publishable: Sin página configurada"
        )

    return serialize_publishable(listing, default_page)


@router.get("/{listing_id}/publication-text")
def publication_text_endpoint(
    listing_id: int,
    include_phones: bool = Query(True),
    db: Session = Depends(get_db),
):
    """Texto exacto que se envía a Facebook (post-formateador).
    include_phones=false devuelve el texto sin la sección de contacto."""
    from app.services.publish_text import build_publication_text
    listing = _get_or_404(db, listing_id)
    try:
        text = build_publication_text(listing, include_phones=include_phones)
    except Exception as e:
        raise HTTPException(400, f"No se pudo generar el texto: {e}")
    return {"text": text}


# ============================================================
# Bulk delete: eliminar todos los anuncios de una categoría o proveedor
# ============================================================
class BulkDeleteIn(BaseModel):
    category_id: int | None = None
    provider_id: int | None = None
    dry_run: bool = True


@router.post("/bulk-delete")
def bulk_delete_endpoint(body: BulkDeleteIn, db: Session = Depends(get_db)):
    """
    Elimina masivamente los anuncios de una categoría o un proveedor.

    - dry_run=true  → devuelve preview sin borrar nada
    - dry_run=false → borra listings, imágenes (BD + disco), variantes y
      comisiones. Las ventas quedan huérfanas (listing_id=NULL).

    Exige exactamente UNO de category_id o provider_id.
    """
    if body.category_id is None and body.provider_id is None:
        raise HTTPException(400, "Debes especificar category_id o provider_id")
    if body.category_id is not None and body.provider_id is not None:
        raise HTTPException(400, "Solo uno de category_id o provider_id, no ambos")

    from app.services.bulk_delete import (
        execute_bulk_delete,
        preview_bulk_delete,
    )

    if body.dry_run:
        preview = preview_bulk_delete(db, body.category_id, body.provider_id)
        return {
            "dry_run": True,
            "affected_count": preview.affected_count,
            "image_count": preview.image_count,
            "variant_count": preview.variant_count,
            "commission_rate_count": preview.commission_rate_count,
            "listings": preview.listings[:30],      # cap para no saturar
            "listings_truncated": preview.affected_count > 30,
        }

    preview = execute_bulk_delete(db, body.category_id, body.provider_id)
    return {
        "dry_run": False,
        "deleted": preview.affected_count,
        "images_deleted": preview.image_count,
        "variants_deleted": preview.variant_count,
        "commission_rates_deleted": preview.commission_rate_count,
    }


@router.post("/{listing_id}/open-folder")
def open_folder_endpoint(listing_id: int, db: Session = Depends(get_db)):
    """
    Abre la carpeta de imágenes del anuncio en el Explorador de Windows.
    Solo funciona en WSL (llamando a explorer.exe).
    """
    from app.config import settings
    from app.tenant.context import current_tenant_id

    if not settings.enable_open_folder:
        raise HTTPException(
            status_code=403, detail="Abrir carpeta está deshabilitado en este entorno"
        )
    listing = _get_or_404(db, listing_id)

    tenant_id = current_tenant_id()
    folder = settings.upload_path / str(tenant_id) / f"listing_{listing_id}"
    if not folder.is_dir():
        # Legacy images live directly under uploads/listing_<id>.
        legacy = settings.upload_path / f"listing_{listing_id}"
        if legacy.is_dir():
            folder = legacy

    if not folder.is_dir():
        raise HTTPException(404, "Este anuncio no tiene carpeta de imágenes (no tiene fotos).")

    try:
        # 1. Convertir la ruta de WSL a formato Windows
        result = subprocess.run(
            ["wslpath", "-w", str(folder)],
            capture_output=True, text=True, check=True
        )
        win_path = result.stdout.strip()

        # 2. Abrir usando cmd.exe /c start (suele traerla al frente)
        subprocess.run(["cmd.exe", "/c", "start", "", win_path], check=False)
        
    except Exception as e:
        raise HTTPException(500, f"No se pudo abrir la carpeta: {e}")

    return {"ok": True, "path": str(folder)}


@router.get("/export")
def export_listings_endpoint(
    categories: str | None = None,
    providers: str | None = None,
    db: Session = Depends(get_db),
):
    """
    Exporta anuncios con TODOS sus datos.
    - Filtra por categories="1,2" y/o providers="1,2".
    - Las imágenes solo devuelven el nombre de la carpeta.
    - Si se filtra por 1 solo proveedor o categoría, se mueve a la cabecera.
    """
    stmt = select(Listing).options(
        joinedload(Listing.provider),
        joinedload(Listing.category),
        joinedload(Listing.images),
        joinedload(Listing.variants),
        joinedload(Listing.commission_rates)
    )

    # Parsear filtros
    cat_ids = []
    prov_ids = []
    include_uncat = False
    include_orphans = False

    if categories:
        for tok in categories.split(","):
            if tok == "uncategorized": include_uncat = True
            elif tok.isdigit(): cat_ids.append(int(tok))
    
    if providers:
        for tok in providers.split(","):
            if tok == "orphan": include_orphans = True
            elif tok.isdigit(): prov_ids.append(int(tok))

    # Aplicar filtros
    if cat_ids or include_uncat:
        conds = []
        if cat_ids: conds.append(Listing.category_id.in_(cat_ids))
        if include_uncat: conds.append(Listing.category_id.is_(None))
        stmt = stmt.where(or_(*conds))
        
    if prov_ids or include_orphans:
        conds = []
        if prov_ids: conds.append(Listing.provider_id.in_(prov_ids))
        if include_orphans: conds.append(Listing.provider_id.is_(None))
        stmt = stmt.where(or_(*conds))

    listings = db.execute(stmt).unique().scalars().all()

    # --- Cabecera (Solo si es 1 único proveedor o categoría) ---
    response_data = {}
    
    if len(prov_ids) == 1:
        prov_obj = db.get(Provider, prov_ids[0])
        if prov_obj:
            response_data["provider_info"] = {col.name: getattr(prov_obj, col.name) for col in prov_obj.__table__.columns}
            
    if len(cat_ids) == 1:
        cat_obj = db.get(Category, cat_ids[0])
        if cat_obj:
            response_data["category_info"] = {col.name: getattr(cat_obj, col.name) for col in cat_obj.__table__.columns}

    # --- Anuncios ---
    export_listings = []
    for l in listings:
        item = {col.name: getattr(l, col.name) for col in l.__table__.columns}
        
        # Carpeta de imágenes
        item["image_folder"] = f"listing_{l.id}" if l.images else None

        # Evitar redundancia (solo si filtramos por 1 solo)
        if len(prov_ids) != 1 and not include_orphans:
            item["provider"] = {col.name: getattr(l.provider, col.name) for col in l.provider.__table__.columns} if l.provider else None
        if len(cat_ids) != 1 and not include_uncat:
            item["category"] = {col.name: getattr(l.category, col.name) for col in l.category.__table__.columns} if l.category else None
            
        item["variants"] = [{col.name: getattr(v, col.name) for col in v.__table__.columns} for v in l.variants]
        item["commission_rates"] = [{col.name: getattr(cr, col.name) for col in cr.__table__.columns} for cr in l.commission_rates]
        
        export_listings.append(item)

    response_data["listings"] = export_listings
    return JSONResponse(content=jsonable_encoder(response_data))


@router.get("/{listing_id}", response_model=ListingDetailOut)
def get_endpoint(
    listing_id: int,
    base: Currency | None = None,
    db: Session = Depends(get_db),
):
    listing = _get_or_404(db, listing_id)
    resolved_base = base or get_base_currency(db)
    rates = get_effective_rates(db, listing.provider_id)
    sales_aggs = get_listing_sales_aggregates(db, [listing.id])
    return serialize_listing(
        listing,
        resolved_base,
        rates,
        detail=True,
        sales_agg=sales_aggs.get(listing.id),
    )


@router.post("", response_model=ListingDetailOut, status_code=201)
async def create_endpoint(
    data: str = Form(...),
    images: list[UploadFile] | None = File(default=None),
    db: Session = Depends(get_db),
):
    try:
        payload = ListingIn.model_validate_json(data)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors())

    try:
        listing = create_listing(db, _to_data(payload), images or [])
    except ImageValidationError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    db.commit()
    db.refresh(listing)
    resolved_base = get_base_currency(db)
    rates = get_effective_rates(db, listing.provider_id)
    return serialize_listing(listing, resolved_base, rates, detail=True)


@router.put("/{listing_id}", response_model=ListingDetailOut)
async def update_endpoint(
    listing_id: int,
    data: str = Form(...),
    order_tokens: str = Form("[]"),
    new_images: list[UploadFile] | None = File(default=None),
    db: Session = Depends(get_db),
):
    listing = _get_or_404(db, listing_id)

    try:
        payload = ListingIn.model_validate_json(data)
        tokens = json.loads(order_tokens)
        if not isinstance(tokens, list) or not all(
            isinstance(t, str) for t in tokens
        ):
            raise ValueError("order_tokens must be a JSON list of strings")
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors())
    except (json.JSONDecodeError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))

    files = new_images or []

    try:
        update_listing(db, listing, _to_data(payload), tokens, files)
    except ImageValidationError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    db.commit()
    db.refresh(listing)
    resolved_base = get_base_currency(db)
    rates = get_effective_rates(db, listing.provider_id)
    return serialize_listing(listing, resolved_base, rates, detail=True)


@router.delete("/{listing_id}", status_code=204)
def delete_endpoint(listing_id: int, db: Session = Depends(get_db)):
    listing = _get_or_404(db, listing_id)
    delete_listing(db, listing)
    db.commit()
    return None
