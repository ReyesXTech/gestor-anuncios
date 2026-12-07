"""Add per-currency rate overrides to provider.

Revision ID: 0003_provider_rates
Revises: 0002_rates_per_cup
Create Date: 2026-10-03
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_provider_rates"
down_revision: Union[str, None] = "0002_rates_per_cup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "provider",
        sa.Column("cup_per_usd_override", sa.Numeric(18, 6), nullable=True),
    )
    op.add_column(
        "provider",
        sa.Column("cup_per_mlc_override", sa.Numeric(18, 6), nullable=True),
    )
    op.add_column(
        "provider",
        sa.Column("cup_per_eur_override", sa.Numeric(18, 6), nullable=True),
    )
    op.create_check_constraint(
        "ck_provider_cup_per_usd_override_positive",
        "provider",
        "cup_per_usd_override IS NULL OR cup_per_usd_override > 0",
    )
    op.create_check_constraint(
        "ck_provider_cup_per_mlc_override_positive",
        "provider",
        "cup_per_mlc_override IS NULL OR cup_per_mlc_override > 0",
    )
    op.create_check_constraint(
        "ck_provider_cup_per_eur_override_positive",
        "provider",
        "cup_per_eur_override IS NULL OR cup_per_eur_override > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_provider_cup_per_eur_override_positive", "provider", type_="check"
    )
    op.drop_constraint(
        "ck_provider_cup_per_mlc_override_positive", "provider", type_="check"
    )
    op.drop_constraint(
        "ck_provider_cup_per_usd_override_positive", "provider", type_="check"
    )
    op.drop_column("provider", "cup_per_eur_override")
    op.drop_column("provider", "cup_per_mlc_override")
    op.drop_column("provider", "cup_per_usd_override")
