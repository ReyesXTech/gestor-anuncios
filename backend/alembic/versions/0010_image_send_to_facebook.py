"""Add send_to_facebook flag to image.

Revision ID: 0010_image_send_to_facebook
Revises: 0009_multi_asset
Create Date: 2026-10-08
"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "0010_image_send_to_facebook"
down_revision: Union[str, None] = "0009_multi_asset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("image", sa.Column(
        "send_to_facebook", sa.Boolean(),
        server_default=sa.text("true"), nullable=False,
    ))


def downgrade() -> None:
    op.drop_column("image", "send_to_facebook")
