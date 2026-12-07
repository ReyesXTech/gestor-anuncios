from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.tenant_base import TenantMixin
from app.enums import CollectionStatus, CommissionType, Currency, PaymentMethod

if TYPE_CHECKING:
    from app.models.listing import Listing


CurrencyEnum = PgEnum(
    Currency, name="currency", create_type=False,
    values_callable=lambda x: [e.value for e in x],
)
CommissionTypeEnum = PgEnum(
    CommissionType, name="commission_type", create_type=False,
    values_callable=lambda x: [e.value for e in x],
)
PaymentMethodEnum = PgEnum(
    PaymentMethod, name="payment_method", create_type=False,
    values_callable=lambda x: [e.value for e in x],
)
CollectionStatusEnum = PgEnum(
    CollectionStatus, name="collection_status", create_type=False,
    values_callable=lambda x: [e.value for e in x],
)


class Sale(TenantMixin, Base):
    """A sales record. Immutable history via snapshots.

    - listing_id is nullable (ON DELETE SET NULL). Sales survive listing
      deletion and keep the title snapshot.
    - All provider data is duplicated. Editing/deleting the provider does
      NOT alter past sales.
    - commission_total is computed once at creation and never recomputed.
    """

    __tablename__ = "sale"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    listing_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("listing.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    listing_title_snapshot: Mapped[str] = mapped_column(String(300), nullable=False)

    # Listing price at the moment of the sale. Only set when the listing
    # had NO commission (the "markup" mode). Kept so later edits can
    # recompute the profit as `unit_price - base_unit_price_snapshot`.
    base_unit_price_snapshot: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )

    provider_id_snapshot: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, index=True
    )
    provider_name_snapshot: Mapped[str | None] = mapped_column(String(200), nullable=True)
    provider_business_name_snapshot: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )

    sale_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    price_currency: Mapped[Currency] = mapped_column(CurrencyEnum, nullable=False)

    commission_type: Mapped[CommissionType] = mapped_column(
        CommissionTypeEnum, nullable=False
    )
    commission_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    commission_currency: Mapped[Currency] = mapped_column(
        CurrencyEnum, nullable=False
    )
    commission_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    commission_value_chosen: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    variant_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("listing_variant.id", ondelete="SET NULL"), nullable=True,
    )
    variant_name_snapshot: Mapped[str | None] = mapped_column(String(120), nullable=True)

    payment_method: Mapped[PaymentMethod | None] = mapped_column(
        PaymentMethodEnum, nullable=True
    )
    collection_status: Mapped[CollectionStatus] = mapped_column(
        CollectionStatusEnum, nullable=False, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    iso_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    iso_week: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    listing: Mapped["Listing | None"] = relationship(
        back_populates="sales", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_sale_quantity_positive"),
        CheckConstraint("unit_price > 0", name="ck_sale_unit_price_positive"),
        CheckConstraint(
            "commission_value >= 0", name="ck_sale_commission_value_non_negative"
        ),
        CheckConstraint(
            "commission_total >= 0", name="ck_sale_commission_total_non_negative"
        ),
        CheckConstraint(
            "commission_type::text <> 'percentage' OR commission_value <= 100",
            name="ck_sale_percentage_max_100",
        ),
        CheckConstraint(
            "iso_week >= 1 AND iso_week <= 53", name="ck_sale_iso_week_range"
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<Sale id={self.id} listing_id={self.listing_id} "
            f"qty={self.quantity} total={self.commission_total}>"
        )
