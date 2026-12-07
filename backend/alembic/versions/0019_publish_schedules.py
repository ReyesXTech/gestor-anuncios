"""Recurring publish schedules.

Revision ID: 0019_publish_schedules
Revises: 0018_publish_jobs
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019_publish_schedules"
down_revision: Union[str, None] = "0018_publish_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "publish_schedule",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenant.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("interval_minutes", sa.Integer(), nullable=False),
        sa.Column(
            "max_items", sa.Integer(), nullable=False, server_default=sa.text("50")
        ),
        sa.Column(
            "dry_run", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_publish_schedule_tenant_id", "publish_schedule", ["tenant_id"]
    )
    op.create_index(
        "ix_publish_schedule_next_run", "publish_schedule", ["is_active", "next_run_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_publish_schedule_next_run", table_name="publish_schedule")
    op.drop_index("ix_publish_schedule_tenant_id", table_name="publish_schedule")
    op.drop_table("publish_schedule")
