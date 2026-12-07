from typing import TYPE_CHECKING
from sqlalchemy import BigInteger, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.tenant_base import TenantMixin

if TYPE_CHECKING:
    from app.models.provider import Provider
    from app.models.category import Category


class ProviderAsset(TenantMixin, Base):
    __tablename__ = "provider_asset"
    __table_args__ = (
        UniqueConstraint("provider_id", "category_id",
                         name="uq_provider_asset_provider_category"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("provider.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    category_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("category.id", ondelete="CASCADE"),
        nullable=False,
    )
    messaging_list: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    provider: Mapped["Provider"] = relationship(back_populates="assets")
    category: Mapped["Category"] = relationship()
