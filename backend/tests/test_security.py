"""Security middleware tests: optional API key, headers and local guards."""

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


client = TestClient(app)


def test_security_headers_present():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_optional_api_key_guard():
    original = settings.api_key
    try:
        settings.api_key = "test-key-123"
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/categories").status_code == 401
        assert (
            client.get("/api/categories", headers={"X-API-Key": "test-key-123"}).status_code
            == 200
        )
        assert (
            client.get("/api/categories", headers={"X-API-Key": "wrong"}).status_code
            == 401
        )
    finally:
        settings.api_key = original


def test_open_folder_can_be_disabled():
    original = settings.enable_open_folder
    try:
        settings.enable_open_folder = False
        r = client.post("/api/listings/1/open-folder")
        assert r.status_code == 403
    finally:
        settings.enable_open_folder = original
