"""Workspace invitations.

Revision ID: 0016_invitations
Revises: 0015_rls
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_invitations"
down_revision: Union[str, None] = "0015_rls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "invitation",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenant.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_user_id",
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
    op.execute(
        "CREATE UNIQUE INDEX uq_invitation_token_hash ON invitation (token_hash)"
    )
    op.create_index("ix_invitation_tenant_id", "invitation", ["tenant_id"])
    op.create_index(
        "ix_invitation_tenant_email", "invitation", ["tenant_id", "email"]
    )


def downgrade() -> None:
    op.drop_index("ix_invitation_tenant_email", table_name="invitation")
    op.drop_index("ix_invitation_tenant_id", table_name="invitation")
    op.execute("DROP INDEX IF EXISTS uq_invitation_token_hash")
    op.drop_table("invitation")
