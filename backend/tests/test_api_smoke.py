"""Smoke tests: hit the API and expect well-formed responses."""

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_config():
    r = client.get("/api/config")
    assert r.status_code == 200
    data = r.json()
    assert data["max_images"] >= 1
    assert data["max_image_mb"] >= 1
    assert "CUP" in data["supported_currencies"]
    assert "transfer" in data["supported_payment_methods"]


def test_preferences():
    r = client.get("/api/preferences")
    assert r.status_code == 200
    data = r.json()
    assert data["base_currency"] in ("USD", "CUP", "MLC", "EUR")
    assert data["user_phone"].startswith("+53")


def test_rates_list():
    r = client.get("/api/rates")
    assert r.status_code == 200
    data = r.json()
    currencies = {x["currency"] for x in data["rates"]}
    assert currencies == {"CUP", "USD", "MLC", "EUR"}
    assert data["base_currency"] in ("USD", "CUP", "MLC", "EUR")


def test_providers_list():
    r = client.get("/api/providers")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_listings_list():
    r = client.get("/api/listings")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_summary():
    r = client.get("/api/summary")
    assert r.status_code == 200
    data = r.json()
    assert "total_listings" in data
    assert "total_providers" in data


def test_categories_list():
    r = client.get("/api/categories")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    # Should have at least the seed
    assert len(data) >= 8
    # Each has required fields
    for cat in data:
        assert "id" in cat
        assert "name" in cat
        assert "slug" in cat
        assert "listing_count" in cat
