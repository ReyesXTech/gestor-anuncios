"""Initial migration: enums, tables, indexes and seed.

Revision ID: 0001_initial
Revises:
Create Date: 2026-10-02
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1) Postgres extensions
    # ------------------------------------------------------------------
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")

    # IMMUTABLE wrapper for unaccent. Needed because unaccent() is STABLE
    # and Postgres disallows indexes on non-IMMUTABLE functions.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.immutable_unaccent(text)
        RETURNS text
        LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $$ SELECT public.unaccent('public.unaccent', $1) $$
        """
    )

    # ------------------------------------------------------------------
    # 2) ENUM types
    # ------------------------------------------------------------------
    currency = postgresql.ENUM(
        "CUP", "USD", "MLC", "EUR", name="currency", create_type=False
    )
    commission_type = postgresql.ENUM(
        "percentage", "fixed", name="commission_type", create_type=False
    )
    payment_method = postgresql.ENUM(
        "transfer",
        "cup_cash",
        "usd_cash",
        "mlc",
        name="payment_method",
        create_type=False,
    )

    op.execute("CREATE TYPE currency AS ENUM ('CUP','USD','MLC','EUR')")
    op.execute("CREATE TYPE commission_type AS ENUM ('percentage','fixed')")
    op.execute(
        "CREATE TYPE payment_method AS ENUM "
        "('transfer','cup_cash','usd_cash','mlc')"
    )

    # ------------------------------------------------------------------
    # 3) Tables
    # ------------------------------------------------------------------
    op.create_table(
        "provider",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("business_name", sa.String(200), nullable=True),
        sa.Column("phone", sa.String(12), nullable=False),
        sa.Column("business_hours", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("payment_voucher", sa.Text(), nullable=True),
        sa.Column("messaging_list", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_provider_name", "provider", ["name"])

    op.create_table(
        "listing",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(18, 2), nullable=False),
        sa.Column("price_currency", currency, nullable=False),
        sa.Column("contact_phone", sa.String(12), nullable=False),
        sa.Column("provider_id", sa.BigInteger(), nullable=True),
        sa.Column("commission_type", commission_type, nullable=True),
        sa.Column("commission_value", sa.Numeric(18, 2), nullable=True),
        sa.Column("commission_currency", currency, nullable=True),
        sa.Column("native_profit", sa.Numeric(18, 2), nullable=True),
        sa.Column(
            "payment_methods",
            postgresql.ARRAY(payment_method),
            nullable=False,
            server_default=sa.text("'{}'::payment_method[]"),
        ),
        sa.Column(
            "has_messaging",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "messaging_included",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("messaging_list", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["provider_id"],
            ["provider.id"],
            name="fk_listing_provider_id",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint("price > 0", name="ck_listing_price_positive"),
        sa.CheckConstraint(
            "commission_value IS NULL OR commission_value >= 0",
            name="ck_listing_commission_value_non_negative",
        ),
        sa.CheckConstraint(
            "(commission_type IS NULL AND commission_value IS NULL AND commission_currency IS NULL) "
            "OR (commission_type IS NOT NULL AND commission_value IS NOT NULL AND commission_currency IS NOT NULL)",
            name="ck_listing_commission_consistent",
        ),
        sa.CheckConstraint(
            "commission_type IS NULL OR commission_type::text <> 'percentage' OR commission_value <= 100",
            name="ck_listing_percentage_max_100",
        ),
    )
    op.create_index("ix_listing_provider_id", "listing", ["provider_id"])
    op.create_index("ix_listing_price", "listing", ["price"])
    op.create_index("ix_listing_native_profit", "listing", ["native_profit"])
    op.create_index("ix_listing_price_currency", "listing", ["price_currency"])
    op.create_index(
        "ix_listing_commission_currency", "listing", ["commission_currency"]
    )
    op.create_index("ix_listing_created_at", "listing", ["created_at"])

    op.execute(
        """
        CREATE INDEX ix_listing_title_trgm
        ON listing
        USING gin (public.immutable_unaccent(lower(title)) gin_trgm_ops)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_listing_description_trgm
        ON listing
        USING gin (public.immutable_unaccent(lower(description)) gin_trgm_ops)
        """
    )
    op.execute(
        "CREATE INDEX ix_listing_payment_methods_gin "
        "ON listing USING gin (payment_methods)"
    )

    op.create_table(
        "image",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("listing_id", sa.BigInteger(), nullable=False),
        sa.Column("relative_path", sa.String(500), nullable=False),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.ForeignKeyConstraint(
            ["listing_id"],
            ["listing.id"],
            name="fk_image_listing_id",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_image_listing_id", "image", ["listing_id"])
    op.create_index(
        "ix_image_listing_sort_order", "image", ["listing_id", "sort_order"]
    )

    op.create_table(
        "exchange_rate",
        sa.Column("currency", currency, primary_key=True),
        sa.Column("units_per_usd", sa.Numeric(18, 6), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "units_per_usd IS NULL OR units_per_usd > 0",
            name="ck_exchange_rate_units_positive",
        ),
    )

    op.create_table(
        "setting",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
    )

    # ------------------------------------------------------------------
    # 4) Seed
    # ------------------------------------------------------------------
    op.execute(
        "INSERT INTO exchange_rate (currency, units_per_usd) VALUES "
        "('USD', 1), ('CUP', NULL), ('MLC', NULL), ('EUR', NULL)"
    )
    op.execute(
        "INSERT INTO setting (key, value) VALUES ('base_currency', 'USD')"
    )


def downgrade() -> None:
    op.drop_table("setting")
    op.drop_table("exchange_rate")
    op.drop_index("ix_image_listing_sort_order", table_name="image")
    op.drop_index("ix_image_listing_id", table_name="image")
    op.drop_table("image")
    op.execute("DROP INDEX IF EXISTS ix_listing_payment_methods_gin")
    op.execute("DROP INDEX IF EXISTS ix_listing_description_trgm")
    op.execute("DROP INDEX IF EXISTS ix_listing_title_trgm")
    op.drop_index("ix_listing_created_at", table_name="listing")
    op.drop_index("ix_listing_commission_currency", table_name="listing")
    op.drop_index("ix_listing_price_currency", table_name="listing")
    op.drop_index("ix_listing_native_profit", table_name="listing")
    op.drop_index("ix_listing_price", table_name="listing")
    op.drop_index("ix_listing_provider_id", table_name="listing")
    op.drop_table("listing")
    op.drop_index("ix_provider_name", table_name="provider")
    op.drop_table("provider")
    op.execute("DROP TYPE IF EXISTS payment_method")
    op.execute("DROP TYPE IF EXISTS commission_type")
    op.execute("DROP TYPE IF EXISTS currency")
    op.execute("DROP FUNCTION IF EXISTS public.immutable_unaccent(text)")