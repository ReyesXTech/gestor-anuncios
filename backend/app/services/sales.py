"""Sales service: create/update/delete sales and aggregate views.

Rules:
- Snapshots (listing title, provider name/business) freeze at creation.
- commission_type, commission_value, commission_currency are copied from
  the listing at creation and NEVER change even if the listing is edited.
- commission_total is recomputed on edit based on frozen commission config
  and current unit_price * quantity.
- For percentage commissions, the sale's price_currency MUST equal the
  frozen commission_currency (10% of what? has to be the same currency).
- ISO year/week cached on the sale for fast weekly queries.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.enums import CollectionStatus, CommissionType, Currency, PaymentMethod
from app.models import Listing, Sale
from app.schemas.sale import (
    CurrencyAmount,
    GroupedProvider,
    GroupedProduct,
    SaleOut,
    SalesSummaryOut,
    WeeklySummaryOut,
)
from app.services.conversion import convert
from app.utils.logger import logger


TWO = Decimal("0.01")


# ----------------------------------------------------------------------
# Calculations
# ----------------------------------------------------------------------
def compute_commission_total(
    unit_price: Decimal,
    quantity: int,
    commission_type: CommissionType,
    commission_value: Decimal,
) -> Decimal:
    if commission_type == CommissionType.percentage:
        raw = (unit_price * commission_value / Decimal(100)) * quantity
    else:
        raw = commission_value * quantity
    return raw.quantize(TWO, rounding=ROUND_HALF_UP)


def _iso(dt: datetime) -> tuple[int, int]:
    cal = dt.isocalendar()
    return cal.year, cal.week


def _previous_iso_week(year: int, week: int) -> tuple[int, int]:
    """Return (year, week) of the ISO week immediately before (year, week).

    Uses real ISO calendar arithmetic so years with 53 weeks are handled
    correctly (e.g. previous to 2021-W01 is 2020-W53, not 2020-W52).
    """
    monday = date.fromisocalendar(year, week, 1)
    prev_monday = monday - timedelta(days=7)
    iso = prev_monday.isocalendar()
    return iso[0], iso[1]


def _revenue(sale: Sale) -> Decimal:
    return (sale.unit_price * sale.quantity).quantize(TWO, rounding=ROUND_HALF_UP)


# ----------------------------------------------------------------------
# Input dataclasses
# ----------------------------------------------------------------------
@dataclass
class SaleCreateData:
    listing_id: int
    sale_date: datetime
    quantity: int
    unit_price: Decimal
    price_currency: Currency
    payment_method: PaymentMethod | None
    collection_status: CollectionStatus
    notes: str | None
    commission_value_chosen: Decimal | None = None
    variant_id: int | None = None


@dataclass
class SaleUpdateData:
    sale_date: datetime | None = None
    quantity: int | None = None
    unit_price: Decimal | None = None
    price_currency: Currency | None = None
    payment_method: PaymentMethod | None = None
    collection_status: CollectionStatus | None = None
    notes: str | None = None


# ----------------------------------------------------------------------
# CRUD
# ----------------------------------------------------------------------
def create_sale(db: Session, data: SaleCreateData) -> Sale:
    """Create a sale.

    Two modes:
      A) Listing HAS commission:
         - unit_price MUST equal listing.price.
         - commission is frozen from the listing.
      B) Listing has NO commission:
         - unit_price MUST be >= listing.price.
         - profit per unit is (unit_price - listing.price), stored as a
           fixed commission on the sale. The listing's price is kept as
           base_unit_price_snapshot for future edits.
    """
    listing = db.get(Listing, data.listing_id)
    if listing is None:
        raise ValueError(f"Listing {data.listing_id} not found")

    has_commission = (
        listing.commission_type is not None
        and listing.commission_value is not None
        and listing.commission_currency is not None
    )

    base_unit_price_snapshot: Decimal | None = None

    if has_commission:
        if data.unit_price != listing.price:
            raise ValueError(
                "Este anuncio tiene comisión: el precio de venta debe ser "
                f"exactamente {listing.price} {listing.price_currency.value}"
            )
        ct = listing.commission_type
        cv = listing.commission_value
        cc = listing.commission_currency

        if ct == CommissionType.percentage and data.price_currency != cc:
            raise ValueError(
                "For percentage commissions, the sale price currency must "
                "match the listing's commission currency"
            )
    else:
        if data.unit_price < listing.price:
            raise ValueError(
                "El precio de venta no puede ser menor al precio del anuncio"
            )
        ct = CommissionType.fixed
        cv = (data.unit_price - listing.price).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        cc = data.price_currency
        base_unit_price_snapshot = listing.price

    # Fase 1 — cantidad mínima
    if listing.min_order_quantity is not None:
        if data.quantity < listing.min_order_quantity:
            unit = listing.min_order_unit or "unidades"
            raise ValueError(
                f"Este anuncio requiere una compra mínima de "
                f"{listing.min_order_quantity} {unit}"
            )

    # Fase 1 — comisión condicionada a la venta mínima
    commission_applies = True
    if listing.commission_requires_min_qty and listing.min_order_quantity is not None:
        if data.quantity < listing.min_order_quantity:
            commission_applies = False

    # Fase 1 — rango de comisión (elegir valor dentro del rango)
    if (listing.commission_value_min is not None
            and listing.commission_value_max is not None):
        chosen = data.commission_value_chosen if hasattr(data, "commission_value_chosen") else None
        if chosen is None:
            raise ValueError(
                "Esta venta requiere especificar commission_value_chosen "
                f"dentro del rango {listing.commission_value_min} – "
                f"{listing.commission_value_max}"
            )
        if not (listing.commission_value_min <= chosen <= listing.commission_value_max):
            raise ValueError(
                f"La comisión elegida debe estar entre "
                f"{listing.commission_value_min} y {listing.commission_value_max}"
            )
        ct = listing.commission_type or CommissionType.fixed
        cv = chosen
        cc = listing.commission_currency or listing.price_currency
    else:
        chosen = None

    # Fase 2 — variante elegida
    variant = None
    variant_has_commission = False
    if data.variant_id is not None:
        variant = next(
            (v for v in listing.variants if v.id == data.variant_id),
            None,
        )
        if variant is None:
            raise ValueError(
                f"Variante {data.variant_id} no pertenece a este anuncio"
            )
        if variant.stock is not None and variant.stock < data.quantity:
            raise ValueError(
                f"Stock insuficiente: la variante '{variant.name}' tiene "
                f"{variant.stock} unidades disponibles"
            )
        data.unit_price = variant.price
        data.price_currency = variant.currency
        variant_has_commission = (
            variant.commission_type is not None
            and variant.commission_value is not None
            and variant.commission_currency is not None
        )

    # Fase 3 — si la variante tiene comisión propia, ella manda.
    # Ignora la comisión del listing, rangos y per-currency.
    if variant_has_commission:
        ct = variant.commission_type
        cv = variant.commission_value
        cc = variant.commission_currency
        chosen = None
    else:
        # Fase 2 — comisión por moneda (prioridad sobre comisión base)
        rate_for_currency = next(
            (r for r in listing.commission_rates if r.currency == data.price_currency),
            None,
        )
        if rate_for_currency is not None:
            ct = rate_for_currency.commission_type
            cv = rate_for_currency.commission_value
            cc = rate_for_currency.currency

    # Payment method validation
    if data.payment_method is not None:
        if data.payment_method not in (listing.payment_methods or []):
            raise ValueError(
                f"Payment method {data.payment_method.value} is not allowed "
                "for this listing"
            )

    if commission_applies:
        total = compute_commission_total(data.unit_price, data.quantity, ct, cv)
    else:
        total = Decimal("0.00")
    y, w = _iso(data.sale_date)
    provider = listing.provider

    sale = Sale(
        listing_id=listing.id,
        listing_title_snapshot=listing.title,
        base_unit_price_snapshot=base_unit_price_snapshot,
        provider_id_snapshot=provider.id if provider else None,
        provider_name_snapshot=provider.name if provider else None,
        provider_business_name_snapshot=provider.business_name if provider else None,
        sale_date=data.sale_date,
        quantity=data.quantity,
        unit_price=data.unit_price,
        price_currency=data.price_currency,
        commission_type=ct,
        commission_value=cv,
        commission_currency=cc,
        commission_total=total,
        commission_value_chosen=chosen if commission_applies else None,
        variant_id=variant.id if variant else None,
        variant_name_snapshot=variant.name if variant else None,
        payment_method=data.payment_method,
        collection_status=data.collection_status,
        notes=data.notes,
        iso_year=y,
        iso_week=w,
    )
    db.add(sale)
    db.flush()
    logger.info(
        "Sale created: id=%d listing_id=%d qty=%d total=%s %s",
        sale.id, listing.id, data.quantity, total, cc.value,
    )
    return sale



def update_sale(db: Session, sale: Sale, data: SaleUpdateData) -> Sale:
    if data.sale_date is not None:
        sale.sale_date = data.sale_date
        sale.iso_year, sale.iso_week = _iso(data.sale_date)

    if data.quantity is not None:
        sale.quantity = data.quantity

    if data.unit_price is not None:
        if sale.base_unit_price_snapshot is not None:
            # no-commission sale: price must stay >= snapshot base
            if data.unit_price < sale.base_unit_price_snapshot:
                raise ValueError(
                    "El precio de venta no puede ser menor al precio del anuncio"
                )
        else:
            # commission sale: price is frozen from the listing
            raise ValueError(
                "Las ventas con comisión no pueden cambiar el precio unitario"
            )
        sale.unit_price = data.unit_price

    if data.price_currency is not None:
        if sale.commission_type == CommissionType.percentage \
                and data.price_currency != sale.commission_currency:
            raise ValueError(
                "For percentage commissions, the sale price currency must match "
                "the commission currency"
            )
        sale.price_currency = data.price_currency

    if data.payment_method is not None:
        sale.payment_method = data.payment_method

    if data.collection_status is not None:
        sale.collection_status = data.collection_status

    if data.notes is not None:
        sale.notes = data.notes

    # Recompute commission.
    # - Markup sale (base_unit_price_snapshot set): profit is the difference
    #   between the sale price and the snapshot base.
    # - Commission sale: keep the frozen commission_value.
    if sale.base_unit_price_snapshot is not None:
        new_cv = sale.unit_price - sale.base_unit_price_snapshot
        if new_cv < 0:
            raise ValueError(
                "El precio de venta no puede ser menor al precio del anuncio"
            )
        sale.commission_value = new_cv.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    sale.commission_total = compute_commission_total(
        sale.unit_price, sale.quantity, sale.commission_type, sale.commission_value
    )
    db.flush()
    logger.info("Sale updated: id=%d total=%s", sale.id, sale.commission_total)
    return sale



def delete_sale(db: Session, sale: Sale) -> None:
    sid = sale.id
    db.delete(sale)
    logger.info("Sale deleted: id=%d", sid)


# ----------------------------------------------------------------------
# Serialization
# ----------------------------------------------------------------------
def serialize_sale(
    sale: Sale,
    base_currency: Currency,
    rates: dict[Currency, Decimal | None],
    used_provider_rates: bool = False,
) -> SaleOut:
    revenue = _revenue(sale)
    rev_cup = None
    rev_usd = None
    if sale.price_currency != Currency.CUP:
        rev_cup = convert(revenue, sale.price_currency, Currency.CUP, rates)
    if sale.price_currency != Currency.USD:
        rev_usd = convert(revenue, sale.price_currency, Currency.USD, rates)

    return SaleOut(
        id=sale.id,
        listing_id=sale.listing_id,
        listing_title_snapshot=sale.listing_title_snapshot,
        provider_id_snapshot=sale.provider_id_snapshot,
        provider_name_snapshot=sale.provider_name_snapshot,
        provider_business_name_snapshot=sale.provider_business_name_snapshot,
        sale_date=sale.sale_date,
        quantity=sale.quantity,
        unit_price=sale.unit_price,
        price_currency=sale.price_currency,
        commission_type=sale.commission_type,
        commission_value=sale.commission_value,
        commission_currency=sale.commission_currency,
        commission_total=sale.commission_total,
        payment_method=sale.payment_method,
        collection_status=sale.collection_status,
        notes=sale.notes,
        created_at=sale.created_at,
        iso_year=sale.iso_year,
        iso_week=sale.iso_week,
        variant_id=sale.variant_id,
        variant_name_snapshot=sale.variant_name_snapshot,
        revenue_total=revenue,
        revenue_equiv_cup=rev_cup,
        revenue_equiv_usd=rev_usd,
        used_provider_rates=used_provider_rates,
        base_currency=base_currency,
    )


# ----------------------------------------------------------------------
# Listing filters
# ----------------------------------------------------------------------
@dataclass
class SaleFilters:
    from_date: datetime | None = None
    to_date: datetime | None = None
    provider_ids: list[int] | None = None
    listing_id: int | None = None
    collection_status: CollectionStatus | None = None
    payment_method: PaymentMethod | None = None
    currency: Currency | None = None
    iso_year: int | None = None
    iso_week: int | None = None
    order: str = "date_desc"
    limit: int | None = None
    offset: int = 0


def list_sales(db: Session, f: SaleFilters) -> list[Sale]:
    stmt = select(Sale)

    if f.from_date is not None:
        stmt = stmt.where(Sale.sale_date >= f.from_date)
    if f.to_date is not None:
        stmt = stmt.where(Sale.sale_date <= f.to_date)
    if f.provider_ids:
        stmt = stmt.where(Sale.provider_id_snapshot.in_(f.provider_ids))
    if f.listing_id is not None:
        stmt = stmt.where(Sale.listing_id == f.listing_id)
    if f.collection_status is not None:
        stmt = stmt.where(Sale.collection_status == f.collection_status)
    if f.payment_method is not None:
        stmt = stmt.where(Sale.payment_method == f.payment_method)
    if f.currency is not None:
        stmt = stmt.where(Sale.price_currency == f.currency)
    if f.iso_year is not None:
        stmt = stmt.where(Sale.iso_year == f.iso_year)
    if f.iso_week is not None:
        stmt = stmt.where(Sale.iso_week == f.iso_week)

    order_map = {
        "date_asc": Sale.sale_date.asc(),
        "date_desc": Sale.sale_date.desc(),
        "qty_asc": Sale.quantity.asc(),
        "qty_desc": Sale.quantity.desc(),
        "unit_price_asc": Sale.unit_price.asc(),
        "unit_price_desc": Sale.unit_price.desc(),
        "commission_asc": Sale.commission_total.asc(),
        "commission_desc": Sale.commission_total.desc(),
    }
    stmt = stmt.order_by(order_map.get(f.order, Sale.sale_date.desc()))

    if f.limit is not None:
        stmt = stmt.limit(f.limit)
    if f.offset:
        stmt = stmt.offset(f.offset)

    return list(db.execute(stmt).scalars().all())


# ----------------------------------------------------------------------
# Aggregations
# ----------------------------------------------------------------------
def _grouped_amounts(db: Session, filters: SaleFilters, amount_col, currency_col):
    stmt = select(
        currency_col,
        func.sum(amount_col).label("total"),
        func.count(Sale.id).label("count"),
    )
    stmt = _apply_filters(stmt, filters)
    stmt = stmt.group_by(currency_col)
    rows = db.execute(stmt).all()
    return [
        CurrencyAmount(
            currency=cur,
            total=Decimal(str(total or 0)).quantize(TWO),
            count=cnt,
        )
        for cur, total, cnt in rows
        if cur is not None
    ]


def _apply_filters(stmt, f: SaleFilters):
    if f.from_date is not None:
        stmt = stmt.where(Sale.sale_date >= f.from_date)
    if f.to_date is not None:
        stmt = stmt.where(Sale.sale_date <= f.to_date)
    if f.provider_ids:
        stmt = stmt.where(Sale.provider_id_snapshot.in_(f.provider_ids))
    if f.listing_id is not None:
        stmt = stmt.where(Sale.listing_id == f.listing_id)
    if f.collection_status is not None:
        stmt = stmt.where(Sale.collection_status == f.collection_status)
    if f.payment_method is not None:
        stmt = stmt.where(Sale.payment_method == f.payment_method)
    if f.currency is not None:
        stmt = stmt.where(Sale.price_currency == f.currency)
    if f.iso_year is not None:
        stmt = stmt.where(Sale.iso_year == f.iso_year)
    if f.iso_week is not None:
        stmt = stmt.where(Sale.iso_week == f.iso_week)
    return stmt


def sales_summary(db: Session, filters: SaleFilters) -> SalesSummaryOut:
    total_count = db.scalar(
        _apply_filters(select(func.count(Sale.id)), filters)
    ) or 0
    total_quantity = db.scalar(
        _apply_filters(select(func.coalesce(func.sum(Sale.quantity), 0)), filters)
    ) or 0

    revenue_by_currency = _grouped_amounts(
        db, filters,
        amount_col=Sale.unit_price * Sale.quantity,
        currency_col=Sale.price_currency,
    )
    commission_by_currency = _grouped_amounts(
        db, filters,
        amount_col=Sale.commission_total,
        currency_col=Sale.commission_currency,
    )

    pending_filters = _clone(filters, collection_status=CollectionStatus.pending)
    pending_by_currency = _grouped_amounts(
        db, pending_filters,
        amount_col=Sale.commission_total,
        currency_col=Sale.commission_currency,
    )
    collected_filters = _clone(filters, collection_status=CollectionStatus.collected)
    collected_by_currency = _grouped_amounts(
        db, collected_filters,
        amount_col=Sale.commission_total,
        currency_col=Sale.commission_currency,
    )

    # --- Top products by quantity ---
    stmt = select(
        Sale.listing_id,
        Sale.listing_title_snapshot,
        func.sum(Sale.quantity).label("qty"),
    )
    stmt = _apply_filters(stmt, filters)
    stmt = stmt.group_by(Sale.listing_id, Sale.listing_title_snapshot)
    stmt = stmt.order_by(func.sum(Sale.quantity).desc())
    stmt = stmt.limit(10)
    top_products_rows = db.execute(stmt).all()

    top_products: list[GroupedProduct] = []
    for listing_id, title, qty in top_products_rows:
        # commissions by currency for this listing
        cstmt = select(
            Sale.commission_currency,
            func.sum(Sale.commission_total),
        ).where(Sale.listing_id == listing_id)
        cstmt = _apply_filters(cstmt, filters)
        cstmt = cstmt.group_by(Sale.commission_currency)
        commission_rows = db.execute(cstmt).all()
        top_products.append(
            GroupedProduct(
                listing_id=listing_id,
                title=title,
                quantity=int(qty or 0),
                commission_by_currency=[
                    CurrencyAmount(
                        currency=c, total=Decimal(str(t or 0)).quantize(TWO), count=0
                    )
                    for c, t in commission_rows if c is not None
                ],
            )
        )

    # --- Top providers by quantity ---
    stmt = select(
        Sale.provider_id_snapshot,
        Sale.provider_name_snapshot,
        Sale.provider_business_name_snapshot,
        func.count(Sale.id).label("cnt"),
        func.sum(Sale.quantity).label("qty"),
    )
    stmt = _apply_filters(stmt, filters)
    stmt = stmt.group_by(
        Sale.provider_id_snapshot,
        Sale.provider_name_snapshot,
        Sale.provider_business_name_snapshot,
    )
    stmt = stmt.order_by(func.sum(Sale.quantity).desc())
    stmt = stmt.limit(10)
    provider_rows = db.execute(stmt).all()

    top_providers: list[GroupedProvider] = []
    for pid, pname, pbiz, cnt, qty in provider_rows:
        cstmt = select(
            Sale.commission_currency,
            func.sum(Sale.commission_total),
        )
        if pid is None:
            cstmt = cstmt.where(Sale.provider_id_snapshot.is_(None))
        else:
            cstmt = cstmt.where(Sale.provider_id_snapshot == pid)
        cstmt = _apply_filters(cstmt, filters)
        cstmt = cstmt.group_by(Sale.commission_currency)
        commission_rows = db.execute(cstmt).all()
        top_providers.append(
            GroupedProvider(
                provider_id=pid,
                name=pname,
                business_name=pbiz,
                count=int(cnt or 0),
                quantity=int(qty or 0),
                commission_by_currency=[
                    CurrencyAmount(
                        currency=c, total=Decimal(str(t or 0)).quantize(TWO), count=0
                    )
                    for c, t in commission_rows if c is not None
                ],
            )
        )

    return SalesSummaryOut(
        total_count=int(total_count),
        total_quantity=int(total_quantity),
        revenue_by_currency=revenue_by_currency,
        commission_by_currency=commission_by_currency,
        pending_by_currency=pending_by_currency,
        collected_by_currency=collected_by_currency,
        top_products=top_products,
        top_providers=top_providers,
    )


def weekly_summary(db: Session, year: int, week: int) -> WeeklySummaryOut:
    """Summary for a given ISO week with delta vs previous week."""
    filters = SaleFilters(iso_year=year, iso_week=week)
    cur = sales_summary(db, filters)

    # Previous week (handle wrap-around across years)
    prev_year, prev_week = _previous_iso_week(year, week)
    prev_filters = SaleFilters(iso_year=prev_year, iso_week=prev_week)
    prev = sales_summary(db, prev_filters)

    # Delta on total commission count (rough) and total quantity
    delta_pct = None
    if prev.total_quantity > 0:
        delta_pct = round(
            100.0 * (cur.total_quantity - prev.total_quantity) / prev.total_quantity,
            1,
        )

    return WeeklySummaryOut(
        year=year,
        week=week,
        previous_year=prev_year,
        previous_week=prev_week,
        current=cur,
        previous=prev,
        delta_percent=delta_pct,
    )


def _clone(f: SaleFilters, **overrides) -> SaleFilters:
    data = dict(
        from_date=f.from_date, to_date=f.to_date,
        provider_ids=f.provider_ids, listing_id=f.listing_id,
        collection_status=f.collection_status, payment_method=f.payment_method,
        currency=f.currency, iso_year=f.iso_year, iso_week=f.iso_week,
        order=f.order, limit=f.limit, offset=f.offset,
    )
    data.update(overrides)
    return SaleFilters(**data)

# ----------------------------------------------------------------------
# Per-listing aggregates (batch) for badges on listing cards
# ----------------------------------------------------------------------
def get_listing_sales_aggregates(
    db: Session, listing_ids: list[int]
) -> dict[int, dict]:
    """Return {listing_id: aggregate_dict} for the given listing IDs.

    Each aggregate_dict has:
        - sales_count: int
        - quantity: int (sum of quantities)
        - pending_count: int (sales with collection_status = pending)
        - commission_by_currency: [{currency, total}]
        - pending_by_currency: [{currency, total}]
    """
    if not listing_ids:
        return {}

    result: dict[int, dict] = {
        lid: {
            "sales_count": 0,
            "quantity": 0,
            "pending_count": 0,
            "commission_by_currency": [],
            "pending_by_currency": [],
        }
        for lid in listing_ids
    }

    # Total counts + quantities
    stmt = (
        select(
            Sale.listing_id,
            func.count(Sale.id).label("cnt"),
            func.sum(Sale.quantity).label("qty"),
        )
        .where(Sale.listing_id.in_(listing_ids))
        .group_by(Sale.listing_id)
    )
    for lid, cnt, qty in db.execute(stmt).all():
        if lid in result:
            result[lid]["sales_count"] = int(cnt or 0)
            result[lid]["quantity"] = int(qty or 0)

    # Pending count
    stmt2 = (
        select(Sale.listing_id, func.count(Sale.id))
        .where(Sale.listing_id.in_(listing_ids))
        .where(Sale.collection_status == CollectionStatus.pending)
        .group_by(Sale.listing_id)
    )
    for lid, cnt in db.execute(stmt2).all():
        if lid in result:
            result[lid]["pending_count"] = int(cnt or 0)

    # Commission by currency
    stmt3 = (
        select(
            Sale.listing_id,
            Sale.commission_currency,
            func.sum(Sale.commission_total),
        )
        .where(Sale.listing_id.in_(listing_ids))
        .group_by(Sale.listing_id, Sale.commission_currency)
    )
    for lid, cur, total in db.execute(stmt3).all():
        if lid in result and cur is not None:
            result[lid]["commission_by_currency"].append(
                {"currency": cur.value, "total": str(total or 0)}
            )

    # Pending commission by currency
    stmt4 = (
        select(
            Sale.listing_id,
            Sale.commission_currency,
            func.sum(Sale.commission_total),
        )
        .where(Sale.listing_id.in_(listing_ids))
        .where(Sale.collection_status == CollectionStatus.pending)
        .group_by(Sale.listing_id, Sale.commission_currency)
    )
    for lid, cur, total in db.execute(stmt4).all():
        if lid in result and cur is not None:
            result[lid]["pending_by_currency"].append(
                {"currency": cur.value, "total": str(total or 0)}
            )

    return result

