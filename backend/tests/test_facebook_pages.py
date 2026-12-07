"""Tests for Facebook pages and category → page assignment."""

from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.services.facebook_pages import resolve_publish_target


client = TestClient(app)


def _unique(prefix: str) -> str:
    return f"{prefix} {uuid4().hex[:8]}"


def _create_page(name: str, **overrides):
    payload = {
        "name": name,
        "url": None,
        "is_default": False,
        "is_active": True,
        "sort_order": 0,
    }
    payload.update(overrides)
    return client.post("/api/facebook-pages", json=payload)


def _create_category(name: str):
    return client.post(
        "/api/categories",
        json={"name": name, "color": None, "description": None, "sort_order": 0},
    )


def test_facebook_page_crud():
    name = _unique("Página test")
    page_id = None
    try:
        r = _create_page(name)
        assert r.status_code == 201, r.text
        page = r.json()
        page_id = page["id"]
        assert page["name"] == name
        assert page["category_count"] == 0

        r = client.get(f"/api/facebook-pages/{page_id}")
        assert r.status_code == 200

        new_name = name + " editada"
        r = client.put(
            f"/api/facebook-pages/{page_id}",
            json={
                "name": new_name,
                "url": "https://facebook.com/test",
                "is_default": False,
                "is_active": True,
                "sort_order": 10,
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["name"] == new_name
        assert r.json()["url"] == "https://facebook.com/test"

        r = client.get("/api/facebook-pages")
        assert any(p["id"] == page_id for p in r.json())
    finally:
        if page_id:
            client.delete(f"/api/facebook-pages/{page_id}")


def test_category_assignment_and_delete_sets_null():
    page_name = _unique("Página asignada")
    cat_name = _unique("Categoría test")
    page_id = None
    cat_id = None
    try:
        r = _create_page(page_name)
        assert r.status_code == 201, r.text
        page_id = r.json()["id"]

        r = _create_category(cat_name)
        assert r.status_code == 201, r.text
        cat_id = r.json()["id"]

        r = client.put(
            f"/api/categories/{cat_id}/facebook-page",
            json={"page_id": page_id},
        )
        assert r.status_code == 200, r.text
        assert r.json()["facebook_page"]["id"] == page_id

        r = client.get("/api/categories")
        cat = next(c for c in r.json() if c["id"] == cat_id)
        assert cat["facebook_page"]["id"] == page_id

        # Deleting the page must leave the category without page.
        r = client.delete(f"/api/facebook-pages/{page_id}")
        assert r.status_code == 204
        page_id = None

        r = client.get(f"/api/categories/{cat_id}")
        assert r.status_code == 200
        assert r.json()["facebook_page"] is None
    finally:
        if cat_id:
            client.delete(f"/api/categories/{cat_id}")
        if page_id:
            client.delete(f"/api/facebook-pages/{page_id}")


def test_resolve_publish_target_priority():
    category_page = SimpleNamespace(id=1, name="Categoría", is_active=True)
    default_page = SimpleNamespace(id=2, name="Default", is_active=True)
    listing = SimpleNamespace(
        category=SimpleNamespace(facebook_page=category_page)
    )

    target = resolve_publish_target(listing, default_page)
    assert target == {
        "page_id": 1,
        "page_name": "Categoría",
        "source": "category",
    }

    category_page.is_active = False
    target = resolve_publish_target(listing, default_page)
    assert target == {
        "page_id": 2,
        "page_name": "Default",
        "source": "default",
    }

    listing.category.facebook_page = None
    default_page.is_active = False
    assert resolve_publish_target(listing, default_page) is None


def test_publishable_payload_has_target():
    r = client.get("/api/listings/publishable?limit=1&require_page=true")
    assert r.status_code == 200
    data = r.json()
    if not data["listings"]:
        return  # empty database: nothing to assert
    item = data["listings"][0]
    assert item["publish_target"] is not None
    assert item["publish_target"]["page_name"]
    assert item["publish_target"]["source"] in ("category", "default")
