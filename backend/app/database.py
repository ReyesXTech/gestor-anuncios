from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker, with_loader_criteria

from app.config import settings
from app.tenant.context import (
    CrossTenantWrite,
    TenantNotResolved,
    TenantScoped,
    current_tenant_id,
)

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


@event.listens_for(Session, "after_begin")
def _set_rls_tenant(session, transaction, connection):
    """Set app.tenant_id inside the transaction (RLS second layer).

    `set_config(..., true)` is local to the transaction, so pooled
    connections never leak the previous request's tenant.
    """
    tenant_id = current_tenant_id()
    if tenant_id is not None:
        connection.exec_driver_sql(
            "SELECT set_config('app.tenant_id', %s, true)",
            (str(tenant_id),),
        )


@event.listens_for(Session, "do_orm_execute")
def _apply_tenant_filter(execute_state):
    """Apply tenant_id criteria to every ORM SELECT (fail closed).

    Use `execution_options(include_all_tenants=True)` only in migrations,
    seeds or system jobs, with a comment explaining why.
    """
    if not execute_state.is_select:
        return
    if execute_state.execution_options.get("include_all_tenants"):
        return

    tenant_id = current_tenant_id()

    # If there is no tenant, scoped entities are filtered with `IS NULL`,
    # which returns no rows because tenant_id is NOT NULL. Non-scoped
    # entities (User, Tenant, Membership, auth queries) remain accessible
    # without a tenant, which is required by login/registration.
    for mapper in Base.registry.mappers:
        cls = mapper.class_
        if mapper.inherits is not None:
            continue
        if not issubclass(cls, TenantScoped):
            continue
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                cls,
                cls.tenant_id == tenant_id,
                include_aliases=True,
            )
        )


@event.listens_for(Session, "before_flush")
def _stamp_tenant(session, flush_context, instances):
    """Stamp tenant_id on INSERT and prevent moving rows between tenants."""
    new_scoped = [o for o in session.new if isinstance(o, TenantScoped)]
    dirty_scoped = [o for o in session.dirty if isinstance(o, TenantScoped)]
    if not new_scoped and not dirty_scoped:
        return

    tenant_id = current_tenant_id()
    if tenant_id is None:
        raise TenantNotResolved()

    for obj in new_scoped:
        obj.tenant_id = tenant_id

    for obj in dirty_scoped:
        if obj.tenant_id != tenant_id:
            raise CrossTenantWrite()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()