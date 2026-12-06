"""Add retail_price to listing.

Revision ID: 0006_listing_retail_price
Revises: 0005_sale_base_price
Create Date: 2026-10-03
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_listing_retail_price"
down_revision: Union[str, None] = "0005_sale_base_price"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "listing",
        sa.Column("retail_price", sa.Numeric(18, 2), nullable=True),
    )
    op.create_check_constraint(
        "ck_listing_retail_price_positive",
        "listing",
        "retail_price IS NULL OR retail_price > 0",
    )
    op.create_check_constraint(
        "ck_listing_retail_price_min_price",
        "listing",
        "retail_price IS NULL OR retail_price >= price",
    )


def downgrade() -> None:
    op.drop_constraint("ck_listing_retail_price_min_price", "listing", type_="check")
    op.drop_constraint("ck_listing_retail_price_positive", "listing", type_="check")
    op.drop_column("listing", "retail_price")
