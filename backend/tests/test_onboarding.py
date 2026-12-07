"""Onboarding self-service flow."""

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import Tenant, User


client = TestClient(app)


def _register():
    suffix = uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "email": f"onb-{suffix}@example.com",
            "password": "super-secret-123",
            "full_name": "Onboarding",
            "tenant_name": f"Onboarding {suffix}",
            "tenant_slug": f"onb-{suffix}",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _cleanup(tenant_id: str, email: str) -> None:
    db = SessionLocal()
    try:
        tenant = db.get(Tenant, tenant_id)
        if tenant is not None:
            db.delete(tenant)
        db.flush()
        user = db.execute(
            select(User).where(User.email == email)
        ).scalar_one_or_none()
        if user is not None:
            db.delete(user)
        db.commit()
    finally:
        db.close()


def test_onboarding_flow():
    data = _register()
    tenant_id = data["tenant"]["id"]
    email = data["user"]["email"]
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    try:
        status = client.get("/api/onboarding/status", headers=headers)
        assert status.status_code == 200
        body = status.json()
        assert body["needs_onboarding"] is True
        assert body["counts"] == {"pages": 0, "categories": 0, "listings": 0}

        settings = client.get("/api/tenant/settings", headers=headers)
        assert settings.status_code == 200
        assert settings.json()["currency"] == "USD"

        updated = client.put(
            "/api/tenant/settings",
            headers=headers,
            json={"name": "Mi negocio", "currency": "CUP", "timezone": "America/Havana"},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["name"] == "Mi negocio"
        assert updated.json()["currency"] == "CUP"

        seeded = client.post("/api/onboarding/seed-categories", headers=headers)
        assert seeded.status_code == 200, seeded.text
        assert len(seeded.json()["created"]) == 7

        page = client.post(
            "/api/facebook-pages",
            headers=headers,
            json={
                "name": "Mi página de prueba",
                "url": None,
                "is_default": True,
                "is_active": True,
                "sort_order": 0,
            },
        )
        assert page.status_code == 201, page.text

        status = client.get("/api/onboarding/status", headers=headers).json()
        assert status["counts"]["pages"] == 1
        assert status["counts"]["categories"] == 7
        assert status["needs_onboarding"] is True  # still no listing

        completed = client.post("/api/onboarding/complete", headers=headers)
        assert completed.status_code == 204

        status = client.get("/api/onboarding/status", headers=headers).json()
        assert status["completed"] is True
        assert status["needs_onboarding"] is False
    finally:
        _cleanup(tenant_id, email)
