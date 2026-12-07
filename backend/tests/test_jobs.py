"""Publish jobs: queue, single running job, worker protocol and admin limits."""

from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import DEFAULT_TENANT_ID, settings
from app.database import SessionLocal
from app.enums import Currency
from app.main import app
from app.models import Category, FacebookPage, Listing, PublishJob, Tenant, User
from app.tenant.context import clear_current_tenant, set_current_tenant
from app.tenant.security import create_access_token


client = TestClient(app)


def _seed_listing():
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    try:
        page = FacebookPage(
            name=f"Página job {suffix}",
            is_active=True,
            is_default=False,
        )
        category = Category(
            name=f"Categoría job {suffix}",
            slug=f"cat-job-{suffix}",
            sort_order=0,
        )
        db.add_all([page, category])
        db.flush()
        category.facebook_page_id = page.id
        listing = Listing(
            title=f"Anuncio job {suffix}",
            description="Descripción de prueba",
            price=Decimal("10.00"),
            price_currency=Currency.USD,
            category_id=category.id,
            is_active=True,
        )
        db.add(listing)
        db.commit()
        db.refresh(listing)
        return listing.id, page.id, category.id
    finally:
        db.close()
        clear_current_tenant()


def _cleanup(listing_id, page_id, category_id, job_id=None):
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    try:
        if job_id:
            job = db.get(PublishJob, job_id)
            if job:
                db.delete(job)
        listing = db.get(Listing, listing_id)
        if listing:
            db.delete(listing)
        page = db.get(FacebookPage, page_id)
        if page:
            db.delete(page)
        cat = db.get(Category, category_id)
        if cat:
            db.delete(cat)
        db.commit()
    finally:
        db.close()
        clear_current_tenant()


def test_job_queue_worker_and_single_running():
    listing_id, page_id, category_id = _seed_listing()
    old_token = settings.worker_token
    settings.worker_token = "test-worker-token"
    job_id = None
    try:
        created = client.post(
            "/api/jobs",
            json={"listing_ids": [listing_id], "dry_run": True},
        )
        assert created.status_code == 201, created.text
        job = created.json()
        job_id = job["id"]
        assert job["status"] == "queued"
        assert job["total"] == 1
        assert job["items"][0]["page_name"]

        headers = {"X-Worker-Token": "test-worker-token"}
        claim = client.post(
            "/api/worker/jobs/claim?worker_id=test-worker", headers=headers
        )
        assert claim.status_code == 200, claim.text
        payload = claim.json()
        assert payload["job_id"] == job_id
        assert len(payload["items"]) == 1
        assert payload["items"][0]["listing"]["publish_target"]

        # Only one Chrome/job running globally.
        second = client.post(
            "/api/worker/jobs/claim?worker_id=test-worker-2", headers=headers
        )
        assert second.status_code == 204

        item_id = payload["items"][0]["item_id"]
        result = client.post(
            f"/api/worker/jobs/{job_id}/items/{item_id}/result",
            headers=headers,
            json={"status": "success", "external_url": "https://example.com/post"},
        )
        assert result.status_code == 200, result.text
        complete = client.post(
            f"/api/worker/jobs/{job_id}/complete",
            headers=headers,
            json={},
        )
        assert complete.status_code == 200
        assert complete.json()["status"] == "succeeded"

        final = client.get(f"/api/jobs/{job_id}")
        assert final.status_code == 200
        assert final.json()["status"] == "succeeded"
        assert final.json()["succeeded"] == 1
    finally:
        settings.worker_token = old_token
        _cleanup(listing_id, page_id, category_id, job_id)


def test_job_cancel_and_worker_auth():
    listing_id, page_id, category_id = _seed_listing()
    old_token = settings.worker_token
    settings.worker_token = "test-worker-token"
    job_id = None
    try:
        created = client.post(
            "/api/jobs",
            json={"listing_ids": [listing_id], "dry_run": True},
        )
        assert created.status_code == 201, created.text
        job_id = created.json()["id"]
        assert (
            client.post("/api/worker/jobs/claim?worker_id=x").status_code == 401
        )
        assert client.post(
            "/api/worker/jobs/claim?worker_id=x",
            headers={"X-Worker-Token": "wrong"},
        ).status_code == 401
        assert client.post(
            "/api/worker/heartbeat",
            headers={"X-Worker-Token": "test-worker-token"},
            json={"worker_id": "w", "status": "idle"},
        ).status_code == 200
        cancelled = client.post(f"/api/jobs/{job_id}/cancel")
        assert cancelled.status_code == 204
        assert client.get(f"/api/jobs/{job_id}").json()["status"] == "cancelled"
    finally:
        settings.worker_token = old_token
        _cleanup(listing_id, page_id, category_id, job_id)


