"""Category API tests."""

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_list_returns_categories_with_shape():
    """No depende de categorías concretas: la BD puede ser de cualquier usuario."""
    r = client.get("/api/categories")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert data, "debe existir al menos una categoría"
    for cat in data:
        assert cat["id"]
        assert cat["name"].strip()
        assert cat["slug"]
        assert "listing_count" in cat
        assert "facebook_page" in cat


def test_create_and_delete():
    # create
    r = client.post(
        "/api/categories",
        json={"name": "TEST_Category_XYZ", "color": "#abcdef", "sort_order": 999},
    )
    assert r.status_code == 201, r.text
    data = r.json()
    cat_id = data["id"]
    assert data["slug"] == "test-category-xyz"
    assert data["color"] == "#abcdef"

    # detail
    r2 = client.get(f"/api/categories/{cat_id}")
    assert r2.status_code == 200
    assert r2.json()["name"] == "TEST_Category_XYZ"

    # delete
    r3 = client.delete(f"/api/categories/{cat_id}")
    assert r3.status_code == 204

    # gone
    r4 = client.get(f"/api/categories/{cat_id}")
    assert r4.status_code == 404


def test_duplicate_name_case_insensitive():
    # create
    r = client.post("/api/categories", json={"name": "TEST_Dup_Name"})
    assert r.status_code == 201
    cat_id = r.json()["id"]

    # duplicate with different case
    r2 = client.post("/api/categories", json={"name": "test_dup_name"})
    assert r2.status_code == 409

    # cleanup
    client.delete(f"/api/categories/{cat_id}")


def test_invalid_color():
    r = client.post("/api/categories", json={"name": "TEST_Bad_Color", "color": "red"})
    assert r.status_code == 422
