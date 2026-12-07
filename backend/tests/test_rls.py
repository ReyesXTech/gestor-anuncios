"""RLS must block raw SQL when no tenant is set."""

from sqlalchemy import text

from app.config import DEFAULT_TENANT_ID
from app.database import SessionLocal
from app.tenant.context import clear_current_tenant, set_current_tenant


def test_app_role_is_not_superuser():
    db = SessionLocal()
    try:
        row = db.execute(
            text(
                "SELECT rolsuper, rolbypassrls FROM pg_roles "
                "WHERE rolname = current_user"
            )
        ).one()
        assert row.rolsuper is False
        assert row.rolbypassrls is False
    finally:
        db.close()


def test_rls_blocks_raw_sql_without_tenant():
    db = SessionLocal()
    try:
        assert db.execute(text("SELECT count(*) FROM category")).scalar() == 0
        assert db.execute(text("SELECT count(*) FROM listing")).scalar() == 0
    finally:
        db.close()


def test_rls_allows_raw_sql_with_tenant():
    set_current_tenant(DEFAULT_TENANT_ID)
    db = SessionLocal()
    try:
        # Migrations seed the default workspace with categories.
        assert db.execute(text("SELECT count(*) FROM category")).scalar() > 0
    finally:
        db.close()
        clear_current_tenant()
