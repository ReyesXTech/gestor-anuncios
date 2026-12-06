from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, func
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.enums import Currency


CurrencyEnum = PgEnum(
    Currency,
    name="currency",
    create_type=False,
    values_callable=lambda x: [e.value for e in x],
)


class ExchangeRate(Base):
    """One row per supported currency.

    `cup_per_unit` = how many CUP equal 1 unit of this currency.
    CUP is fixed to 1 and not editable. The rest start as NULL until
    the user configures them.
    """

    __tablename__ = "exchange_rate"

    currency: Mapped[Currency] = mapped_column(CurrencyEnum, primary_key=True)
    cup_per_unit: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<ExchangeRate {self.currency} = {self.cup_per_unit} CUP>"
