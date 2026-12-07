"""PostgreSQL Row-Level Security as a second isolation layer.

Revision ID: 0015_rls
Revises: 0014_multi_tenant
Create Date: 2026-12-07

The application sets `app.tenant_id` per transaction (SET LOCAL). Policies
also accept `app.bypass_rls = 'on'` for maintenance, migrations and tests.
FORCE ROW LEVEL SECURITY makes the policies apply to the table owner too.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0015_rls"
down_revision: Union[str, None] = "0014_multi_tenant"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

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

POLICY = "tenant_isolation"


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f"""
            CREATE POLICY {POLICY} ON "{table}"
            FOR ALL
            USING (
                tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                OR current_setting('app.bypass_rls', true) = 'on'
            )
            WITH CHECK (
                tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                OR current_setting('app.bypass_rls', true) = 'on'
            )
            """
        )


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.execute(f'DROP POLICY IF EXISTS {POLICY} ON "{table}"')
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
