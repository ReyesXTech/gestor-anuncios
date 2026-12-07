"""Publish jobs, worker heartbeat and superadmin flag.

Revision ID: 0018_publish_jobs
Revises: 0017_audit_log
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018_publish_jobs"
down_revision: Union[str, None] = "0017_audit_log"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "app_user",
        sa.Column(
            "is_superadmin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    op.create_table(
        "publish_job",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenant.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default=sa.text("'queued'")
        ),
        sa.Column(
            "mode", sa.String(20), nullable=False, server_default=sa.text("'manual'")
        ),
        sa.Column(
            "dry_run", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "requested_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("worker_id", sa.String(100), nullable=True),
        sa.Column("total", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("succeeded", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_publish_job_tenant_id", "publish_job", ["tenant_id"])
    op.create_index(
        "ix_publish_job_status_created", "publish_job", ["status", "created_at"]
    )
    # At most one job running in the whole server = one Chrome.
    op.execute(
        "CREATE UNIQUE INDEX uq_publish_job_one_running "
        "ON publish_job ((status)) WHERE status = 'running'"
    )

    op.create_table(
        "publish_job_item",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "job_id",
            sa.BigInteger(),
            sa.ForeignKey("publish_job.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenant.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "listing_id",
            sa.BigInteger(),
            sa.ForeignKey("listing.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "page_id",
            sa.BigInteger(),
            sa.ForeignKey("facebook_page.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("page_name", sa.String(200), nullable=False),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default=sa.text("'queued'")
        ),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("external_url", sa.String(500), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_publish_job_item_job_id", "publish_job_item", ["job_id"])
    op.create_index("ix_publish_job_item_tenant_id", "publish_job_item", ["tenant_id"])

    op.create_table(
        "worker_heartbeat",
        sa.Column("worker_id", sa.String(100), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("current_tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("current_job_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("chrome_pid", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("worker_heartbeat")
    op.drop_index("ix_publish_job_item_tenant_id", table_name="publish_job_item")
    op.drop_index("ix_publish_job_item_job_id", table_name="publish_job_item")
    op.drop_table("publish_job_item")
    op.execute("DROP INDEX IF EXISTS uq_publish_job_one_running")
    op.drop_index("ix_publish_job_status_created", table_name="publish_job")
    op.drop_index("ix_publish_job_tenant_id", table_name="publish_job")
    op.drop_table("publish_job")
    op.drop_column("app_user", "is_superadmin")
