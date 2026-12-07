"""Auth and tenant isolation tests.

These tests create real users/workspaces and clean them up at the end.
They run with the default `legacy` mode; authenticated requests use JWT.
"""

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models import Category, Membership, Tenant, User


client = TestClient(app)


def _register(label: str) -> dict:
    suffix = uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "email": f"{label}-{suffix}@example.com",
            "password": "super-secret-123",
            "full_name": label,
            "tenant_name": f"Tenant {label}",
            "tenant_slug": f"tenant-{label}-{suffix}",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _cleanup(tenant_ids: list[str], emails: list[str]) -> None:
    db = SessionLocal()
    try:
        for tenant_id in tenant_ids:
            tenant = db.get(Tenant, tenant_id)
            if tenant is not None:
                db.delete(tenant)
        db.flush()
        for email in emails:
            user = db.execute(
                select(User).where(User.email == email)
            ).scalar_one_or_none()
            if user is not None:
                db.delete(user)
        db.commit()
    finally:
        db.close()


def test_auth_flow_and_api_key():
    data = _register("flow")
    tenant_id = data["tenant"]["id"]
    email = data["user"]["email"]
    token = data["access_token"]
    headers = _headers(token)
    try:
        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["tenant"]["id"] == tenant_id
        assert me.json()["role"] == "owner"

        workspaces = client.get("/api/auth/workspaces", headers=headers)
        assert workspaces.status_code == 200
        assert workspaces.json()[0]["id"] == tenant_id

        login = client.post(
            "/api/auth/login",
            json={"email": email, "password": "super-secret-123"},
        )
        assert login.status_code == 200, login.text
        refresh_1 = login.json()["refresh_token"]

        refreshed = client.post(
            "/api/auth/refresh", json={"refresh_token": refresh_1}
        )
        assert refreshed.status_code == 200, refreshed.text
        refresh_2 = refreshed.json()["refresh_token"]

        # Old refresh token was rotated/revoked.
        reuse = client.post(
            "/api/auth/refresh", json={"refresh_token": refresh_1}
        )
        assert reuse.status_code == 401

        created_key = client.post(
            "/api/tenant/api-keys", headers=headers, json={"name": "bot"}
        )
        assert created_key.status_code == 201, created_key.text
        raw_key = created_key.json()["key"]
        key_headers = {"X-API-Key": raw_key}
        assert (
            client.get("/api/listings/publishable?limit=1", headers=key_headers).status_code
            == 200
        )

        logged_out = client.post(
            "/api/auth/logout", json={"refresh_token": refresh_2}
        )
        assert logged_out.status_code == 204
        assert (
            client.post("/api/auth/refresh", json={"refresh_token": refresh_2}).status_code
            == 401
        )
    finally:
        _cleanup([tenant_id], [email])


def test_tenant_isolation_and_fail_closed():
    a = _register("iso-a")
    b = _register("iso-b")
    a_id, b_id = a["tenant"]["id"], b["tenant"]["id"]
    a_headers = _headers(a["access_token"])
    b_headers = _headers(b["access_token"])
    try:
        created = client.post(
            "/api/categories",
            headers=a_headers,
            json={"name": f"Cat A {uuid4().hex[:6]}", "sort_order": 0},
        )
        assert created.status_code == 201, created.text
        cat_id = created.json()["id"]

        # A sees it, B does not.
        assert len(client.get("/api/categories", headers=a_headers).json()) == 1
        assert client.get("/api/categories", headers=b_headers).json() == []
        assert (
            client.get(f"/api/categories/{cat_id}", headers=b_headers).status_code
            == 404
        )

        # The row was stamped with A's tenant_id, not the request body.
        db = SessionLocal()
        try:
            # Explicit maintenance bypass: RLS is FORCEd for the app role.
            db.execute(text("SET LOCAL app.bypass_rls = 'on'"))
            row = db.execute(
                select(Category)
                .where(Category.id == cat_id)
                .execution_options(include_all_tenants=True)
            ).scalar_one()
            assert str(row.tenant_id) == a_id
        finally:
            db.close()

        # Fail closed: no tenant context -> no scoped rows.
        db = SessionLocal()
        try:
            rows = db.execute(select(Category)).scalars().all()
            assert rows == []
        finally:
            db.close()

        # Legacy mode with more than one workspace must not fall back silently.
        no_auth = client.get("/api/categories")
        assert no_auth.status_code == 401
    finally:
        _cleanup(
            [a_id, b_id],
            [a["user"]["email"], b["user"]["email"]],
        )


def test_login_requires_workspace_selection():
    data = _register("multi")
    user_id = data["user"]["id"]
    email = data["user"]["email"]
    password = "super-secret-123"
    second_tenant_id = None
    try:
        db = SessionLocal()
        try:
            second = Tenant(
                id=uuid4(),
                name="Tenant segundo",
                slug=f"segundo-{uuid4().hex[:8]}",
                status="active",
                plan_code="trial",
                currency="USD",
            )
            db.add(second)
            db.flush()
            db.add(
                Membership(tenant_id=second.id, user_id=UUID(user_id), role="admin")
            )
            db.commit()
            second_tenant_id = str(second.id)
        finally:
            db.close()

        ambiguous = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert ambiguous.status_code == 409
        workspaces = ambiguous.json()["detail"]["workspaces"]
        assert len(workspaces) == 2

        chosen = client.post(
            "/api/auth/login",
            json={
                "email": email,
                "password": password,
                "tenant_id": second_tenant_id,
            },
        )
        assert chosen.status_code == 200, chosen.text
        assert chosen.json()["tenant"]["id"] == second_tenant_id
        assert chosen.json()["role"] == "admin"
    finally:
        ids = [data["tenant"]["id"]] + (
            [second_tenant_id] if second_tenant_id else []
        )
        _cleanup(ids, [email])


def test_auth_mode_required_rejects_public_data_access():
    original = settings.auth_mode
    try:
        settings.auth_mode = "required"
        assert client.get("/api/listings").status_code == 401
        assert client.get("/api/health").status_code == 200
    finally:
        settings.auth_mode = original
