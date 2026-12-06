"""Add category table and listing.category_id.

Revision ID: 0007_categories
Revises: 0006_listing_retail_price
Create Date: 2026-10-04
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_categories"
down_revision: Union[str, None] = "0006_listing_retail_price"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


SEED = [
    # (name, slug, color, sort_order)
    ("Electrónica", "electronica", "#1e88e5", 10),
    ("Ropa", "ropa", "#64b5f6", 20),
    ("Hogar", "hogar", "#66bb6a", 30),
    ("Deportes", "deportes", "#ffb74d", 40),
    ("Belleza", "belleza", "#ec407a", 50),
    ("Juguetes", "juguetes", "#ab47bc", 60),
    ("Alimentos", "alimentos", "#ff7043", 70),
    ("Otros", "otros", "#90a4ae", 100),
]


def upgrade() -> None:
    # ---- table category ----
    op.create_table(
        "category",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("color", sa.String(7), nullable=True),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "color IS NULL OR color ~ '^#[0-9a-fA-F]{6}$'",
            name="ck_category_color_format",
        ),
    )

    op.execute(
        "CREATE UNIQUE INDEX uq_category_name_ci ON category (LOWER(name))"
    )
    op.execute("CREATE UNIQUE INDEX uq_category_slug ON category (slug)")
    op.create_index(
        "ix_category_sort_order", "category", ["sort_order", "name"]
    )

    # ---- column on listing ----
    op.add_column(
        "listing", sa.Column("category_id", sa.BigInteger(), nullable=True)
    )
    op.create_foreign_key(
        "fk_listing_category_id",
        "listing",
        "category",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_listing_category_id", "listing", ["category_id"])

    # ---- contact_phone nullable ----
    op.alter_column(
        "listing",
        "contact_phone",
        existing_type=sa.String(12),
        nullable=True,
    )

    # ---- seed ----
    for name, slug, color, sort_order in SEED:
        op.execute(
            sa.text(
                "INSERT INTO category (name, slug, color, sort_order) "
                "VALUES (:name, :slug, :color, :so)"
            ).bindparams(name=name, slug=slug, color=color, so=sort_order)
        )


def downgrade() -> None:
    # Restore contact_phone NOT NULL. This can fail if any row has NULL;
    # we accept that: the user chose to allow nulls, so rolling back must
    # first backfill manually.
    op.alter_column(
        "listing",
        "contact_phone",
        existing_type=sa.String(12),
        nullable=False,
    )
    op.drop_index("ix_listing_category_id", table_name="listing")
    op.drop_constraint("fk_listing_category_id", "listing", type_="foreignkey")
    op.drop_column("listing", "category_id")
    op.drop_index("ix_category_sort_order", table_name="category")
    op.execute("DROP INDEX IF EXISTS uq_category_slug")
    op.execute("DROP INDEX IF EXISTS uq_category_name_ci")
    op.drop_table("category")