def test_all_publishable_and_job_limit():
    listing_id, page_id, category_id = _seed_listing()
    job_id = None
    db = SessionLocal()
    set_current_tenant(DEFAULT_TENANT_ID)
    try:
        created = client.post(
            "/api/jobs",
            json={"all_publishable": True, "limit": 1, "dry_run": True},
        )
        assert created.status_code == 201, created.text
        job_id = created.json()["id"]
        assert created.json()["total"] == 1

        tenant = db.get(Tenant, DEFAULT_TENANT_ID)
        original = dict(tenant.limits_json or {})
        tenant.limits_json = {**original, "max_jobs_day": 0}
        db.commit()
        blocked = client.post(
            "/api/jobs",
            json={"listing_ids": [listing_id], "dry_run": True},
        )
        assert blocked.status_code == 409
    finally:
        tenant = db.get(Tenant, DEFAULT_TENANT_ID)
        tenant.limits_json = original if 'original' in locals() else {}
        db.commit()
        db.close()
        clear_current_tenant()
        _cleanup(listing_id, page_id, category_id, job_id)



def test_only_one_running_with_two_queued_jobs():
    listing_id, page_id, category_id = _seed_listing()
    old_token = settings.worker_token
    settings.worker_token = "test-worker-token"
    job_ids = []
    try:
        for _ in range(2):
            r = client.post(
                "/api/jobs",
                json={"listing_ids": [listing_id], "dry_run": True},
            )
            assert r.status_code == 201, r.text
            job_ids.append(r.json()["id"])
        headers = {"X-Worker-Token": "test-worker-token"}
        first = client.post(
            "/api/worker/jobs/claim?worker_id=w1", headers=headers
        )
        assert first.status_code == 200
        second = client.post(
            "/api/worker/jobs/claim?worker_id=w2", headers=headers
        )
        assert second.status_code == 204
        # Finish the first; only then can the second be claimed.
        client.post(
            f"/api/worker/jobs/{first.json()['job_id']}/complete",
            headers=headers,
            json={},
        )
        third = client.post(
            "/api/worker/jobs/claim?worker_id=w2", headers=headers
        )
        assert third.status_code == 200
        assert third.json()["job_id"] == job_ids[1]
    finally:
        settings.worker_token = old_token
        for jid in job_ids:
            _cleanup(listing_id, page_id, category_id, jid)
        # The listing/page/category cleanup is idempotent but needs one final call.
        _cleanup(listing_id, page_id, category_id)

def test_admin_can_set_limits():
    db = SessionLocal()
    user_id = uuid4()
    try:
        user = User(
            id=user_id,
            email=f"super-{uuid4().hex[:8]}@example.com",
            password_hash="x",
            is_active=True,
            is_superadmin=True,
        )
        db.add(user)
        db.commit()
        token = create_access_token(user_id, DEFAULT_TENANT_ID, "owner")
        headers = {"Authorization": f"Bearer {token}"}
        tenants = client.get("/api/admin/tenants", headers=headers)
        assert tenants.status_code == 200, tenants.text
        target = next(t for t in tenants.json() if t["slug"] == "local")
        original_plan = target["plan_code"]
        original_limits = target["limits_json"]
        original_status = target["status"]
        updated = client.put(
            f"/api/admin/tenants/{target['id']}/limits",
            headers=headers,
            json={"plan_code": "piloto", "max_jobs_day": 5},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["plan_code"] == "piloto"
        assert updated.json()["limits_json"]["max_jobs_day"] == 5
        # Restore the real workspace configuration.
        suspended = client.put(
            f"/api/admin/tenants/{target['id']}/status",
            headers=headers,
            json={"status": "suspended"},
        )
        assert suspended.status_code == 200
        assert suspended.json()["status"] == "suspended"
        blocked_status = client.post(
            "/api/jobs", json={"listing_ids": [1], "dry_run": True}
        )
        assert blocked_status.status_code == 409

        restored = client.put(
            f"/api/admin/tenants/{target['id']}/limits",
            headers=headers,
            json={
                "plan_code": original_plan,
                "max_jobs_day": original_limits.get("max_jobs_day", 100),
                "max_jobs_month": original_limits.get("max_jobs_month", 2000),
            },
        )
        assert restored.status_code == 200
        active = client.put(
            f"/api/admin/tenants/{target['id']}/status",
            headers=headers,
            json={"status": original_status},
        )
        assert active.status_code == 200
    finally:
        user = db.get(User, user_id)
        if user is not None:
            db.delete(user)
            db.commit()
        db.close()
