"""Tests for publish text, bulk delete and sale snapshots."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select

from app.config import DEFAULT_TENANT_ID
from app.database import SessionLocal
from app.enums import CollectionStatus, Currency
from app.models import Category, Listing, Sale
from app.services.bulk_delete import execute_bulk_delete, preview_bulk_delete
from app.services.publish_text import build_publication_text
from app.services.sales import SaleCreateData, create_sale
from app.tenant.context import clear_current_tenant, set_current_tenant


def _listing(db, category_id=None, price="10.00", commission=False):
    listing = Listing(
        title=f"Producto {uuid4().hex[:6]}",
        description="Descripción de prueba",
        price=Decimal(price),
        price_currency=Currency.USD,
        category_id=category_id,
        is_active=True,
        has_messaging=False,
        messaging_included=False,
        contact_phone="+5350000000",
    )
    if commission:
        from app.enums import CommissionType

        listing.commission_type = CommissionType.percentage
        listing.commission_value = Decimal("10")
        listing.commission_currency = Currency.USD
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing


def test_publish_text_builds_public_payload():
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    listing = None
    try:
        listing = _listing(db)
        text = build_publication_text(listing)
        assert listing.title.upper() in text
        assert "Precio" in text
        assert "5350000000" in text
        no_phones = build_publication_text(listing, include_phones=False)
        assert "wa.me" not in no_phones
    finally:
        if listing is not None:
            db.delete(listing)
            db.commit()
        db.close()
        clear_current_tenant()


def test_bulk_delete_preview_and_execute():
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    category = None
    try:
        suffix = uuid4().hex[:6]
        category = Category(name=f"Bulk {suffix}", slug=f"bulk-{suffix}", sort_order=0)
        db.add(category)
        db.commit()
        db.refresh(category)
        first = _listing(db, category_id=category.id)
        second = _listing(db, category_id=category.id)

        preview = preview_bulk_delete(db, category_id=category.id)
        assert preview.affected_count == 2
        assert first.id in {x["id"] for x in preview.listings}
        assert second.id in {x["id"] for x in preview.listings}

        execute_bulk_delete(db, category_id=category.id)
        remaining = db.execute(
            select(Listing).where(Listing.category_id == category.id)
        ).scalars().all()
        assert remaining == []
    finally:
        if category is not None:
            cat = db.get(Category, category.id)
            if cat is not None:
                db.delete(cat)
                db.commit()
        db.close()
        clear_current_tenant()


def test_sale_snapshot_freezes_commission():
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    listing = None
    sale = None
    try:
        listing = _listing(db, price="10.00")
        sale = create_sale(
            db,
            SaleCreateData(
                listing_id=listing.id,
                sale_date=datetime.now(timezone.utc),
                quantity=2,
                unit_price=Decimal("15.00"),
                price_currency=Currency.USD,
                payment_method=None,
                collection_status=CollectionStatus.pending,
                notes=None,
            ),
        )
        db.commit()
        db.refresh(sale)
        assert sale.commission_value == Decimal("5.00")
        assert sale.commission_total == Decimal("10.00")
        assert sale.base_unit_price_snapshot == Decimal("10.00")

        listing.price = Decimal("20.00")
        db.commit()
        db.refresh(sale)
        assert sale.commission_value == Decimal("5.00")
        assert sale.commission_total == Decimal("10.00")
        assert sale.listing_title_snapshot == listing.title
    finally:
        if sale is not None:
            obj = db.get(Sale, sale.id)
            if obj is not None:
                db.delete(obj)
        if listing is not None:
            obj = db.get(Listing, listing.id)
            if obj is not None:
                db.delete(obj)
        db.commit()
        db.close()
        clear_current_tenant()
