"""Category endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Category
from app.schemas.category import CategoryIn, CategoryOut, CategoryWithCount
from app.schemas.facebook_page import CategoryPageUpdateIn
from app.services.categories import (
    create_category,
    delete_category,
    get_category,
    get_category_with_count,
    list_categories,
    update_category,
)
from app.services.facebook_pages import assign_page_to_category


router = APIRouter(prefix="/api/categories", tags=["categories"])


@router.get("", response_model=list[CategoryWithCount])
def list_endpoint(db: Session = Depends(get_db)):
    return list_categories(db)


@router.get("/{category_id}", response_model=CategoryWithCount)
def get_endpoint(category_id: int, db: Session = Depends(get_db)):
    data = get_category_with_count(db, category_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Category not found")
    return data


@router.post("", response_model=CategoryOut, status_code=201)
def create_endpoint(payload: CategoryIn, db: Session = Depends(get_db)):
    try:
        cat = create_category(db, payload)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    db.commit()
    db.refresh(cat)
    return cat


@router.put("/{category_id}", response_model=CategoryOut)
def update_endpoint(
    category_id: int, payload: CategoryIn, db: Session = Depends(get_db)
):
    cat = get_category(db, category_id)
    if cat is None:
        raise HTTPException(status_code=404, detail="Category not found")
    try:
        cat = update_category(db, cat, payload)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/{category_id}", status_code=204)
def delete_endpoint(category_id: int, db: Session = Depends(get_db)):
    cat = get_category(db, category_id)
    if cat is None:
        raise HTTPException(status_code=404, detail="Category not found")
    delete_category(db, cat)
    db.commit()
    return None


@router.put("/{category_id}/facebook-page", response_model=CategoryOut)
def set_facebook_page_endpoint(
    category_id: int,
    body: CategoryPageUpdateIn,
    db: Session = Depends(get_db),
):
    cat = get_category(db, category_id)
    if cat is None:
        raise HTTPException(status_code=404, detail="Category not found")
    try:
        assign_page_to_category(db, cat, body.page_id)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    db.commit()
    db.refresh(cat)
    return cat


# ----------------------------------------------------------------------
# Reorder masivo
# ----------------------------------------------------------------------
from pydantic import BaseModel  # noqa: E402


class CategoryOrderItem(BaseModel):
    id: int
    sort_order: int


class CategoryReorderIn(BaseModel):
    items: list[CategoryOrderItem]


@router.post("/reorder")
def reorder_categories(body: CategoryReorderIn, db: Session = Depends(get_db)):
    """Recibe [{id, sort_order}] y aplica el orden en una sola transacción."""
    updated = 0
    for item in body.items:
        cat = db.get(Category, item.id)
        if cat is None:
            continue
        cat.sort_order = item.sort_order
        updated += 1
    db.commit()
    return {"ok": True, "updated": updated}
