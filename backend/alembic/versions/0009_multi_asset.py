"""Fase 2: multi-voucher, proveedor comunidad, comisiones por moneda, variantes.

Revision ID: 0009_multi_asset
Revises: 0008_listing_fields
Create Date: 2026-10-07
"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_multi_asset"
down_revision: Union[str, None] = "0008_listing_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    currency_enum = postgresql.ENUM(
        "CUP", "USD", "MLC", "EUR", name="currency", create_type=False
    )
    commission_type_enum = postgresql.ENUM(
        "percentage", "fixed", name="commission_type", create_type=False
    )

    # Asegurar commission_value_chosen en sale (por si Fase 1 no lo aplicó)
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='sale' AND column_name='commission_value_chosen'
            ) THEN
                ALTER TABLE sale ADD COLUMN commission_value_chosen NUMERIC(18,2);
            END IF;
        END$$;
    """)

    # 1. provider.is_community
    op.add_column("provider", sa.Column(
        "is_community", sa.Boolean(),
        server_default=sa.text("false"), nullable=False,
    ))

    # 2. provider_voucher
    op.create_table(
        "provider_voucher",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("provider_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["provider.id"],
                                name="fk_provider_voucher_provider_id",
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["category.id"],
                                name="fk_provider_voucher_category_id",
                                ondelete="SET NULL"),
    )
    op.create_index("ix_provider_voucher_provider_id",
                    "provider_voucher", ["provider_id"])

    # Migrar payment_voucher actual → provider_voucher
    op.execute("""
        INSERT INTO provider_voucher (provider_id, name, content, sort_order)
        SELECT id, 'VALE GENERAL', payment_voucher, 0
        FROM provider
        WHERE payment_voucher IS NOT NULL AND payment_voucher != ''
    """)

    # 3. provider_asset
    op.create_table(
        "provider_asset",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("provider_id", sa.BigInteger(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("messaging_list", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["provider_id"], ["provider.id"],
                                name="fk_provider_asset_provider_id",
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["category.id"],
                                name="fk_provider_asset_category_id",
                                ondelete="CASCADE"),
        sa.UniqueConstraint("provider_id", "category_id",
                            name="uq_provider_asset_provider_category"),
    )
    op.create_index("ix_provider_asset_provider_id",
                    "provider_asset", ["provider_id"])

    # 4. listing_commission_rate
    op.create_table(
        "listing_commission_rate",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("listing_id", sa.BigInteger(), nullable=False),
        sa.Column("currency", currency_enum, nullable=False),
        sa.Column("commission_type", commission_type_enum, nullable=False),
        sa.Column("commission_value", sa.Numeric(18, 2), nullable=False),
        sa.ForeignKeyConstraint(["listing_id"], ["listing.id"],
                                name="fk_listing_commission_rate_listing_id",
                                ondelete="CASCADE"),
        sa.UniqueConstraint("listing_id", "currency",
                            name="uq_listing_commission_rate_listing_currency"),
        sa.CheckConstraint("commission_value >= 0",
                           name="ck_lcr_value_non_negative"),
    )
    op.create_index("ix_lcr_listing_id",
                    "listing_commission_rate", ["listing_id"])

    # 5. listing_variant
    op.create_table(
        "listing_variant",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("listing_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("price", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", currency_enum, nullable=False),
        sa.Column("stock", sa.Integer(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["listing_id"], ["listing.id"],
                                name="fk_listing_variant_listing_id",
                                ondelete="CASCADE"),
        sa.CheckConstraint("price > 0", name="ck_listing_variant_price_positive"),
        sa.CheckConstraint("stock IS NULL OR stock >= 0",
                           name="ck_listing_variant_stock_non_negative"),
    )
    op.create_index("ix_listing_variant_listing_id",
                    "listing_variant", ["listing_id"])

    # 6. sale: variant_id + variant_name_snapshot
    op.add_column("sale", sa.Column("variant_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "fk_sale_variant_id", "sale", "listing_variant",
        ["variant_id"], ["id"], ondelete="SET NULL",
    )
    op.add_column("sale", sa.Column(
        "variant_name_snapshot", sa.String(120), nullable=True,
    ))


def downgrade() -> None:
    op.drop_constraint("fk_sale_variant_id", "sale", type_="foreignkey")
    op.drop_column("sale", "variant_name_snapshot")
    op.drop_column("sale", "variant_id")

    op.drop_index("ix_listing_variant_listing_id", table_name="listing_variant")
    op.drop_table("listing_variant")

    op.drop_index("ix_lcr_listing_id", table_name="listing_commission_rate")
    op.drop_table("listing_commission_rate")

    op.drop_index("ix_provider_asset_provider_id", table_name="provider_asset")
    op.drop_table("provider_asset")

    op.drop_index("ix_provider_voucher_provider_id", table_name="provider_voucher")
    op.drop_table("provider_voucher")

    op.drop_column("provider", "is_community")
