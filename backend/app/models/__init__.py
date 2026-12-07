"""Import every model so they register on Base.metadata."""

from app.models.audit_log import AuditLog
from app.models.category import Category
from app.models.exchange_rate import ExchangeRate
from app.models.facebook_page import FacebookPage
from app.models.image import Image
from app.models.invitation import Invitation
from app.models.listing import Listing
from app.models.membership import Membership
from app.models.provider import Provider
from app.models.provider_voucher import ProviderVoucher
from app.models.provider_asset import ProviderAsset
from app.models.publish_job import PublishJob
from app.models.publish_job_item import PublishJobItem
from app.models.publish_schedule import PublishSchedule
from app.models.listing_commission_rate import ListingCommissionRate
from app.models.listing_variant import ListingVariant
from app.models.refresh_token import RefreshToken
from app.models.sale import Sale
from app.models.setting import Setting
from app.models.tenant import Tenant
from app.models.tenant_api_key import TenantApiKey
from app.models.user import User
from app.models.worker_heartbeat import WorkerHeartbeat

__all__ = [
    "AuditLog",
    "Category",
    "ExchangeRate",
    "FacebookPage",
    "Image",
    "Invitation",
    "Listing",
    "Membership",
    "Provider", "ProviderVoucher", "ProviderAsset",
    "PublishJob", "PublishJobItem", "PublishSchedule", "WorkerHeartbeat",
    "ListingCommissionRate", "ListingVariant",
    "RefreshToken",
    "Sale",
    "Setting",
    "Tenant",
    "TenantApiKey",
    "User",
]
