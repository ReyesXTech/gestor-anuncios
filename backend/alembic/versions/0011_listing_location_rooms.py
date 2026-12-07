"""Add ubicacion, planta, num_cuartos to listing.

Revision ID: 0011_listing_location_rooms
Revises: 0010_image_send_to_facebook
Create Date: 2026-10-12
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_listing_location_rooms"
down_revision: Union[str, None] = "0010_image_send_to_facebook"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE TYPE planta_type AS ENUM "
        "('bajos','altos','biplanta','triplanta','otro')"
    )
    planta_enum = postgresql.ENUM(
        "bajos", "altos", "biplanta", "triplanta", "otro",
        name="planta_type", create_type=False,
    )

    op.add_column("listing", sa.Column("ubicacion", sa.String(200), nullable=True))
    op.add_column("listing", sa.Column("planta", planta_enum, nullable=True))
    op.add_column("listing", sa.Column("num_cuartos", sa.Integer(), nullable=True))

    op.create_index("ix_listing_ubicacion", "listing", ["ubicacion"])
    op.create_index("ix_listing_planta", "listing", ["planta"])
    op.create_index("ix_listing_num_cuartos", "listing", ["num_cuartos"])

    op.create_check_constraint(
        "ck_listing_num_cuartos_non_negative",
        "listing",
        "num_cuartos IS NULL OR num_cuartos >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_listing_num_cuartos_non_negative", "listing", type_="check")
    op.drop_index("ix_listing_num_cuartos", table_name="listing")
    op.drop_index("ix_listing_planta", table_name="listing")
    op.drop_index("ix_listing_ubicacion", table_name="listing")
    op.drop_column("listing", "num_cuartos")
    op.drop_column("listing", "planta")
    op.drop_column("listing", "ubicacion")
    op.execute("DROP TYPE IF EXISTS planta_type")
