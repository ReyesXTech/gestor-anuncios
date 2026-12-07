"""Add sale table with collection_status enum.

Revision ID: 0004_sales
Revises: 0003_provider_rates
Create Date: 2026-10-03
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_sales"
down_revision: Union[str, None] = "0003_provider_rates"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE TYPE collection_status AS ENUM ('pending','collected')")

    collection_status = postgresql.ENUM(
        "pending", "collected", name="collection_status", create_type=False
    )
    currency = postgresql.ENUM(
        "CUP", "USD", "MLC", "EUR", name="currency", create_type=False
    )
    commission_type = postgresql.ENUM(
        "percentage", "fixed", name="commission_type", create_type=False
    )
    payment_method = postgresql.ENUM(
        "transfer", "cup_cash", "usd_cash", "mlc",
        name="payment_method", create_type=False,
    )

    op.create_table(
        "sale",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("listing_id", sa.BigInteger(), nullable=True),
        sa.Column("listing_title_snapshot", sa.String(300), nullable=False),
        sa.Column("provider_id_snapshot", sa.BigInteger(), nullable=True),
        sa.Column("provider_name_snapshot", sa.String(200), nullable=True),
        sa.Column("provider_business_name_snapshot", sa.String(200), nullable=True),
        sa.Column("sale_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False,
                  server_default=sa.text("1")),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("price_currency", currency, nullable=False),
        sa.Column("commission_type", commission_type, nullable=False),
        sa.Column("commission_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("commission_currency", currency, nullable=False),
        sa.Column("commission_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("payment_method", payment_method, nullable=True),
        sa.Column("collection_status", collection_status, nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("iso_year", sa.Integer(), nullable=False),
        sa.Column("iso_week", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["listing_id"], ["listing.id"],
            name="fk_sale_listing_id", ondelete="SET NULL",
        ),
        sa.CheckConstraint("quantity >= 1", name="ck_sale_quantity_positive"),
        sa.CheckConstraint("unit_price > 0", name="ck_sale_unit_price_positive"),
        sa.CheckConstraint(
            "commission_value >= 0", name="ck_sale_commission_value_non_negative"
        ),
        sa.CheckConstraint(
            "commission_total >= 0", name="ck_sale_commission_total_non_negative"
        ),
        sa.CheckConstraint(
            "commission_type::text <> 'percentage' OR commission_value <= 100",
            name="ck_sale_percentage_max_100",
        ),
        sa.CheckConstraint(
            "iso_week >= 1 AND iso_week <= 53", name="ck_sale_iso_week_range"
        ),
    )
    op.create_index("ix_sale_listing_id", "sale", ["listing_id"])
    op.create_index("ix_sale_provider_id_snapshot", "sale", ["provider_id_snapshot"])
    op.create_index("ix_sale_sale_date", "sale", ["sale_date"])
    op.create_index("ix_sale_collection_status", "sale", ["collection_status"])
    op.create_index("ix_sale_iso_year", "sale", ["iso_year"])
    op.create_index("ix_sale_iso_week", "sale", ["iso_week"])
    op.create_index("ix_sale_iso_year_week", "sale", ["iso_year", "iso_week"])


def downgrade() -> None:
    op.drop_index("ix_sale_iso_year_week", table_name="sale")
    op.drop_index("ix_sale_iso_week", table_name="sale")
    op.drop_index("ix_sale_iso_year", table_name="sale")
    op.drop_index("ix_sale_collection_status", table_name="sale")
    op.drop_index("ix_sale_sale_date", table_name="sale")
    op.drop_index("ix_sale_provider_id_snapshot", table_name="sale")
    op.drop_index("ix_sale_listing_id", table_name="sale")
    op.drop_table("sale")
    op.execute("DROP TYPE IF EXISTS collection_status")
