"""Sales endpoints."""

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import CollectionStatus, Currency, PaymentMethod
from app.models import Sale
from app.schemas import (
    SaleIn,
    SaleOut,
    SalesSummaryOut,
    SaleUpdateIn,
    WeeklySummaryOut,
)
from app.services.exchange_rates import (
    get_base_currency,
    load_effective_rates_for_providers,
)
from app.services.sales import (
    SaleCreateData,
    SaleFilters,
    SaleUpdateData,
    create_sale,
    delete_sale,
    list_sales,
    sales_summary,
    serialize_sale,
    update_sale,
    weekly_summary,
)


router = APIRouter(prefix="/api/sales", tags=["sales"])


def _get_or_404(db: Session, sale_id: int) -> Sale:
    s = db.get(Sale, sale_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Sale not found")
    return s


def _parse_dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, f"Invalid datetime: {v}")


def _parse_csv_ints(v: str | None) -> list[int] | None:
    if not v:
        return None
    try:
        return [int(x.strip()) for x in v.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(400, f"Invalid id list: {v}")


def _serialize_batch(db: Session, sales: list[Sale], base: Currency) -> list[SaleOut]:
    provider_ids = {s.provider_id_snapshot for s in sales if s.provider_id_snapshot is not None}
    rates_by_provider = load_effective_rates_for_providers(db, provider_ids)
    result = []
    for s in sales:
        rates = rates_by_provider.get(s.provider_id_snapshot, rates_by_provider[None])
        used_override = (
            s.provider_id_snapshot is not None
            and s.provider_id_snapshot in rates_by_provider
            and rates_by_provider[s.provider_id_snapshot] != rates_by_provider[None]
        )
        result.append(serialize_sale(s, base, rates, used_override))
    return result


# ----------------------------------------------------------------------
# Specific routes (must go before /{sale_id})
# ----------------------------------------------------------------------
@router.get("/summary", response_model=SalesSummaryOut)
def summary_endpoint(
    from_date: str | None = None,
    to_date: str | None = None,
    providers: str | None = None,
    listing_id: int | None = None,
    collection_status: CollectionStatus | None = None,
    payment_method: PaymentMethod | None = None,
    currency: Currency | None = None,
    db: Session = Depends(get_db),
):
    filters = SaleFilters(
        from_date=_parse_dt(from_date),
        to_date=_parse_dt(to_date),
        provider_ids=_parse_csv_ints(providers),
        listing_id=listing_id,
        collection_status=collection_status,
        payment_method=payment_method,
        currency=currency,
    )
    return sales_summary(db, filters)


@router.get("/weekly", response_model=WeeklySummaryOut)
def weekly_endpoint(
    year: int = Query(..., ge=2000, le=2100),
    week: int = Query(..., ge=1, le=53),
    db: Session = Depends(get_db),
):
    return weekly_summary(db, year, week)


@router.get("/by-listing/{listing_id}", response_model=list[SaleOut])
def list_by_listing(
    listing_id: int,
    base: Currency | None = None,
    db: Session = Depends(get_db),
):
    base_cur = base or get_base_currency(db)
    filters = SaleFilters(listing_id=listing_id, order="date_desc")
    sales = list_sales(db, filters)
    return _serialize_batch(db, sales, base_cur)


@router.get("/by-provider/{provider_id}", response_model=list[SaleOut])
def list_by_provider(
    provider_id: int,
    base: Currency | None = None,
    db: Session = Depends(get_db),
):
    base_cur = base or get_base_currency(db)
    filters = SaleFilters(provider_ids=[provider_id], order="date_desc")
    sales = list_sales(db, filters)
    return _serialize_batch(db, sales, base_cur)


# ----------------------------------------------------------------------
# List
# ----------------------------------------------------------------------
@router.get("", response_model=list[SaleOut])
def list_endpoint(
    from_date: str | None = None,
    to_date: str | None = None,
    providers: str | None = None,
    listing_id: int | None = None,
    collection_status: CollectionStatus | None = None,
    payment_method: PaymentMethod | None = None,
    currency: Currency | None = None,
    order: str = Query(
        "date_desc",
        pattern="^(date_asc|date_desc|qty_asc|qty_desc|unit_price_asc|unit_price_desc|commission_asc|commission_desc)$",
    ),
    limit: int | None = Query(None, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    base: Currency | None = None,
    db: Session = Depends(get_db),
):
    base_cur = base or get_base_currency(db)
    filters = SaleFilters(
        from_date=_parse_dt(from_date),
        to_date=_parse_dt(to_date),
        provider_ids=_parse_csv_ints(providers),
        listing_id=listing_id,
        collection_status=collection_status,
        payment_method=payment_method,
        currency=currency,
        order=order,
        limit=limit,
        offset=offset,
    )
    sales = list_sales(db, filters)
    return _serialize_batch(db, sales, base_cur)


# ----------------------------------------------------------------------
# Detail / create
# ----------------------------------------------------------------------
@router.get("/{sale_id}", response_model=SaleOut)
def get_endpoint(sale_id: int, base: Currency | None = None, db: Session = Depends(get_db)):
    sale = _get_or_404(db, sale_id)
    base_cur = base or get_base_currency(db)
    return _serialize_batch(db, [sale], base_cur)[0]


@router.post("", response_model=SaleOut, status_code=201)
def create_endpoint(payload: SaleIn, db: Session = Depends(get_db)):
    data = SaleCreateData(
        listing_id=payload.listing_id,
        sale_date=payload.sale_date,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        price_currency=payload.price_currency,
        payment_method=payload.payment_method,
        collection_status=payload.collection_status,
        notes=payload.notes,
        commission_value_chosen=payload.commission_value_chosen,
    )
    try:
        sale = create_sale(db, data)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    db.commit()
    db.refresh(sale)
    base_cur = get_base_currency(db)
    return _serialize_batch(db, [sale], base_cur)[0]


@router.put("/{sale_id}", response_model=SaleOut)
def update_endpoint(sale_id: int, payload: SaleUpdateIn, db: Session = Depends(get_db)):
    sale = _get_or_404(db, sale_id)
    data = SaleUpdateData(
        sale_date=payload.sale_date,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        price_currency=payload.price_currency,
        payment_method=payload.payment_method,
        collection_status=payload.collection_status,
        notes=payload.notes,
    )
    try:
        sale = update_sale(db, sale, data)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    db.commit()
    db.refresh(sale)
    base_cur = get_base_currency(db)
    return _serialize_batch(db, [sale], base_cur)[0]


@router.delete("/{sale_id}", status_code=204)
def delete_endpoint(sale_id: int, db: Session = Depends(get_db)):
    sale = _get_or_404(db, sale_id)
    delete_sale(db, sale)
    db.commit()
    return None


@router.patch("/{sale_id}/collected", response_model=SaleOut)
def mark_collected(sale_id: int, db: Session = Depends(get_db)):
    sale = _get_or_404(db, sale_id)
    sale.collection_status = CollectionStatus.collected
    db.commit()
    db.refresh(sale)
    base_cur = get_base_currency(db)
    return _serialize_batch(db, [sale], base_cur)[0]


@router.patch("/{sale_id}/pending", response_model=SaleOut)
def mark_pending(sale_id: int, db: Session = Depends(get_db)):
    sale = _get_or_404(db, sale_id)
    sale.collection_status = CollectionStatus.pending
    db.commit()
    db.refresh(sale)
    base_cur = get_base_currency(db)
    return _serialize_batch(db, [sale], base_cur)[0]
