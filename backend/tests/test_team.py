"""Team invitations, roles and last-owner protection."""

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import Tenant, User


client = TestClient(app)


def _register():
    suffix = uuid4().hex[:8]
    r = client.post(
        "/api/auth/register",
        json={
            "email": f"team-{suffix}@example.com",
            "password": "super-secret-123",
            "full_name": "Owner",
            "tenant_name": f"Team {suffix}",
            "tenant_slug": f"team-{suffix}",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _cleanup(tenant_ids: list[str], emails: list[str]) -> None:
    db = SessionLocal()
    try:
        for tenant_id in tenant_ids:
            t = db.get(Tenant, tenant_id)
            if t is not None:
                db.delete(t)
        db.flush()
        for email in emails:
            u = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if u is not None:
                db.delete(u)
        db.commit()
    finally:
        db.close()


def test_invite_accept_roles_and_last_owner():
    owner = _register()
    tenant_id = owner["tenant"]["id"]
    owner_email = owner["user"]["email"]
    owner_id = owner["user"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    member_email = f"member-{uuid4().hex[:8]}@example.com"
    revoked_email = f"revoked-{uuid4().hex[:8]}@example.com"
    try:
        # Cannot demote/remove the only owner.
        r = client.put(
            f"/api/team/members/{owner_id}/role",
            headers=headers,
            json={"role": "viewer"},
        )
        assert r.status_code == 409
        r = client.delete(f"/api/team/members/{owner_id}", headers=headers)
        assert r.status_code == 409

        invited = client.post(
            "/api/team/invitations",
            headers=headers,
            json={"email": member_email, "role": "operator"},
        )
        assert invited.status_code == 201, invited.text
        token = invited.json()["token"]
        assert invited.json()["invite_url"].endswith(f"?invite={token}")

        accepted = client.post(
            "/api/auth/accept-invitation",
            json={
                "token": token,
                "password": "member-secret-123",
                "full_name": "Member",
            },
        )
        assert accepted.status_code == 200, accepted.text
        member_id = accepted.json()["user"]["id"]
        assert accepted.json()["role"] == "operator"

        members = client.get("/api/team/members", headers=headers)
        assert members.status_code == 200
        assert len(members.json()) == 2

        promoted = client.put(
            f"/api/team/members/{member_id}/role",
            headers=headers,
            json={"role": "admin"},
        )
        assert promoted.status_code == 200, promoted.text
        assert promoted.json()["role"] == "admin"

        # Revoked invitation cannot be accepted.
        second = client.post(
            "/api/team/invitations",
            headers=headers,
            json={"email": revoked_email, "role": "viewer"},
        )
        assert second.status_code == 201
        inv_id = second.json()["id"]
        assert (
            client.delete(f"/api/team/invitations/{inv_id}", headers=headers).status_code
            == 204
        )
        assert (
            client.post(
                "/api/auth/accept-invitation",
                json={
                    "token": second.json()["token"],
                    "password": "revoked-secret-123",
                },
            ).status_code
            == 400
        )

        logs = client.get("/api/audit?limit=50", headers=headers)
        assert logs.status_code == 200, logs.text
        actions = {row["action"] for row in logs.json()}
        assert "invitation.create" in actions
        assert "invitation.accept" in actions
        assert "member.role" in actions
    finally:
        _cleanup([tenant_id], [owner_email, member_email, revoked_email])
