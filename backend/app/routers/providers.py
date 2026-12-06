"""Provider CRUD endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Listing, Provider, ProviderVoucher, ProviderAsset,
)
from app.schemas import (
    ProviderVoucherIn,
    ProviderVoucherOut,
    ProviderAssetIn,
    ProviderAssetOut,
    ProviderIn,
    ProviderMessagingUpdate,
    ProviderOut,
    ProviderVoucherUpdate,
    ProviderWithCount,
)
from app.services.images import delete_relative
from app.utils.logger import logger


router = APIRouter(prefix="/api/providers", tags=["providers"])


def _get_or_404(db: Session, provider_id: int) -> Provider:
    p = db.get(Provider, provider_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    return p


@router.get("", response_model=list[ProviderWithCount])
def list_providers(db: Session = Depends(get_db)):
    count_subq = (
        select(Listing.provider_id, func.count(Listing.id).label("cnt"))
        .group_by(Listing.provider_id)
        .subquery()
    )
    stmt = (
        select(Provider, func.coalesce(count_subq.c.cnt, 0))
        .outerjoin(count_subq, count_subq.c.provider_id == Provider.id)
        .order_by(Provider.name.asc())
    )
    result = []
    for provider, cnt in db.execute(stmt).all():
        d = ProviderOut.model_validate(provider).model_dump()
        d["listing_count"] = cnt
        d["is_community"] = provider.is_community
        d["vouchers"] = [ProviderVoucherOut.model_validate(v)
                         for v in sorted(provider.vouchers, key=lambda x: x.sort_order)]
        d["assets"] = [ProviderAssetOut.model_validate(a)
                       for a in sorted(provider.assets, key=lambda x: x.category_id)]
        result.append(ProviderWithCount(**d))
    return result


@router.get("/{provider_id}", response_model=ProviderWithCount)
def get_provider(provider_id: int, db: Session = Depends(get_db)):
    p = _get_or_404(db, provider_id)
    cnt = db.scalar(
        select(func.count(Listing.id)).where(Listing.provider_id == provider_id)
    ) or 0
    d = ProviderOut.model_validate(p).model_dump()
    d["listing_count"] = cnt
    d["is_community"] = p.is_community
    d["vouchers"] = [ProviderVoucherOut.model_validate(v)
                     for v in sorted(p.vouchers, key=lambda x: x.sort_order)]
    d["assets"] = [ProviderAssetOut.model_validate(a)
                   for a in sorted(p.assets, key=lambda x: x.category_id)]
    return ProviderWithCount(**d)


@router.post("", response_model=ProviderWithCount, status_code=201)
def create_provider(body: ProviderIn, db: Session = Depends(get_db)):
    data = body.model_dump()
    data.pop("extra_phones", None)
    p = Provider(**data)
    p.extra_phones = list(body.extra_phones)
    db.add(p)
    db.flush()
    db.commit()
    db.refresh(p)
    logger.info("Provider created: id=%d name=%r", p.id, p.name)
    d = ProviderOut.model_validate(p).model_dump()
    d["listing_count"] = 0
    d["is_community"] = p.is_community
    d["vouchers"] = []
    d["assets"] = []
    return ProviderWithCount(**d)


@router.put("/{provider_id}", response_model=ProviderWithCount)
def update_provider(
    provider_id: int,
    body: ProviderIn,
    db: Session = Depends(get_db),
):
    p = _get_or_404(db, provider_id)
    data = body.model_dump()
    extra = data.pop("extra_phones", None)
    for k, v in data.items():
        setattr(p, k, v)
    if extra is not None:
        p.extra_phones = list(extra)
    db.commit()
    db.refresh(p)
    cnt = db.scalar(
        select(func.count(Listing.id)).where(Listing.provider_id == provider_id)
    ) or 0
    d = ProviderOut.model_validate(p).model_dump()
    d["listing_count"] = cnt
    d["is_community"] = p.is_community
    d["vouchers"] = [ProviderVoucherOut.model_validate(v)
                     for v in sorted(p.vouchers, key=lambda x: x.sort_order)]
    d["assets"] = [ProviderAssetOut.model_validate(a)
                   for a in sorted(p.assets, key=lambda x: x.category_id)]
    return ProviderWithCount(**d)


@router.patch("/{provider_id}/voucher", response_model=ProviderOut)
def update_voucher(
    provider_id: int,
    body: ProviderVoucherUpdate,
    db: Session = Depends(get_db),
):
    p = _get_or_404(db, provider_id)
    p.payment_voucher = body.payment_voucher
    db.commit()
    db.refresh(p)
    return ProviderOut.model_validate(p)


@router.patch("/{provider_id}/messaging", response_model=ProviderOut)
def update_messaging(
    provider_id: int,
    body: ProviderMessagingUpdate,
    db: Session = Depends(get_db),
):
    p = _get_or_404(db, provider_id)
    p.messaging_list = body.messaging_list
    db.commit()
    db.refresh(p)
    return ProviderOut.model_validate(p)


@router.delete("/{provider_id}")
def delete_provider(
    provider_id: int,
    delete_listings: bool = Query(False),
    db: Session = Depends(get_db),
):
    p = _get_or_404(db, provider_id)

    if delete_listings:
        listings = (
            db.execute(select(Listing).where(Listing.provider_id == provider_id))
            .scalars()
            .all()
        )
        for listing in listings:
            for img in listing.images:
                delete_relative(img.relative_path)
            db.delete(listing)

    db.delete(p)
    db.commit()
    logger.info(
        "Provider deleted: id=%d cascade_listings=%s",
        provider_id,
        delete_listings,
    )
    return {"ok": True}


# ----------------------------------------------------------------------
# Vouchers (multi)
# ----------------------------------------------------------------------
@router.get("/{provider_id}/vouchers", response_model=list[ProviderVoucherOut])
def list_vouchers(provider_id: int, db: Session = Depends(get_db)):
    _get_or_404(db, provider_id)
    rows = (
        db.query(ProviderVoucher)
        .filter(ProviderVoucher.provider_id == provider_id)
        .order_by(ProviderVoucher.sort_order.asc(), ProviderVoucher.id.asc())
        .all()
    )
    return [ProviderVoucherOut.model_validate(r) for r in rows]


@router.post("/{provider_id}/vouchers", response_model=ProviderVoucherOut, status_code=201)
def create_voucher(
    provider_id: int,
    body: ProviderVoucherIn,
    db: Session = Depends(get_db),
):
    _get_or_404(db, provider_id)
    v = ProviderVoucher(
        provider_id=provider_id,
        name=body.name.strip(),
        content=body.content,
        category_id=body.category_id,
        sort_order=body.sort_order,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return ProviderVoucherOut.model_validate(v)


@router.put("/{provider_id}/vouchers/{voucher_id}", response_model=ProviderVoucherOut)
def update_voucher(
    provider_id: int,
    voucher_id: int,
    body: ProviderVoucherIn,
    db: Session = Depends(get_db),
):
    v = db.get(ProviderVoucher, voucher_id)
    if v is None or v.provider_id != provider_id:
        raise HTTPException(404, "Voucher not found")
    v.name = body.name.strip()
    v.content = body.content
    v.category_id = body.category_id
    v.sort_order = body.sort_order
    db.commit()
    db.refresh(v)
    return ProviderVoucherOut.model_validate(v)


@router.delete("/{provider_id}/vouchers/{voucher_id}", status_code=204)
def delete_voucher(
    provider_id: int,
    voucher_id: int,
    db: Session = Depends(get_db),
):
    v = db.get(ProviderVoucher, voucher_id)
    if v is None or v.provider_id != provider_id:
        raise HTTPException(404, "Voucher not found")
    db.delete(v)
    db.commit()
    return None


# ----------------------------------------------------------------------
# Assets por categoría (proveedor comunidad)
# ----------------------------------------------------------------------
@router.get("/{provider_id}/assets", response_model=list[ProviderAssetOut])
def list_assets(provider_id: int, db: Session = Depends(get_db)):
    _get_or_404(db, provider_id)
    rows = (
        db.query(ProviderAsset)
        .filter(ProviderAsset.provider_id == provider_id)
        .order_by(ProviderAsset.category_id.asc())
        .all()
    )
    return [ProviderAssetOut.model_validate(r) for r in rows]


@router.put("/{provider_id}/assets/{category_id}", response_model=ProviderAssetOut)
def upsert_asset(
    provider_id: int,
    category_id: int,
    body: ProviderAssetIn,
    db: Session = Depends(get_db),
):
    _get_or_404(db, provider_id)
    a = (
        db.query(ProviderAsset)
        .filter(ProviderAsset.provider_id == provider_id,
                ProviderAsset.category_id == category_id)
        .one_or_none()
    )
    if a is None:
        a = ProviderAsset(
            provider_id=provider_id,
            category_id=category_id,
            messaging_list=body.messaging_list,
            notes=body.notes,
        )
        db.add(a)
    else:
        a.messaging_list = body.messaging_list
        a.notes = body.notes
    db.commit()
    db.refresh(a)
    return ProviderAssetOut.model_validate(a)


@router.delete("/{provider_id}/assets/{category_id}", status_code=204)
def delete_asset(
    provider_id: int,
    category_id: int,
    db: Session = Depends(get_db),
):
    a = (
        db.query(ProviderAsset)
        .filter(ProviderAsset.provider_id == provider_id,
                ProviderAsset.category_id == category_id)
        .one_or_none()
    )
    if a is None:
        raise HTTPException(404, "Asset not found")
    db.delete(a)
    db.commit()
    return None
