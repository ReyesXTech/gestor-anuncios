"""Add facebook_page and category.facebook_page_id.

Revision ID: 0013_facebook_pages
Revises: 0012_variant_commission
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013_facebook_pages"
down_revision: Union[str, None] = "0012_variant_commission"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "facebook_page",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column(
            "is_default",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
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
    )

    # Name is unique case-insensitively.
    op.execute(
        "CREATE UNIQUE INDEX uq_facebook_page_name_ci "
        "ON facebook_page (LOWER(name))"
    )
    # At most one default page.
    op.execute(
        "CREATE UNIQUE INDEX uq_facebook_page_default "
        "ON facebook_page (is_default) WHERE is_default"
    )
    op.create_index(
        "ix_facebook_page_sort_order",
        "facebook_page",
        ["sort_order", "name"],
    )

    op.add_column(
        "category",
        sa.Column("facebook_page_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_category_facebook_page_id",
        "category",
        "facebook_page",
        ["facebook_page_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_category_facebook_page_id",
        "category",
        ["facebook_page_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_category_facebook_page_id", table_name="category")
    op.drop_constraint(
        "fk_category_facebook_page_id", "category", type_="foreignkey"
    )
    op.drop_column("category", "facebook_page_id")

    op.drop_index("ix_facebook_page_sort_order", table_name="facebook_page")
    op.execute("DROP INDEX IF EXISTS uq_facebook_page_default")
    op.execute("DROP INDEX IF EXISTS uq_facebook_page_name_ci")
    op.drop_table("facebook_page")
