"""Listing CRUD with image reconciliation and native profit calculation.

Transaction boundary:
- Services never commit. They add/flush/query, and the router commits.
- On DB failure inside create/update, files written to disk are cleaned up.

Image ordering convention for updates:
- `order_tokens` is an ordered list of strings.
- A token of "new:N" refers to `new_images[N]` (0-based).
- Any other token is parsed as an existing image ID belonging to this listing.
- Any existing image NOT referenced by a token is deleted (disk + DB).
- Any new file NOT referenced by a token is discarded (disk only).
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import and_, asc, case, desc, func, literal, or_, select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.enums import CommissionType, Currency, PaymentMethod, PlantaType
from app.models import (
    Category, ExchangeRate, Image, Listing, Provider,
    ListingCommissionRate, ListingVariant,
)
from app.models.listing import CurrencyEnum
from app.schemas.listing_commission_rate import CommissionRateOut
from app.schemas.listing_variant import ListingVariantOut
from app.schemas.listing import (
    CategoryBrief,
    ImageOut,
    ListingDetailOut,
    ListingOut,
    ProviderBrief,
)
from app.services.conversion import convert
from app.services.images import delete_file, delete_relative, process_uploads
from app.services.profit import calculate_native_profit
from app.tenant.context import current_tenant_id
from app.utils.logger import logger


def _relative_upload(path: Path) -> str:
    """Store paths as `uploads/<tenant>/listing_<id>/<file>`."""
    return f"uploads/{path.relative_to(settings.upload_path).as_posix()}"


# ======================================================================
# Input shape
# ======================================================================
@dataclass
class ListingData:
    """Plain input shape for create/update, decoupled from Pydantic schemas."""

    title: str
    description: str | None
    price: Decimal
    price_currency: Currency
    contact_phone: str | None
    provider_id: int | None
    category_id: int | None
    commission_type: CommissionType | None
    commission_value: Decimal | None
    commission_currency: Currency | None
    retail_price: Decimal | None
    payment_methods: list[PaymentMethod]
    has_messaging: bool
    messaging_included: bool
    messaging_list: str | None
    # Fase 1
    internal_notes: str | None = None
    identifier: str | None = None
    is_active: bool = True
    price_is_fixed: bool = False
    min_order_quantity: int | None = None
    min_order_unit: str | None = None
    pack_size: int | None = None
    commission_value_min: Decimal | None = None
    commission_value_max: Decimal | None = None
    commission_requires_min_qty: bool = False
    extra_phones: list[str] = field(default_factory=list)
    ubicacion: str | None = None
    planta: PlantaType | None = None
    num_cuartos: int | None = None
    commission_rates: list = field(default_factory=list)
    images_send_to_facebook: dict = field(default_factory=dict)
    variants: list = field(default_factory=list)


# ======================================================================
# Internal helpers
# ======================================================================
def _validate_provider(db: Session, provider_id: int | None) -> None:
    if provider_id is None:
        return
    if db.get(Provider, provider_id) is None:
        raise ValueError(f"Provider {provider_id} not found")


def _validate_category(db: Session, category_id: int | None) -> None:
    if category_id is None:
        return
    if db.get(Category, category_id) is None:
        raise ValueError(f"Category {category_id} not found")


def _apply_data(listing: Listing, data: ListingData) -> None:
    """Copy ListingData fields onto a Listing, honoring the messaging rules."""
    listing.title = data.title
    listing.description = data.description
    listing.price = data.price
    listing.price_currency = data.price_currency
    listing.contact_phone = data.contact_phone
    listing.provider_id = data.provider_id
    listing.category_id = data.category_id
    listing.commission_type = data.commission_type
    listing.commission_value = data.commission_value
    listing.commission_currency = data.commission_currency
    listing.retail_price = data.retail_price
    listing.payment_methods = list(data.payment_methods)
    listing.has_messaging = data.has_messaging

    if not data.has_messaging:
        listing.messaging_included = False
        listing.messaging_list = None
    else:
        listing.messaging_included = data.messaging_included
        listing.messaging_list = data.messaging_list

    listing.native_profit = calculate_native_profit(
        data.price, data.commission_type, data.commission_value,
        data.commission_value_min, data.commission_value_max,
    )

    # Fase 1
    listing.internal_notes = data.internal_notes
    listing.identifier = data.identifier
    listing.is_active = data.is_active
    listing.price_is_fixed = data.price_is_fixed
    listing.min_order_quantity = data.min_order_quantity
    listing.min_order_unit = data.min_order_unit
    listing.pack_size = data.pack_size
    listing.commission_value_min = data.commission_value_min
    listing.commission_value_max = data.commission_value_max
    listing.commission_requires_min_qty = data.commission_requires_min_qty
    listing.extra_phones = list(data.extra_phones)
    listing.ubicacion = data.ubicacion
    listing.planta = data.planta
    listing.num_cuartos = data.num_cuartos


# ======================================================================
# CRUD
# ======================================================================
def _sync_commission_rates(db: Session, listing: Listing, rates_in: list) -> None:
    """Reemplaza las commission_rates del listing con las del payload."""
    for r in list(listing.commission_rates):
        db.delete(r)
    db.flush()
    for spec in rates_in or []:
        db.add(ListingCommissionRate(
            listing_id=listing.id,
            currency=spec.currency,
            commission_type=spec.commission_type,
            commission_value=spec.commission_value,
        ))


def _sync_variants(db: Session, listing: Listing, variants_in: list) -> None:
    """Reemplaza las variantes del listing con las del payload."""
    for v in list(listing.variants):
        db.delete(v)
    db.flush()
    for i, spec in enumerate(variants_in or []):
        db.add(ListingVariant(
            listing_id=listing.id,
            name=spec.name,
            price=spec.price,
            currency=spec.currency,
            stock=spec.stock,
            sort_order=getattr(spec, "sort_order", i),
            commission_type=getattr(spec, "commission_type", None),
            commission_value=getattr(spec, "commission_value", None),
            commission_currency=getattr(spec, "commission_currency", None),
        ))


def create_listing(
    db: Session,
    data: ListingData,
    images: list[UploadFile],
) -> Listing:
    """Create a listing and its images. Raises ValueError on invalid input."""
    n = len(images)
    if n > settings.max_imgs:
        raise ValueError(
            f"Listing must have at most {settings.max_imgs} images (got {n})"
        )

    _validate_provider(db, data.provider_id)
    _validate_category(db, data.category_id)

    listing = Listing()
    _apply_data(listing, data)
    db.add(listing)
    db.flush()  # ← ahora ya tiene ID

    paths = process_uploads(images, listing_id=listing.id)

    try:
        _sync_commission_rates(db, listing, data.commission_rates)
        _sync_variants(db, listing, data.variants)

        for i, path in enumerate(paths):
            rel = _relative_upload(path)
            img = Image(
                listing_id=listing.id,
                relative_path=rel,
                sort_order=i,
                send_to_facebook=True,
            )
            db.add(img)
        db.flush()

        logger.info(
            "Listing created: id=%d title=%r images=%d",
            listing.id,
            listing.title,
            len(paths),
        )
        return listing
    except Exception:
        for p in paths:
            delete_file(p)
        raise


def update_listing(
    db: Session,
    listing: Listing,
    data: ListingData,
    order_tokens: list[str],
    new_images: list[UploadFile],
) -> Listing:
    """Update fields and reconcile images atomically."""
    _validate_provider(db, data.provider_id)
    _validate_category(db, data.category_id)

    existing = {img.id: img for img in listing.images}
    referenced_existing: set[int] = set()
    new_indices_used: set[int] = set()
    plan: list[tuple[str, int]] = []

    for token in order_tokens:
        if token.startswith("new:"):
            try:
                idx = int(token[4:])
            except ValueError:
                raise ValueError(f"Invalid token: {token!r}")
            if idx < 0 or idx >= len(new_images):
                raise ValueError(f"Token {token!r} has no matching uploaded file")
            new_indices_used.add(idx)
            plan.append(("new", idx))
        else:
            try:
                img_id = int(token)
            except ValueError:
                raise ValueError(f"Invalid token: {token!r}")
            if img_id not in existing:
                raise ValueError(f"Image {img_id} does not belong to this listing")
            if img_id in referenced_existing:
                raise ValueError(f"Image {img_id} referenced more than once")
            referenced_existing.add(img_id)
            plan.append(("existing", img_id))

    total = len(plan)
    if total > settings.max_imgs:
        raise ValueError(
            f"Listing must have at most {settings.max_imgs} images (got {total})"
        )

    for img in list(listing.images):
        if img.id not in referenced_existing:
            delete_relative(img.relative_path)
            db.delete(img)

    new_paths = process_uploads(new_images, listing_id=listing.id) if new_images else []
    new_rows: dict[int, Image] = {}
    try:
        for idx, path in enumerate(new_paths):
            if idx in new_indices_used:
                rel = _relative_upload(path)
                row = Image(
                    listing_id=listing.id,
                    relative_path=rel,
                    sort_order=0,
                )
                db.add(row)
                new_rows[idx] = row
            else:
                delete_file(path)
    except Exception:
        for p in new_paths:
            delete_file(p)
        raise

    _apply_data(listing, data)

    # Aplicar flags send_to_facebook a las imágenes existentes
    if data.images_send_to_facebook:
        for img in listing.images:
            if img.id in data.images_send_to_facebook:
                img.send_to_facebook = data.images_send_to_facebook[img.id]

    db.flush()
    _sync_commission_rates(db, listing, data.commission_rates)
    _sync_variants(db, listing, data.variants)

    for position, (kind, value) in enumerate(plan):
        if kind == "existing":
            existing[value].sort_order = position
        else:
            new_rows[value].sort_order = position

    logger.info(
        "Listing updated: id=%d images=%d (new=%d, kept=%d)",
        listing.id,
        total,
        len(new_rows),
        len(referenced_existing),
    )
    return listing


def delete_listing(db: Session, listing: Listing) -> None:
    """Delete a listing: files first, then DB. Caller commits."""
    listing_id = listing.id
    for img in list(listing.images):
        delete_relative(img.relative_path)
    db.delete(listing)
    logger.info("Listing deleted: id=%d", listing_id)


# ======================================================================
# Filters / ordering
# ======================================================================
@dataclass
class ListingFilters:
    """All filter/order parameters accepted by GET /api/listings."""

    q: str | None = None
    base_currency: Currency = Currency.USD
    price_op: str | None = None
    price_val: Decimal | None = None
    profit_op: str | None = None
    profit_val: Decimal | None = None
    provider_ids: list[int] | None = None
    include_orphans: bool = False
    category_ids: list[int] | None = None
    include_uncategorized: bool = False
    payment_methods: list[PaymentMethod] | None = None
    currency: Currency | None = None
    ubicacion: str | None = None
    plantas: list[PlantaType] | None = None
    cuartos_min: int | None = None
    cuartos_max: int | None = None
    order: str = "default"
    only_publishable: bool = False
    is_active: bool | None = None
    limit: int | None = None
    offset: int = 0


def _sql_convert(amount_col, currency_col, base_currency: Currency, src, dst):
    """SQL expression converting `amount_col` to `base_currency`."""
    base = base_currency.value
    return case(
        (currency_col == literal(base, type_=CurrencyEnum), amount_col),
        else_=amount_col * src.c.cup_per_unit / dst.c.cup_per_unit,
    )


def list_listings(db: Session, f: ListingFilters) -> list[Listing]:
    """Return listings matching the filters, ordered.

    The conversion for filters/order uses the current rates in the DB.
    Rows whose rate is missing still appear (their base price/profit is None).
    """
    src = ExchangeRate.__table__.alias("rate_src")
    dst = ExchangeRate.__table__.alias("rate_dst")

    base_price_expr = _sql_convert(
        Listing.price, Listing.price_currency, f.base_currency, src, dst
    )
    base_profit_expr = _sql_convert(
        Listing.native_profit, Listing.commission_currency, f.base_currency, src, dst
    )

    tenant_id = current_tenant_id()
    stmt = (
        select(Listing)
        .options(
            joinedload(Listing.category).joinedload(Category.facebook_page),
        )
        .outerjoin(
            src,
            and_(
                src.c.currency == Listing.price_currency,
                src.c.tenant_id == tenant_id,
            ),
        )
        .outerjoin(
            dst,
            and_(
                dst.c.currency == literal(
                    f.base_currency.value, type_=CurrencyEnum
                ),
                dst.c.tenant_id == tenant_id,
            ),
        )
    )

    if f.q:
        like = f"%{f.q}%"
        stmt = stmt.where(
            or_(
                func.public.immutable_unaccent(func.lower(Listing.title)).ilike(like),
                func.public.immutable_unaccent(
                    func.lower(Listing.description)
                ).ilike(like),
                # Búsqueda por identificador (CASA #245, NH011, etc.)
                # No usa unaccent porque son códigos ASCII.
                func.lower(func.coalesce(Listing.identifier, "")).ilike(like),
            )
        )

    if f.price_op and f.price_val is not None:
        if f.price_op == "gt":
            stmt = stmt.where(base_price_expr > f.price_val)
        elif f.price_op == "eq":
            stmt = stmt.where(base_price_expr == f.price_val)
        elif f.price_op == "lt":
            stmt = stmt.where(base_price_expr < f.price_val)

    if f.profit_op and f.profit_val is not None:
        if f.profit_op == "gt":
            stmt = stmt.where(base_profit_expr > f.profit_val)
        elif f.profit_op == "eq":
            stmt = stmt.where(base_profit_expr == f.profit_val)
        elif f.profit_op == "lt":
            stmt = stmt.where(base_profit_expr < f.profit_val)

    if f.provider_ids is not None or f.include_orphans:
        conds = []
        if f.provider_ids:
            conds.append(Listing.provider_id.in_(f.provider_ids))
        if f.include_orphans:
            conds.append(Listing.provider_id.is_(None))
        if conds:
            stmt = stmt.where(or_(*conds))

    if f.is_active is not None:
        stmt = stmt.where(Listing.is_active.is_(f.is_active))

    if f.only_publishable:
        stmt = stmt.where(Listing.is_active.is_(True))
        stmt = stmt.where(
            and_(
                Listing.title.isnot(None),
                func.trim(Listing.title) != "",
                Listing.description.isnot(None),
                func.trim(Listing.description) != "",
                Listing.price > 0,
            )
        )

    if f.category_ids is not None or f.include_uncategorized:
        conds = []
        if f.category_ids:
            conds.append(Listing.category_id.in_(f.category_ids))
        if f.include_uncategorized:
            conds.append(Listing.category_id.is_(None))
        if conds:
            stmt = stmt.where(or_(*conds))

    if f.payment_methods:
        stmt = stmt.where(Listing.payment_methods.overlap(f.payment_methods))

    if f.currency is not None:
        stmt = stmt.where(Listing.price_currency == f.currency)

    if f.ubicacion:
        like = f"%{f.ubicacion}%"
        stmt = stmt.where(
            func.public.immutable_unaccent(
                func.lower(func.coalesce(Listing.ubicacion, ""))
            ).ilike(like)
        )

    if f.plantas:
        stmt = stmt.where(Listing.planta.in_(f.plantas))

    if f.cuartos_min is not None:
        stmt = stmt.where(Listing.num_cuartos >= f.cuartos_min)

    if f.cuartos_max is not None:
        stmt = stmt.where(Listing.num_cuartos <= f.cuartos_max)

    if f.order == "price_asc":
        stmt = stmt.order_by(base_price_expr.asc().nulls_last())
    elif f.order == "price_desc":
        stmt = stmt.order_by(base_price_expr.desc().nulls_last())
    elif f.order == "profit_asc":
        stmt = stmt.order_by(base_profit_expr.asc().nulls_last())
    elif f.order == "profit_desc":
        stmt = stmt.order_by(base_profit_expr.desc().nulls_last())
    else:
        stmt = stmt.order_by(
            Listing.provider_id.is_(None).asc(),
            Listing.provider_id.asc().nulls_last(),
            Listing.created_at.desc(),
        )

    if f.limit is not None:
        stmt = stmt.limit(f.limit)
    if f.offset:
        stmt = stmt.offset(f.offset)

    return list(db.execute(stmt).scalars().all())


# ======================================================================
# Serialization
# ======================================================================
def _commission_text(listing: Listing) -> str | None:
    if listing.commission_type is None or listing.commission_value is None:
        return None
    v = listing.commission_value
    if listing.commission_type == CommissionType.percentage:
        return f"{v:g} %"
    cur = listing.commission_currency.value if listing.commission_currency else ""
    return f"{v:g} {cur}".strip()


def _effective_messaging(listing: Listing) -> tuple[str | None, str | None]:
    """Return (effective_messaging, source): 'listing' | 'provider' | None."""
    if not listing.has_messaging:
        return None, None
    if listing.messaging_list:
        return listing.messaging_list, "listing"
    if listing.provider and listing.provider.messaging_list:
        return listing.provider.messaging_list, "provider"
    return None, None


def serialize_listing(
    listing: Listing,
    base: Currency,
    rates: dict[Currency, Decimal | None],
    *,
    detail: bool = False,
    sales_agg: dict | None = None,
) -> ListingOut | ListingDetailOut:
    """Convert a Listing ORM object into a Listing[Detail]Out."""
    effective_messaging, messaging_source = _effective_messaging(listing)

    base_price: Decimal | None = None
    missing_rate_for: Currency | None = None

    if listing.price_currency == base:
        base_price = listing.price
    else:
        base_price = convert(listing.price, listing.price_currency, base, rates)
        if base_price is None:
            if rates.get(listing.price_currency) is None:
                missing_rate_for = listing.price_currency
            elif rates.get(base) is None:
                missing_rate_for = base

    base_profit: Decimal | None = None
    if (
        listing.native_profit is not None
        and listing.commission_currency is not None
    ):
        if listing.commission_currency == base:
            base_profit = listing.native_profit
        else:
            base_profit = convert(
                listing.native_profit, listing.commission_currency, base, rates
            )
            if base_profit is None and missing_rate_for is None:
                if rates.get(listing.commission_currency) is None:
                    missing_rate_for = listing.commission_currency
                elif rates.get(base) is None:
                    missing_rate_for = base

    images = [
        ImageOut(
            id=img.id,
            url=f"/{img.relative_path}",
            relative_path=img.relative_path,
            sort_order=img.sort_order,
            send_to_facebook=img.send_to_facebook,
        )
        for img in sorted(listing.images, key=lambda i: i.sort_order)
    ]

    provider_brief: ProviderBrief | None = None
    if listing.provider is not None:
        provider_brief = ProviderBrief(
            id=listing.provider.id,
            name=listing.provider.name,
            business_name=listing.provider.business_name,
            phone=listing.provider.phone,
        )

    category_brief: CategoryBrief | None = None
    if listing.category is not None:
        category_brief = CategoryBrief(
            id=listing.category.id,
            name=listing.category.name,
            slug=listing.category.slug,
            color=listing.category.color,
            facebook_page=listing.category.facebook_page,
        )

    # --- Focused equivalents (CUP <-> USD) with effective provider rates ---
    equivalent_to_cup: Decimal | None = None
    equivalent_to_usd: Decimal | None = None
    used_provider_rates = False

    # Detect if the provider is using any overrides (so the UI can flag it)
    if listing.provider is not None:
        if (
            listing.provider.cup_per_usd_override is not None
            or listing.provider.cup_per_mlc_override is not None
            or listing.provider.cup_per_eur_override is not None
        ):
            used_provider_rates = True

    if listing.price_currency != Currency.CUP:
        equivalent_to_cup = convert(
            listing.price, listing.price_currency, Currency.CUP, rates
        )
    if listing.price_currency != Currency.USD:
        equivalent_to_usd = convert(
            listing.price, listing.price_currency, Currency.USD, rates
        )

    # --- Sales aggregates ---
    sales_count = 0
    sales_quantity_total = 0
    sales_pending_count = 0
    sales_commission = []
    sales_pending_commission = []

    if sales_agg:
        from app.schemas.listing import SalesCommission  # noqa: WPS433
        sales_count = sales_agg.get("sales_count", 0)
        sales_quantity_total = sales_agg.get("quantity", 0)
        sales_pending_count = sales_agg.get("pending_count", 0)
        sales_commission = [
            SalesCommission(
                currency=Currency(c["currency"]),
                total=Decimal(c["total"]),
            )
            for c in sales_agg.get("commission_by_currency", [])
        ]
        sales_pending_commission = [
            SalesCommission(
                currency=Currency(c["currency"]),
                total=Decimal(c["total"]),
            )
            for c in sales_agg.get("pending_by_currency", [])
        ]

    common = dict(
        id=listing.id,
        title=listing.title,
        price=listing.price,
        price_currency=listing.price_currency,
        contact_phone=listing.contact_phone,
        commission_type=listing.commission_type,
        commission_value=listing.commission_value,
        commission_currency=listing.commission_currency,
        commission_text=_commission_text(listing),
        native_profit=listing.native_profit,
        retail_price=listing.retail_price,
        retail_profit_per_unit=(
            (listing.retail_price - listing.price).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if listing.retail_price is not None
            else None
        ),
        payment_methods=list(listing.payment_methods),
        has_messaging=listing.has_messaging,
        messaging_included=listing.messaging_included,
        messaging_list=listing.messaging_list,
        effective_messaging=effective_messaging,
        messaging_source=messaging_source,
        created_at=listing.created_at,
        images=images,
        provider=provider_brief,
        category=category_brief,
        orphan=listing.provider_id is None,
        base_currency=base,
        base_price=base_price,
        base_profit=base_profit,
        missing_rate_for=missing_rate_for,
        sales_count=sales_count,
        sales_quantity_total=sales_quantity_total,
        sales_pending_count=sales_pending_count,
        sales_commission=sales_commission,
        sales_pending_commission=sales_pending_commission,
        equivalent_to_cup=equivalent_to_cup,
        equivalent_to_usd=equivalent_to_usd,
        used_provider_rates=used_provider_rates,
        # Fase 1
        updated_at=listing.updated_at,
        internal_notes=listing.internal_notes,
        identifier=listing.identifier,
        is_active=listing.is_active,
        price_is_fixed=listing.price_is_fixed,
        min_order_quantity=listing.min_order_quantity,
        min_order_unit=listing.min_order_unit,
        pack_size=listing.pack_size,
        commission_value_min=listing.commission_value_min,
        commission_value_max=listing.commission_value_max,
        commission_requires_min_qty=listing.commission_requires_min_qty,
        extra_phones=list(listing.extra_phones or []),
        ubicacion=listing.ubicacion,
        planta=listing.planta,
        num_cuartos=listing.num_cuartos,
        commission_rates=[
            CommissionRateOut(
                id=r.id, listing_id=r.listing_id,
                currency=r.currency,
                commission_type=r.commission_type,
                commission_value=r.commission_value,
            )
            for r in sorted(listing.commission_rates, key=lambda x: x.currency.value)
        ],
        variants=[
            ListingVariantOut(
                id=v.id, listing_id=v.listing_id,
                name=v.name, price=v.price, currency=v.currency,
                stock=v.stock, sort_order=v.sort_order,
            )
            for v in sorted(listing.variants, key=lambda x: x.sort_order)
        ],
    )

    if detail:
        return ListingDetailOut(
            **common,
            description=listing.description,
            provider_notes=listing.provider.notes if listing.provider else None,
            provider_business_hours=(
                listing.provider.business_hours if listing.provider else None
            ),
        )
    return ListingOut(**common)
