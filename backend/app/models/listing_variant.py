from decimal import Decimal
from typing import TYPE_CHECKING
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, Numeric, String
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


class ListingVariant(TenantMixin, Base):
    __tablename__ = "listing_variant"
    __table_args__ = (
        CheckConstraint("price > 0", name="ck_listing_variant_price_positive"),
        CheckConstraint("stock IS NULL OR stock >= 0",
                        name="ck_listing_variant_stock_non_negative"),
        CheckConstraint(
            "(commission_type IS NULL AND commission_value IS NULL AND commission_currency IS NULL) "
            "OR (commission_type IS NOT NULL AND commission_value IS NOT NULL "
            "AND commission_currency IS NOT NULL)",
            name="ck_listing_variant_commission_consistent",
        ),
        CheckConstraint(
            "commission_value IS NULL OR commission_value >= 0",
            name="ck_listing_variant_commission_value_non_negative",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listing.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[Currency] = mapped_column(CurrencyEnum, nullable=False)
    stock: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Comisión propia de esta variante (opcional). Si está, sustituye a la
    # del listing padre al crear la venta.
    commission_type: Mapped[CommissionType | None] = mapped_column(
        CommissionTypeEnum, nullable=True
    )
    commission_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    commission_currency: Mapped[Currency | None] = mapped_column(CurrencyEnum, nullable=True)

    listing: Mapped["Listing"] = relationship(back_populates="variants")
