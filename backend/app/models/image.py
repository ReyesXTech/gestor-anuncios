from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.tenant_base import TenantMixin

if TYPE_CHECKING:
    from app.models.listing import Listing


class Image(TenantMixin, Base):
    __tablename__ = "image"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("listing.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    send_to_facebook: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )

    listing: Mapped["Listing"] = relationship(back_populates="images")

    def __repr__(self) -> str:
        return f"<Image id={self.id} sort_order={self.sort_order} path={self.relative_path!r}>"