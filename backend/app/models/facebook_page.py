"""Facebook page configured by the user.

The page name must match exactly what Facebook shows, because Pydoll uses it
to navigate to the page before publishing. A category can point to one page;
if it doesn't, the active default page is used (if any).
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.tenant_base import TenantMixin

if TYPE_CHECKING:
    from app.models.category import Category


class FacebookPage(TenantMixin, Base):
    __tablename__ = "facebook_page"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    categories: Mapped[list["Category"]] = relationship(
        back_populates="facebook_page",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<FacebookPage id={self.id} name={self.name!r}>"
