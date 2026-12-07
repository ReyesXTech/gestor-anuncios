"""Publication service: decides what is publishable and shapes the payload.

Rules:
- A listing is publishable iff it has: title, description (non-empty), and
  a valid publish_price > 0.
- `publish_price` derivation:
    * Has commission → use `listing.price`
    * No commission and retail_price set → use `listing.retail_price`
    * No commission and no retail_price → fallback to `listing.price`
- Payload never exposes provider info, commissions, exchange rates or
  internal metrics.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.config import settings
from app.enums import Currency
from app.models import Listing
from app.schemas.category import CategoryBrief
from app.schemas.publishable import (
    PublishableImage, PublishableListing, PublishTarget, VariantBrief,
)
from app.services.facebook_pages import resolve_publish_target
from app.services.listings import _effective_messaging


def _base_url() -> str:
    """Base URL for absolute image URLs.

    Hard-coded to localhost for now; can be moved to Settings later.
    """
    return "http://127.0.0.1:8000"


def is_publishable(listing: Listing) -> tuple[bool, str | None]:
    """Return (ok, reason_if_not_ok)."""
    if not listing.is_active:
        return False, "Inactivo"
    if not listing.title or not listing.title.strip():
        return False, "Sin título"
    if not listing.description or not listing.description.strip():
        return False, "Sin descripción"
    price, _cur = _compute_publish_price(listing)
    if price is None or price <= 0:
        return False, "Sin precio"
    return True, None


def _compute_publish_price(listing: Listing) -> tuple[Decimal | None, Currency | None]:
    """Return (publish_price, publish_currency)."""
    has_commission = (
        listing.commission_type is not None
        and listing.commission_value is not None
        and listing.commission_currency is not None
    )
    if has_commission:
        return listing.price, listing.price_currency
    if listing.retail_price is not None and listing.retail_price > 0:
        return listing.retail_price, listing.price_currency
    return listing.price, listing.price_currency


def serialize_publishable(
    listing: Listing, default_page=None
) -> PublishableListing:
    """Convert an ORM Listing into a PublishableListing.

    Assumes the listing has already passed `is_publishable`.
    `default_page` is the active default page, resolved once per request.
    """
    price, currency = _compute_publish_price(listing)
    price = (price or Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    images = [
        PublishableImage(
            path=img.relative_path,
            url=f"/{img.relative_path}",
            absolute_url=f"{_base_url()}/{img.relative_path}",
            sort_order=img.sort_order,
            send_to_facebook=img.send_to_facebook,
        )
        for img in sorted(listing.images, key=lambda i: i.sort_order)
        if img.send_to_facebook  # <-- excluir de publishable las marcadas
    ]

    effective_messaging, _source = _effective_messaging(listing)

    category_brief: CategoryBrief | None = None
    if listing.category is not None:
        category_brief = CategoryBrief(
            id=listing.category.id,
            name=listing.category.name,
            slug=listing.category.slug,
            color=listing.category.color,
            facebook_page=listing.category.facebook_page,
        )

    target = resolve_publish_target(listing, default_page)

    return PublishableListing(
        id=listing.id,
        title=listing.title,
        description=listing.description or "",
        publish_price=price,
        publish_currency=currency or listing.price_currency,
        contact_phone=listing.contact_phone,
        extra_phones=list(listing.extra_phones or []),
        identifier=listing.identifier,
        variants=[
            VariantBrief(
                name=v.name, price=v.price, currency=v.currency, stock=v.stock,
            )
            for v in sorted(listing.variants, key=lambda x: x.sort_order)
        ],
        min_order_quantity=listing.min_order_quantity,
        min_order_unit=listing.min_order_unit,
        pack_size=listing.pack_size,
        price_is_fixed=bool(listing.price_is_fixed),
        images=images,
        payment_methods=list(listing.payment_methods),
        has_messaging=listing.has_messaging,
        messaging_included=listing.messaging_included,
        effective_messaging=effective_messaging,
        category=category_brief,
        publish_target=PublishTarget(**target) if target else None,
        created_at=listing.created_at,
    )
