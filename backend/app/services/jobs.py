"""Publish job queue and worker protocol."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, aliased

from app.models import (
    Listing,
    PublishJob,
    PublishJobItem,
    Tenant,
    WorkerHeartbeat,
)
from app.schemas.jobs import (
    PublishJobIn,
    PublishJobItemOut,
    PublishJobOut,
    WorkerCompleteIn,
    WorkerHeartbeatIn,
    WorkerItemResultIn,
)
from app.services.facebook_pages import get_default_page, resolve_publish_target
from app.services.publication import is_publishable, serialize_publishable
from app.tenant.context import set_current_tenant
from app.utils.logger import logger

DEFAULT_LIMITS = {
    "max_active_listings": 1000,
    "max_pages": 50,
    "max_jobs_day": 100,
    "max_jobs_month": 2000,
    "max_storage_mb": 5000,
}


class JobError(Exception):
    pass


def _limits(tenant: Tenant) -> dict:
    merged = dict(DEFAULT_LIMITS)
    merged.update(tenant.limits_json or {})
    return merged


def _count_jobs_since(db: Session, tenant_id: UUID, since: datetime) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(PublishJob)
            .where(PublishJob.tenant_id == tenant_id)
            .where(PublishJob.created_at >= since)
            .where(PublishJob.status != "cancelled")
        )
        or 0
    )


def create_job(
    db: Session, tenant_id: UUID, data: PublishJobIn, requested_by: UUID | None
) -> PublishJob:
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise JobError("Workspace no encontrado")
    if tenant.status != "active":
        raise JobError("El workspace no está activo")

    limits = _limits(tenant)
    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)
    if _count_jobs_since(db, tenant_id, day_start) >= limits["max_jobs_day"]:
        raise JobError("Límite diario de publicaciones alcanzado")
    if _count_jobs_since(db, tenant_id, month_start) >= limits["max_jobs_month"]:
        raise JobError("Límite mensual de publicaciones alcanzado")

    ids = list(dict.fromkeys(data.listing_ids))
    default_page = get_default_page(db)
    if data.all_publishable:
        listings = db.execute(
            select(Listing)
            .where(Listing.is_active.is_(True))
            .order_by(Listing.id.asc())
            .limit(data.limit)
        ).scalars().all()
        listings = [
            listing for listing in listings
            if is_publishable(listing)[0]
            and resolve_publish_target(listing, default_page) is not None
        ]
        ids = [listing.id for listing in listings]
    else:
        if not ids:
            raise JobError("Selecciona al menos un anuncio")
        listings = db.execute(
            select(Listing).where(Listing.id.in_(ids))
        ).scalars().all()
    by_id = {listing.id: listing for listing in listings}

    job = PublishJob(
        tenant_id=tenant_id,
        status="queued",
        mode="manual",
        dry_run=bool(data.dry_run),
        requested_by=requested_by,
        total=0,
    )
    db.add(job)
    db.flush()

    total = 0
    for listing_id in ids:
        listing = by_id.get(listing_id)
        if listing is None:
            continue
        ok, _reason = is_publishable(listing)
        if not ok:
            continue
        target = resolve_publish_target(listing, default_page)
        if target is None:
            continue
        db.add(
            PublishJobItem(
                job_id=job.id,
                tenant_id=tenant_id,
                listing_id=listing.id,
                page_id=target["page_id"],
                page_name=target["page_name"],
                status="queued",
            )
        )
        total += 1

    if total == 0:
        db.rollback()
        raise JobError("Los anuncios seleccionados no son publicables o no tienen página")
    job.total = total
    db.flush()
    logger.info("Publish job created: tenant=%s job=%s items=%s", tenant_id, job.id, total)
    return job


def _job_out(db: Session, job: PublishJob) -> PublishJobOut:
    items = db.execute(
        select(PublishJobItem)
        .where(PublishJobItem.job_id == job.id)
        .order_by(PublishJobItem.id.asc())
    ).scalars().all()
    return PublishJobOut(
        id=job.id,
        tenant_id=job.tenant_id,
        status=job.status,
        mode=job.mode,
        dry_run=job.dry_run,
        total=job.total,
        succeeded=job.succeeded,
        failed=job.failed,
        error=job.error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        items=[
            PublishJobItemOut(
                id=i.id,
                listing_id=i.listing_id,
                page_id=i.page_id,
                page_name=i.page_name,
                status=i.status,
                attempts=i.attempts,
                error=i.error,
                external_url=i.external_url,
                duration_ms=i.duration_ms,
            )
            for i in items
        ],
    )


def list_jobs(db: Session, tenant_id: UUID, limit: int = 50, offset: int = 0) -> list[PublishJobOut]:
    jobs = db.execute(
        select(PublishJob)
        .where(PublishJob.tenant_id == tenant_id)
        .order_by(PublishJob.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()
    return [_job_out(db, job) for job in jobs]


def get_job(db: Session, tenant_id: UUID, job_id: int) -> PublishJobOut | None:
    job = db.execute(
        select(PublishJob)
        .where(PublishJob.id == job_id)
        .where(PublishJob.tenant_id == tenant_id)
    ).scalar_one_or_none()
    return _job_out(db, job) if job else None


def cancel_job(db: Session, tenant_id: UUID, job_id: int) -> bool:
    job = db.execute(
        select(PublishJob)
        .where(PublishJob.id == job_id)
        .where(PublishJob.tenant_id == tenant_id)
        .where(PublishJob.status == "queued")
    ).scalar_one_or_none()
    if job is None:
        return False
    job.status = "cancelled"
    job.finished_at = datetime.now(timezone.utc)
    db.flush()
    return True


def claim_job(db: Session, worker_id: str) -> dict | None:
    """Atomically claim one queued job, fair across tenants."""
    j = aliased(PublishJob)
    last_served = (
        select(func.max(PublishJob.finished_at))
        .where(PublishJob.tenant_id == j.tenant_id)
        .scalar_subquery()
    )
    stmt = (
        select(j)
        .join(Tenant, Tenant.id == j.tenant_id)
        .where(j.status == "queued")
        .where(Tenant.status == "active")
        .order_by(
            func.coalesce(last_served, datetime(1970, 1, 1, tzinfo=timezone.utc)),
            j.created_at.asc(),
        )
        .limit(1)
        .with_for_update(skip_locked=True, of=j)
    )
    job = db.execute(stmt).scalar_one_or_none()
    if job is None:
        return None

    job.status = "running"
    job.worker_id = worker_id
    job.started_at = datetime.now(timezone.utc)
    db.flush()

    # Build the payload with the tenant context so RLS and serializers work.
    # The claim SELECT already opened the transaction without a tenant, so
    # set app.tenant_id explicitly for the current transaction as well.
    set_current_tenant(job.tenant_id)
    db.execute(
        text("SELECT set_config('app.tenant_id', :tid, true)"),
        {"tid": str(job.tenant_id)},
    )
    try:
        default_page = get_default_page(db)
        items = db.execute(
            select(PublishJobItem)
            .where(PublishJobItem.job_id == job.id)
            .where(PublishJobItem.status != "success")
            .order_by(PublishJobItem.id.asc())
        ).scalars().all()
        payload_items = []
        for item in items:
            listing = db.get(Listing, item.listing_id) if item.listing_id else None
            if listing is None:
                continue
            payload_items.append(
                {
                    "item_id": item.id,
                    "page_name": item.page_name,
                    "listing": serialize_publishable(listing, default_page).model_dump(
                        mode="json"
                    ),
                }
            )
        return {
            "job_id": job.id,
            "tenant_id": str(job.tenant_id),
            "dry_run": job.dry_run,
            "items": payload_items,
        }
    finally:
        from app.tenant.context import clear_current_tenant
        clear_current_tenant()


def report_item(
    db: Session,
    job_id: int,
    item_id: int,
    data: WorkerItemResultIn,
) -> PublishJob | None:
    item = db.execute(
        select(PublishJobItem)
        .where(PublishJobItem.id == item_id)
        .where(PublishJobItem.job_id == job_id)
    ).scalar_one_or_none()
    if item is None:
        return None
    job = db.get(PublishJob, job_id)
    if job is None:
        return None
    item.attempts += 1
    item.status = data.status
    item.error = (data.error or "")[:5000] or None
    item.external_url = data.external_url
    item.duration_ms = data.duration_ms
    if data.status == "success":
        job.succeeded += 1
    elif data.status == "failed":
        job.failed += 1
    db.flush()
    return job


def complete_job(db: Session, job_id: int, data: WorkerCompleteIn) -> PublishJob | None:
    job = db.get(PublishJob, job_id)
    if job is None:
        return None
    job.finished_at = datetime.now(timezone.utc)
    job.worker_id = None
    job.error = data.error
    if job.failed == 0 and job.succeeded == job.total:
        job.status = "succeeded"
    elif job.succeeded == 0:
        job.status = "failed"
    else:
        job.status = "partial"
    db.flush()
    logger.info(
        "Publish job finished: id=%s status=%s ok=%s failed=%s",
        job.id, job.status, job.succeeded, job.failed,
    )
    return job


def heartbeat(db: Session, data: WorkerHeartbeatIn) -> None:
    row = db.get(WorkerHeartbeat, data.worker_id)
    now = datetime.now(timezone.utc)
    if row is None:
        row = WorkerHeartbeat(
            worker_id=data.worker_id,
            status=data.status,
            current_tenant_id=data.current_tenant_id,
            current_job_id=data.current_job_id,
            chrome_pid=data.chrome_pid,
            last_seen_at=now,
        )
        db.add(row)
    else:
        row.status = data.status
        row.current_tenant_id = data.current_tenant_id
        row.current_job_id = data.current_job_id
        row.chrome_pid = data.chrome_pid
        row.last_seen_at = now
    db.flush()


def list_tenants_admin(db: Session) -> list[Tenant]:
    return db.execute(select(Tenant).order_by(Tenant.name.asc())).scalars().all()
