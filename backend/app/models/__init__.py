"""Import every model so they register on Base.metadata."""

from app.models.category import Category
from app.models.exchange_rate import ExchangeRate
from app.models.facebook_page import FacebookPage
from app.models.image import Image
from app.models.listing import Listing
from app.models.provider import Provider
from app.models.provider_voucher import ProviderVoucher
from app.models.provider_asset import ProviderAsset
from app.models.listing_commission_rate import ListingCommissionRate
from app.models.listing_variant import ListingVariant
from app.models.sale import Sale
from app.models.setting import Setting

__all__ = [
    "Category",
    "ExchangeRate",
    "FacebookPage",
    "Image",
    "Listing",
    "Provider", "ProviderVoucher", "ProviderAsset",
    "ListingCommissionRate", "ListingVariant",
    "Sale",
    "Setting",
]
