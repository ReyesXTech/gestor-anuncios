"""Scheduling and dead-worker recovery."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import PublishJob, PublishSchedule
from app.schemas.jobs import PublishJobIn
from app.schemas.schedules import ScheduleIn, ScheduleOut
from app.services import jobs as jobs_service
from app.tenant.context import clear_current_tenant, set_current_tenant
from app.utils.logger import logger


class ScheduleError(Exception):
    pass


def _serialize(schedule: PublishSchedule) -> ScheduleOut:
    return ScheduleOut(
        id=schedule.id,
        tenant_id=schedule.tenant_id,
        name=schedule.name,
        interval_minutes=schedule.interval_minutes,
        max_items=schedule.max_items,
        dry_run=schedule.dry_run,
        is_active=schedule.is_active,
        next_run_at=schedule.next_run_at,
        last_run_at=schedule.last_run_at,
        created_at=schedule.created_at,
    )


def list_schedules(db: Session, tenant_id: UUID) -> list[ScheduleOut]:
    rows = db.execute(
        select(PublishSchedule)
        .where(PublishSchedule.tenant_id == tenant_id)
        .order_by(PublishSchedule.created_at.desc())
    ).scalars().all()
    return [_serialize(s) for s in rows]


def create_schedule(
    db: Session, tenant_id: UUID, data: ScheduleIn, created_by: UUID | None
) -> ScheduleOut:
    schedule = PublishSchedule(
        tenant_id=tenant_id,
        name=data.name,
        interval_minutes=data.interval_minutes,
        max_items=data.max_items,
        dry_run=data.dry_run,
        is_active=data.is_active,
        next_run_at=datetime.now(timezone.utc)
        + timedelta(minutes=data.interval_minutes),
        created_by=created_by,
    )
    db.add(schedule)
    db.flush()
    logger.info("Publish schedule created: tenant=%s id=%s", tenant_id, schedule.id)
    return _serialize(schedule)


def update_schedule(
    db: Session, tenant_id: UUID, schedule_id: int, data: ScheduleIn
) -> ScheduleOut | None:
    schedule = db.execute(
        select(PublishSchedule)
        .where(PublishSchedule.id == schedule_id)
        .where(PublishSchedule.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if schedule is None:
        return None
    schedule.name = data.name
    schedule.interval_minutes = data.interval_minutes
    schedule.max_items = data.max_items
    schedule.dry_run = data.dry_run
    schedule.is_active = data.is_active
    db.flush()
    return _serialize(schedule)


def delete_schedule(db: Session, tenant_id: UUID, schedule_id: int) -> bool:
    schedule = db.execute(
        select(PublishSchedule)
        .where(PublishSchedule.id == schedule_id)
        .where(PublishSchedule.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if schedule is None:
        return False
    db.delete(schedule)
    db.flush()
    return True


def run_due_schedules(db: Session, limit: int = 10) -> list[dict]:
    """Create jobs for due schedules. Caller owns commits per schedule."""
    now = datetime.now(timezone.utc)
    due = db.execute(
        select(PublishSchedule)
        .where(PublishSchedule.is_active.is_(True))
        .where(PublishSchedule.next_run_at <= now)
        .order_by(PublishSchedule.next_run_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).scalars().all()

    results = []
    for schedule in due:
        schedule_id = schedule.id
        set_current_tenant(schedule.tenant_id)
        db.execute(
            text("SELECT set_config('app.tenant_id', :tid, true)"),
            {"tid": str(schedule.tenant_id)},
        )
        try:
            job = jobs_service.create_job(
                db,
                schedule.tenant_id,
                PublishJobIn(
                    all_publishable=True,
                    limit=schedule.max_items,
                    dry_run=schedule.dry_run,
                ),
                requested_by=schedule.created_by,
            )
            schedule.last_run_at = now
            schedule.next_run_at = now + timedelta(minutes=schedule.interval_minutes)
            db.commit()
            results.append({"schedule_id": schedule_id, "job_id": job.id, "ok": True})
        except Exception as exc:
            db.rollback()
            # Advance to avoid a tight retry loop; record the reason.
            fresh = db.get(PublishSchedule, schedule_id)
            if fresh is not None:
                fresh.last_run_at = now
                fresh.next_run_at = now + timedelta(minutes=fresh.interval_minutes)
                db.commit()
            results.append(
                {"schedule_id": schedule_id, "ok": False,
                 "error": f"{type(exc).__name__}: {exc}"}
            )
        finally:
            clear_current_tenant()
    return results


def requeue_stale_jobs(db: Session, older_than_minutes: int = 30) -> int:
    """Requeue jobs left running by a dead worker."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=older_than_minutes)
    rows = db.execute(
        select(PublishJob)
        .where(PublishJob.status == "running")
        .where(PublishJob.started_at < cutoff)
        .with_for_update(skip_locked=True)
    ).scalars().all()
    for job in rows:
        job.status = "queued"
        job.started_at = None
        job.worker_id = None
        job.error = "Reencolado por watchdog: worker sin heartbeat"
        logger.warning("Requeued stale job %s", job.id)
    if rows:
        db.flush()
    return len(rows)
