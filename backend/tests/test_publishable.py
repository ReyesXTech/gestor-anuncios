"""Publishable endpoint tests."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_publishable_list_endpoint():
    r = client.get("/api/listings/publishable?limit=3")
    assert r.status_code == 200
    data = r.json()
    assert "total" in data
    assert "limit" in data
    assert "offset" in data
    assert "has_more" in data
    assert "listings" in data
    assert "skipped_count" in data
    assert "skipped_preview" in data
    assert data["limit"] == 3


def test_publishable_fields():
    """Every returned listing must have the minimal public shape."""
    r = client.get("/api/listings/publishable?limit=1")
    assert r.status_code == 200
    data = r.json()
    if not data["listings"]:
        return  # nothing to check (empty DB in CI)
    item = data["listings"][0]

    # Present fields
    for field in (
        "id", "title", "description", "publish_price", "publish_currency",
        "contact_phone", "images", "payment_methods", "has_messaging",
        "messaging_included", "effective_messaging", "category", "created_at",
    ):
        assert field in item, f"missing field: {field}"

    # Absent fields (must NOT be present)
    for forbidden in (
        "provider", "native_profit", "commission_type", "commission_value",
        "commission_currency", "base_price", "base_profit", "payment_voucher",
        "sales_count",
    ):
        assert forbidden not in item, f"forbidden field present: {forbidden}"


def test_publishable_price_is_decimal_string():
    r = client.get("/api/listings/publishable?limit=1")
    data = r.json()
    if not data["listings"]:
        return
    price = data["listings"][0]["publish_price"]
    assert isinstance(price, str)
    Decimal(price)  # parseable


def test_publishable_skipped_have_reason():
    r = client.get("/api/listings/publishable?limit=1")
    data = r.json()
    for item in data["skipped_preview"]:
        assert item["id"]
        assert "reason" in item
        assert item["reason"] in ("Sin título", "Sin descripción", "Sin precio")


def test_publishable_individual_ok():
    r = client.get("/api/listings/publishable?limit=1")
    data = r.json()
    if not data["listings"]:
        return
    lid = data["listings"][0]["id"]
    r2 = client.get(f"/api/listings/publishable/{lid}")
    assert r2.status_code == 200
    assert r2.json()["id"] == lid


def test_publishable_individual_404():
    r = client.get("/api/listings/publishable/999999999")
    assert r.status_code == 404


def test_publishable_pagination_has_more():
    r = client.get("/api/listings/publishable?limit=1&offset=0")
    data = r.json()
    if data["total"] > 1:
        assert data["has_more"] is True
        # Fetch with huge limit → has_more false
        r2 = client.get(f"/api/listings/publishable?limit=500")
        assert r2.json()["has_more"] is False
