"""Add base_unit_price_snapshot to sale.

Revision ID: 0005_sale_base_price
Revises: 0004_sales
Create Date: 2026-10-03
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_sale_base_price"
down_revision: Union[str, None] = "0004_sales"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "sale",
        sa.Column("base_unit_price_snapshot", sa.Numeric(18, 2), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("sale", "base_unit_price_snapshot")
