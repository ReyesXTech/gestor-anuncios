"""Add own commission to listing_variant.

Revision ID: 0012_variant_commission
Revises: 0011_listing_location_rooms
"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_variant_commission"
down_revision: Union[str, None] = "0011_listing_location_rooms"
branch_labels = None
depends_on = None


def upgrade() -> None:
    currency_enum = postgresql.ENUM(
        "CUP", "USD", "MLC", "EUR", name="currency", create_type=False
    )
    commission_type_enum = postgresql.ENUM(
        "percentage", "fixed", name="commission_type", create_type=False
    )

    op.add_column("listing_variant", sa.Column("commission_type", commission_type_enum, nullable=True))
    op.add_column("listing_variant", sa.Column("commission_value", sa.Numeric(18, 2), nullable=True))
    op.add_column("listing_variant", sa.Column("commission_currency", currency_enum, nullable=True))

    op.create_check_constraint(
        "ck_listing_variant_commission_consistent",
        "listing_variant",
        "(commission_type IS NULL AND commission_value IS NULL AND commission_currency IS NULL) "
        "OR (commission_type IS NOT NULL AND commission_value IS NOT NULL "
        "AND commission_currency IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_listing_variant_commission_value_non_negative",
        "listing_variant",
        "commission_value IS NULL OR commission_value >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_listing_variant_commission_value_non_negative", "listing_variant", type_="check")
    op.drop_constraint("ck_listing_variant_commission_consistent", "listing_variant", type_="check")
    op.drop_column("listing_variant", "commission_currency")
    op.drop_column("listing_variant", "commission_value")
    op.drop_column("listing_variant", "commission_type")
