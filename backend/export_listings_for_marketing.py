from app.tenant.context import DEFAULT_TENANT_ID, set_current_tenant
set_current_tenant(DEFAULT_TENANT_ID)
# -*- coding: utf-8 -*-
"""
Exporta todos los listings con el contexto que va al anuncio de Facebook.
Genera marketing_export.json listo para pasarle a una IA de marketing.
"""
import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import SessionLocal
from app.models import Listing

OUT = Path("marketing_export.json")


def _j(v):
    """Convierte Decimal/datetime a tipos JSON serializables."""
    if v is None:
        return None
    if isinstance(v, Decimal):
        return str(v)
    return v


def _effective_messaging(listing):
    if not listing.has_messaging:
        return None, None
    if listing.messaging_list:
        return listing.messaging_list, "listing"
    if listing.provider and listing.provider.messaging_list:
        return listing.provider.messaging_list, "provider"
    return None, None


def build_item(lst: Listing) -> dict:
    msg, msg_src = _effective_messaging(lst)

    publish_price = None
    has_commission = (
        lst.commission_type is not None
        and lst.commission_value is not None
        and lst.commission_currency is not None
    )
    if has_commission:
        publish_price = lst.price
    elif lst.retail_price is not None and lst.retail_price > 0:
        publish_price = lst.retail_price
    else:
        publish_price = lst.price

    return {
        "id": lst.id,
        "identifier": lst.identifier,
        "title": lst.title,
        "description": lst.description or "",
        # contexto (no editable, solo para que la IA no lo repita)
        "context": {
            "publish_price": _j(publish_price),
            "publish_currency": (
                lst.price_currency.value if lst.price_currency else None
            ),
            "provider_name": (
                lst.provider.name if lst.provider else None
            ),
            "provider_business_name": (
                lst.provider.business_name if lst.provider else None
            ),
            "category": (
                lst.category.name if lst.category else None
            ),
            "category_slug": (
                lst.category.slug if lst.category else None
            ),
            "payment_methods": [
                p.value for p in (lst.payment_methods or [])
            ],
            "has_messaging": bool(lst.has_messaging),
            "messaging_included": bool(lst.messaging_included),
            "effective_messaging": msg,
            "min_order_quantity": lst.min_order_quantity,
            "min_order_unit": lst.min_order_unit,
            "pack_size": lst.pack_size,
            "variants": [
                {
                    "name": v.name,
                    "price": _j(v.price),
                    "currency": v.currency.value,
                    "stock": v.stock,
                }
                for v in sorted(lst.variants or [], key=lambda x: x.sort_order)
            ],
            "extra_phones": list(lst.extra_phones or []),
            "is_active": lst.is_active,
            "price_is_fixed": lst.price_is_fixed,
            "has_commission": has_commission,
        },
    }


def main():
    with SessionLocal() as db:
        listings = (
            db.execute(
                select(Listing)
                .options(
                    joinedload(Listing.provider),
                    joinedload(Listing.category),
                    joinedload(Listing.variants),
                )
                .order_by(Listing.provider_id.asc().nulls_last(),
                          Listing.category_id.asc().nulls_last(),
                          Listing.created_at.desc())
            )
            .unique()
            .scalars()
            .all()
        )

        items = [build_item(l) for l in listings if l.is_active]

        OUT.write_text(
            json.dumps(items, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        n_active = len(items)
        n_total = len(listings)
        print(f"✓ Export: {n_active} listings activos "
              f"(de {n_total} totales)")
        print(f"✓ Archivo: {OUT.resolve()}")
        print(f"  Tamaño: {OUT.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
