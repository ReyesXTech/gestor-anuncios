"""Shared domain enumerations.

Uses `str, enum.Enum` so Pydantic serializes them directly to strings
in JSON and SQLAlchemy maps them to Postgres ENUM using the textual
value (not the member name).
"""

import enum


class Currency(str, enum.Enum):
    CUP = "CUP"
    USD = "USD"
    MLC = "MLC"
    EUR = "EUR"


class CommissionType(str, enum.Enum):
    percentage = "percentage"
    fixed = "fixed"


class PaymentMethod(str, enum.Enum):
    transfer = "transfer"
    cup_cash = "cup_cash"
    usd_cash = "usd_cash"
    mlc = "mlc"
    eur_cash = "eur_cash"
    zelle = "zelle"


class CollectionStatus(str, enum.Enum):
    pending = "pending"
    collected = "collected"


class PlantaType(str, enum.Enum):
    bajos = "bajos"
    altos = "altos"
    biplanta = "biplanta"
    triplanta = "triplanta"
    otro = "otro"
