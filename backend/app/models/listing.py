from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.tenant_base import TenantMixin
from app.enums import CommissionType, Currency, PaymentMethod, PlantaType

if TYPE_CHECKING:
    from app.models.listing_commission_rate import ListingCommissionRate
    from app.models.listing_variant import ListingVariant
    from app.models.category import Category
    from app.models.image import Image
    from app.models.provider import Provider
    from app.models.sale import Sale


CurrencyEnum = PgEnum(
    Currency,
    name="currency",
    create_type=False,
    values_callable=lambda x: [e.value for e in x],
)
CommissionTypeEnum = PgEnum(
    CommissionType,
    name="commission_type",
    create_type=False,
    values_callable=lambda x: [e.value for e in x],
)
PaymentMethodEnum = PgEnum(
    PaymentMethod,
    name="payment_method",
    create_type=False,
    values_callable=lambda x: [e.value for e in x],
)
PlantaTypeEnum = PgEnum(
    PlantaType,
    name="planta_type",
    create_type=False,
    values_callable=lambda x: [e.value for e in x],
)


class Listing(TenantMixin, Base):
    __tablename__ = "listing"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    price_currency: Mapped[Currency] = mapped_column(CurrencyEnum, nullable=False)

    # Price shown to the end customer. Only used when there is NO commission.
    # When there is a commission, price is fixed and retail_price is NULL.
    # Profit per unit for a sale is (sale_price - price).
    retail_price: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )

    contact_phone: Mapped[str | None] = mapped_column(String(12), nullable=True)

    provider_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("provider.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    category_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("category.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    commission_type: Mapped[CommissionType | None] = mapped_column(
        CommissionTypeEnum, nullable=True
    )
    commission_value: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )
    commission_currency: Mapped[Currency | None] = mapped_column(
        CurrencyEnum, nullable=True
    )

    # Profit in the original commission currency. The conversion to base
    # currency is computed on read with the current rates, never persisted.
    native_profit: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )

    payment_methods: Mapped[list[PaymentMethod]] = mapped_column(
        ARRAY(PaymentMethodEnum),
        nullable=False,
        server_default=text("'{}'::payment_method[]"),
    )

    has_messaging: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    messaging_included: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    messaging_list: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Fase 1 — campos nuevos
    internal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    identifier: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    price_is_fixed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    min_order_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_order_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    pack_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    commission_value_min: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )
    commission_value_max: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )
    commission_requires_min_qty: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    extra_phones: Mapped[list[str]] = mapped_column(
        ARRAY(String(12)), nullable=False, server_default=text("'{}'::varchar[]")
    )

    # Ubicación y estructura (Fase 1 búsqueda)
    ubicacion: Mapped[str | None] = mapped_column(String(200), nullable=True)
    planta: Mapped[PlantaType | None] = mapped_column(PlantaTypeEnum, nullable=True)
    num_cuartos: Mapped[int | None] = mapped_column(Integer, nullable=True)

    provider: Mapped["Provider | None"] = relationship(back_populates="listings")
    category: Mapped["Category | None"] = relationship(back_populates="listings")
    images: Mapped[list["Image"]] = relationship(
        back_populates="listing",
        cascade="all, delete-orphan",
        order_by="Image.sort_order",
        passive_deletes=True,
    )
    sales: Mapped[list["Sale"]] = relationship(
        back_populates="listing",
        passive_deletes=True,
    )
    commission_rates: Mapped[list["ListingCommissionRate"]] = relationship(
        back_populates="listing",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    variants: Mapped[list["ListingVariant"]] = relationship(
        back_populates="listing",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        CheckConstraint("price > 0", name="ck_listing_price_positive"),
        CheckConstraint(
            "retail_price IS NULL OR retail_price > 0",
            name="ck_listing_retail_price_positive",
        ),
        CheckConstraint(
            "retail_price IS NULL OR retail_price >= price",
            name="ck_listing_retail_price_min_price",
        ),
        CheckConstraint(
            "commission_value IS NULL OR commission_value >= 0",
            name="ck_listing_commission_value_non_negative",
        ),
        CheckConstraint(
            "(commission_type IS NULL AND commission_value IS NULL AND commission_currency IS NULL) "
            "OR (commission_type IS NOT NULL AND commission_value IS NOT NULL AND commission_currency IS NOT NULL)",
            name="ck_listing_commission_consistent",
        ),
        CheckConstraint(
            "commission_type IS NULL OR commission_type::text <> 'percentage' OR commission_value <= 100",
            name="ck_listing_percentage_max_100",
        ),
    )

    def __repr__(self) -> str:
        return f"<Listing id={self.id} title={self.title!r}>"