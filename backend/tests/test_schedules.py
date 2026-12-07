"""Schedules and watchdog."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from app.config import DEFAULT_TENANT_ID
from app.database import SessionLocal
from app.enums import Currency
from app.main import app
from app.models import Category, FacebookPage, Listing, PublishJob, PublishSchedule
from app.services.schedules import requeue_stale_jobs, run_due_schedules
from app.tenant.context import clear_current_tenant, set_current_tenant


client = TestClient(app)


def _seed():
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    try:
        page = FacebookPage(name=f"Schedule page {suffix}", is_active=True)
        cat = Category(name=f"Schedule cat {suffix}", slug=f"sched-{suffix}", sort_order=0)
        db.add_all([page, cat])
        db.flush()
        cat.facebook_page_id = page.id
        listing = Listing(
            title=f"Schedule listing {suffix}",
            description="Descripción",
            price=Decimal("10.00"),
            price_currency=Currency.USD,
            category_id=cat.id,
            is_active=True,
        )
        db.add(listing)
        db.commit()
        db.refresh(listing)
        return listing.id, page.id, cat.id
    finally:
        db.close()
        clear_current_tenant()


def _cleanup_schedule(schedule_id, listing_id, page_id, cat_id, job_id=None):
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    try:
        s = db.get(PublishSchedule, schedule_id) if schedule_id else None
        if s:
            db.delete(s)
        if job_id:
            j = db.get(PublishJob, job_id)
            if j:
                db.delete(j)
        for model, ident in ((Listing, listing_id), (FacebookPage, page_id), (Category, cat_id)):
            obj = db.get(model, ident)
            if obj:
                db.delete(obj)
        db.commit()
    finally:
        db.close()
        clear_current_tenant()


def test_schedule_crud_and_run():
    listing_id, page_id, cat_id = _seed()
    schedule_id = None
    job_id = None
    try:
        created = client.post(
            "/api/schedules",
            json={
                "name": "Cada 5 minutos",
                "interval_minutes": 5,
                "max_items": 10,
                "dry_run": True,
                "is_active": True,
            },
        )
        assert created.status_code == 201, created.text
        schedule_id = created.json()["id"]
        assert client.get("/api/schedules").status_code == 200

        db = SessionLocal()
        try:
            schedule = db.get(PublishSchedule, schedule_id)
            schedule.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
            results = run_due_schedules(db)
            assert results and results[0]["ok"] is True
            job_id = results[0]["job_id"]
            db.refresh(schedule)
            assert schedule.next_run_at > datetime.now(timezone.utc)
            job = db.get(PublishJob, job_id)
            assert job.status == "queued"
        finally:
            db.close()

        updated = client.put(
            f"/api/schedules/{schedule_id}",
            json={
                "name": "Cada 10 minutos",
                "interval_minutes": 10,
                "max_items": 5,
                "dry_run": True,
                "is_active": False,
            },
        )
        assert updated.status_code == 200
        assert updated.json()["interval_minutes"] == 10
        assert client.delete(f"/api/schedules/{schedule_id}").status_code == 204
        schedule_id = None
    finally:
        _cleanup_schedule(schedule_id, listing_id, page_id, cat_id, job_id)


def test_watchdog_requeues_stale_running_job():
    db = SessionLocal()
    job = None
    try:
        job = PublishJob(
            tenant_id=DEFAULT_TENANT_ID,
            status="running",
            mode="manual",
            total=1,
            started_at=datetime.now(timezone.utc) - timedelta(hours=2),
            worker_id="dead-worker",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        count = requeue_stale_jobs(db, older_than_minutes=30)
        db.commit()
        db.refresh(job)
        assert count >= 1
        assert job.status == "queued"
        assert job.worker_id is None
        assert job.started_at is None
    finally:
        if job is not None:
            obj = db.get(PublishJob, job.id)
            if obj:
                db.delete(obj)
            db.commit()
        db.close()
