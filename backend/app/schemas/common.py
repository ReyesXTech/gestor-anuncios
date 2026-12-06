"""Shared Pydantic config and enums re-export."""

from pydantic import BaseModel, ConfigDict

from app.enums import CommissionType, Currency, PaymentMethod


class OrmBase(BaseModel):
    """Base model that reads attributes from SQLAlchemy objects."""

    model_config = ConfigDict(from_attributes=True)


__all__ = ["OrmBase", "Currency", "CommissionType", "PaymentMethod"]
