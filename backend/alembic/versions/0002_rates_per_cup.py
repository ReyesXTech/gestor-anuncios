"""Rename units_per_usd to cup_per_unit (CUP becomes the pivot).

Revision ID: 0002_rates_per_cup
Revises: 0001_initial
Create Date: 2026-10-02
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0002_rates_per_cup"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE exchange_rate RENAME COLUMN units_per_usd TO cup_per_unit"
    )
    op.execute(
        "ALTER TABLE exchange_rate "
        "DROP CONSTRAINT IF EXISTS ck_exchange_rate_units_positive"
    )
    op.execute(
        "ALTER TABLE exchange_rate "
        "ADD CONSTRAINT ck_exchange_rate_cup_per_unit_positive "
        "CHECK (cup_per_unit IS NULL OR cup_per_unit > 0)"
    )
    op.execute("UPDATE exchange_rate SET cup_per_unit = NULL")
    op.execute("UPDATE exchange_rate SET cup_per_unit = 1 WHERE currency = 'CUP'")


def downgrade() -> None:
    op.execute(
        "ALTER TABLE exchange_rate RENAME COLUMN cup_per_unit TO units_per_usd"
    )
    op.execute(
        "ALTER TABLE exchange_rate "
        "DROP CONSTRAINT IF EXISTS ck_exchange_rate_cup_per_unit_positive"
    )
    op.execute(
        "ALTER TABLE exchange_rate "
        "ADD CONSTRAINT ck_exchange_rate_units_positive "
        "CHECK (units_per_usd IS NULL OR units_per_usd > 0)"
    )
    op.execute("UPDATE exchange_rate SET units_per_usd = NULL")
    op.execute("UPDATE exchange_rate SET units_per_usd = 1 WHERE currency = 'USD'")
