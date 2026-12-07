from decimal import Decimal
from typing import TYPE_CHECKING
from sqlalchemy import BigInteger, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.tenant_base import TenantMixin
from app.enums import CommissionType, Currency

if TYPE_CHECKING:
    from app.models.listing import Listing

CurrencyEnum = PgEnum(Currency, name="currency", create_type=False,
                     values_callable=lambda x: [e.value for e in x])
CommissionTypeEnum = PgEnum(CommissionType, name="commission_type", create_type=False,
                            values_callable=lambda x: [e.value for e in x])


class ListingCommissionRate(TenantMixin, Base):
    __tablename__ = "listing_commission_rate"
    __table_args__ = (
        UniqueConstraint("listing_id", "currency",
                         name="uq_listing_commission_rate_listing_currency"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listing.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    currency: Mapped[Currency] = mapped_column(CurrencyEnum, nullable=False)
    commission_type: Mapped[CommissionType] = mapped_column(CommissionTypeEnum, nullable=False)
    commission_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    listing: Mapped["Listing"] = relationship(back_populates="commission_rates")
