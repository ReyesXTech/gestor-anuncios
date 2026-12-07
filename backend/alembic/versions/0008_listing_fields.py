"""Fase 1: campos nuevos en listing y provider + 2 valores de enum.

Revision ID: 0008_listing_fields
Revises: 0007_categories
Create Date: 2026-10-07
"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_listing_fields"
down_revision: Union[str, None] = "0007_categories"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enums (PG12+ permite dentro de transacción mientras no se usen)
    op.execute("ALTER TYPE payment_method ADD VALUE IF NOT EXISTS 'eur_cash'")
    op.execute("ALTER TYPE payment_method ADD VALUE IF NOT EXISTS 'zelle'")

    # listing — columnas nuevas
    op.add_column("listing", sa.Column("updated_at", sa.DateTime(timezone=True),
                                       server_default=sa.text("now()"), nullable=False))
    op.add_column("listing", sa.Column("internal_notes", sa.Text(), nullable=True))
    op.add_column("listing", sa.Column("identifier", sa.String(50), nullable=True))
    op.add_column("listing", sa.Column("is_active", sa.Boolean(),
                                       server_default=sa.text("true"), nullable=False))
    op.add_column("listing", sa.Column("price_is_fixed", sa.Boolean(),
                                       server_default=sa.text("false"), nullable=False))
    op.add_column("listing", sa.Column("min_order_quantity", sa.Integer(), nullable=True))
    op.add_column("listing", sa.Column("min_order_unit", sa.String(20), nullable=True))
    op.add_column("listing", sa.Column("pack_size", sa.Integer(), nullable=True))
    op.add_column("listing", sa.Column("commission_value_min", sa.Numeric(18, 2), nullable=True))
    op.add_column("listing", sa.Column("commission_value_max", sa.Numeric(18, 2), nullable=True))
    op.add_column("listing", sa.Column("commission_requires_min_qty", sa.Boolean(),
                                       server_default=sa.text("false"), nullable=False))
    op.add_column("listing", sa.Column("extra_phones",
                                       postgresql.ARRAY(sa.String(12)),
                                       server_default=sa.text("'{}'::varchar[]"),
                                       nullable=False))

    # provider — extra_phones
    op.add_column("provider", sa.Column("extra_phones",
                                        postgresql.ARRAY(sa.String(12)),
                                        server_default=sa.text("'{}'::varchar[]"),
                                        nullable=False))

    # Constraints
    op.create_check_constraint("ck_listing_min_order_quantity_positive", "listing",
        "min_order_quantity IS NULL OR min_order_quantity >= 1")
    op.create_check_constraint("ck_listing_pack_size_positive", "listing",
        "pack_size IS NULL OR pack_size >= 1")
    op.create_check_constraint("ck_listing_commission_range", "listing",
        "(commission_value_min IS NULL AND commission_value_max IS NULL) "
        "OR (commission_value_min IS NOT NULL AND commission_value_max IS NOT NULL "
        "AND commission_value_min <= commission_value_max)")

    # Índices
    # Sale: guardar comisión elegida para auditoría
    op.add_column("sale", sa.Column("commission_value_chosen", sa.Numeric(18, 2), nullable=True))

    op.create_index("ix_listing_is_active", "listing", ["is_active"])
    op.execute(
        "CREATE UNIQUE INDEX uq_listing_provider_identifier "
        "ON listing (provider_id, identifier) WHERE identifier IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_listing_provider_identifier")
    op.drop_column("sale", "commission_value_chosen")
    op.drop_index("ix_listing_is_active", table_name="listing")
    op.drop_constraint("ck_listing_commission_range", "listing", type_="check")
    op.drop_constraint("ck_listing_pack_size_positive", "listing", type_="check")
    op.drop_constraint("ck_listing_min_order_quantity_positive", "listing", type_="check")
    op.drop_column("provider", "extra_phones")
    op.drop_column("listing", "extra_phones")
    op.drop_column("listing", "commission_requires_min_qty")
    op.drop_column("listing", "commission_value_max")
    op.drop_column("listing", "commission_value_min")
    op.drop_column("listing", "pack_size")
    op.drop_column("listing", "min_order_unit")
    op.drop_column("listing", "min_order_quantity")
    op.drop_column("listing", "price_is_fixed")
    op.drop_column("listing", "is_active")
    op.drop_column("listing", "identifier")
    op.drop_column("listing", "internal_notes")
    op.drop_column("listing", "updated_at")
