"""Multi-tenant foundation: tenant, users, memberships and tenant_id.

Revision ID: 0014_multi_tenant
Revises: 0013_facebook_pages
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014_multi_tenant"
down_revision: Union[str, None] = "0013_facebook_pages"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_TENANT_ID = "00000000-0000-0000-0000-000000000001"

TENANT_TABLES = [
    "category",
    "exchange_rate",
    "facebook_page",
    "image",
    "listing",
    "listing_commission_rate",
    "listing_variant",
    "provider",
    "provider_asset",
    "provider_voucher",
    "sale",
    "setting",
]


def upgrade() -> None:
    # --------------------------------------------------------------
    # Tenant + auth tables
    # --------------------------------------------------------------
    op.create_table(
        "tenant",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default=sa.text("'active'")
        ),
        sa.Column(
            "plan_code", sa.String(20), nullable=False, server_default=sa.text("'local'")
        ),
        sa.Column(
            "timezone",
            sa.String(60),
            nullable=False,
            server_default=sa.text("'America/Havana'"),
        ),
        sa.Column(
            "currency", sa.String(10), nullable=False, server_default=sa.text("'USD'")
        ),
        sa.Column(
            "limits_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.execute("CREATE UNIQUE INDEX uq_tenant_slug ON tenant (slug)")
    op.execute(
        f"INSERT INTO tenant "
        f"(id, name, slug, status, plan_code, timezone, currency) "
        f"VALUES ('{DEFAULT_TENANT_ID}', 'Local', 'local', 'active', "
        f"'local', 'America/Havana', 'USD')"
    )

    op.create_table(
        "app_user",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("CREATE UNIQUE INDEX uq_user_email_ci ON app_user (LOWER(email))")

    op.create_table(
        "membership",
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenant.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "role", sa.String(20), nullable=False, server_default=sa.text("'operator'")
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_membership_user_id", "membership", ["user_id"])

    op.create_table(
        "refresh_token",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenant.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.Column("ip", sa.String(64), nullable=True),
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_refresh_token_hash ON refresh_token (token_hash)"
    )
    op.create_index("ix_refresh_token_user_id", "refresh_token", ["user_id"])
    op.create_index("ix_refresh_token_tenant_id", "refresh_token", ["tenant_id"])

    op.create_table(
        "tenant_api_key",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenant.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("prefix", sa.String(12), nullable=False),
        sa.Column(
            "scopes",
            sa.String(200),
            nullable=False,
            server_default=sa.text("'publishable:read'"),
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_tenant_api_key_hash ON tenant_api_key (key_hash)"
    )
    op.create_index("ix_tenant_api_key_tenant_id", "tenant_api_key", ["tenant_id"])

    # --------------------------------------------------------------
    # Add tenant_id to every business table, backfill and set NOT NULL
    # --------------------------------------------------------------
    for table in TENANT_TABLES:
        op.add_column(
            table,
            sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
        op.execute(
            f'UPDATE "{table}" SET tenant_id = \'{DEFAULT_TENANT_ID}\' '
            f"WHERE tenant_id IS NULL"
        )
        op.alter_column(table, "tenant_id", nullable=False)
        op.create_foreign_key(
            f"fk_{table}_tenant_id",
            table,
            "tenant",
            ["tenant_id"],
            ["id"],
            ondelete="CASCADE",
        )
        if table not in ("setting", "exchange_rate"):
            op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])

    # --------------------------------------------------------------
    # Composite primary keys for settings / exchange rates
    # --------------------------------------------------------------
    op.drop_constraint("setting_pkey", "setting", type_="primary")
    op.create_primary_key("setting_pkey", "setting", ["tenant_id", "key"])

    op.drop_constraint("exchange_rate_pkey", "exchange_rate", type_="primary")
    op.create_primary_key(
        "exchange_rate_pkey", "exchange_rate", ["tenant_id", "currency"]
    )

    # --------------------------------------------------------------
    # Recreate unique indexes with tenant scope
    # --------------------------------------------------------------
    op.execute("DROP INDEX IF EXISTS uq_category_name_ci")
    op.execute("DROP INDEX IF EXISTS uq_category_slug")
    op.execute(
        "CREATE UNIQUE INDEX uq_category_name_ci "
        "ON category (tenant_id, LOWER(name))"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_category_slug ON category (tenant_id, slug)"
    )

    op.execute("DROP INDEX IF EXISTS uq_facebook_page_name_ci")
    op.execute("DROP INDEX IF EXISTS uq_facebook_page_default")
    op.execute(
        "CREATE UNIQUE INDEX uq_facebook_page_name_ci "
        "ON facebook_page (tenant_id, LOWER(name))"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_facebook_page_default "
        "ON facebook_page (tenant_id) WHERE is_default"
    )

    op.execute("DROP INDEX IF EXISTS uq_listing_provider_identifier")
    op.execute(
        "CREATE UNIQUE INDEX uq_listing_provider_identifier "
        "ON listing (tenant_id, provider_id, identifier) "
        "WHERE identifier IS NOT NULL"
    )


def downgrade() -> None:
    # Restore original unique indexes.
    op.execute("DROP INDEX IF EXISTS uq_listing_provider_identifier")
    op.execute(
        "CREATE UNIQUE INDEX uq_listing_provider_identifier "
        "ON listing (provider_id, identifier) WHERE identifier IS NOT NULL"
    )

    op.execute("DROP INDEX IF EXISTS uq_facebook_page_default")
    op.execute("DROP INDEX IF EXISTS uq_facebook_page_name_ci")
    op.execute(
        "CREATE UNIQUE INDEX uq_facebook_page_name_ci "
        "ON facebook_page (LOWER(name))"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_facebook_page_default "
        "ON facebook_page (is_default) WHERE is_default"
    )

    op.execute("DROP INDEX IF EXISTS uq_category_name_ci")
    op.execute("DROP INDEX IF EXISTS uq_category_slug")
    op.execute(
        "CREATE UNIQUE INDEX uq_category_name_ci ON category (LOWER(name))"
    )
    op.execute("CREATE UNIQUE INDEX uq_category_slug ON category (slug)")

    # Restore single-column primary keys.
    op.drop_constraint("exchange_rate_pkey", "exchange_rate", type_="primary")
    op.create_primary_key("exchange_rate_pkey", "exchange_rate", ["currency"])
    op.drop_constraint("setting_pkey", "setting", type_="primary")
    op.create_primary_key("setting_pkey", "setting", ["key"])

    for table in reversed(TENANT_TABLES):
        if table not in ("setting", "exchange_rate"):
            op.drop_index(f"ix_{table}_tenant_id", table_name=table)
        op.drop_constraint(f"fk_{table}_tenant_id", table, type_="foreignkey")
        op.drop_column(table, "tenant_id")

    op.drop_table("tenant_api_key")
    op.drop_table("refresh_token")
    op.drop_index("ix_membership_user_id", table_name="membership")
    op.drop_table("membership")
    op.drop_index("uq_user_email_ci", table_name="app_user")
    op.drop_table("app_user")
    op.execute("DROP INDEX IF EXISTS uq_tenant_slug")
    op.drop_table("tenant")
