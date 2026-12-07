"""Category model: one optional category per listing.

Design decisions:
- Flat (no subcategories) in v1.
- Name is case-insensitively unique (enforced by a functional index in DB).
- Slug is auto-generated from name, unique, and regenerated on name change.
- On category deletion, listings keep existing with `category_id = NULL`.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.tenant_base import TenantMixin

if TYPE_CHECKING:
    from app.models.facebook_page import FacebookPage
    from app.models.listing import Listing


class Category(TenantMixin, Base):
    __tablename__ = "category"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    facebook_page_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("facebook_page.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    listings: Mapped[list["Listing"]] = relationship(
        back_populates="category",
        passive_deletes=True,
    )
    facebook_page: Mapped["FacebookPage | None"] = relationship(
        back_populates="categories",
    )

    def __repr__(self) -> str:
        return f"<Category id={self.id} name={self.name!r} slug={self.slug!r}>"
