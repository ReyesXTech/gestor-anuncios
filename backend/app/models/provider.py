from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.tenant_base import TenantMixin

if TYPE_CHECKING:
    from app.models.listing import Listing
    from app.models.provider_voucher import ProviderVoucher
    from app.models.provider_asset import ProviderAsset


class Provider(TenantMixin, Base):
    __tablename__ = "provider"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str] = mapped_column(String(12), nullable=False)
    business_hours: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_voucher: Mapped[str | None] = mapped_column(Text, nullable=True)
    messaging_list: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Optional per-currency overrides. Semantics identical to
    # ExchangeRate.cup_per_unit: how many CUP is 1 unit of this currency.
    # NULL means: use the app-wide rate for that currency.
    cup_per_usd_override: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    cup_per_mlc_override: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    cup_per_eur_override: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )

    is_community: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    extra_phones: Mapped[list[str]] = mapped_column(
        ARRAY(String(12)), nullable=False, server_default=text("'{}'::varchar[]")
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    listings: Mapped[list["Listing"]] = relationship(
        back_populates="provider",
        passive_deletes=True,
    )
    vouchers: Mapped[list["ProviderVoucher"]] = relationship(
        back_populates="provider",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    assets: Mapped[list["ProviderAsset"]] = relationship(
        back_populates="provider",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Provider id={self.id} name={self.name!r}>"
