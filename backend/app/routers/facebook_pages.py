"""Facebook page endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.facebook_page import FacebookPageIn, FacebookPageOut
from app.services.facebook_pages import (
    create_page,
    delete_page,
    get_page,
    get_page_with_count,
    list_pages,
    update_page,
)


router = APIRouter(prefix="/api/facebook-pages", tags=["facebook-pages"])


@router.get("", response_model=list[FacebookPageOut])
def list_endpoint(db: Session = Depends(get_db)):
    return list_pages(db)


@router.get("/{page_id}", response_model=FacebookPageOut)
def get_endpoint(page_id: int, db: Session = Depends(get_db)):
    data = get_page_with_count(db, page_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Facebook page not found")
    return data


@router.post("", response_model=FacebookPageOut, status_code=201)
def create_endpoint(payload: FacebookPageIn, db: Session = Depends(get_db)):
    try:
        page = create_page(db, payload)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    db.commit()
    return get_page_with_count(db, page.id)


@router.put("/{page_id}", response_model=FacebookPageOut)
def update_endpoint(
    page_id: int, payload: FacebookPageIn, db: Session = Depends(get_db)
):
    page = get_page(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Facebook page not found")
    try:
        page = update_page(db, page, payload)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    db.commit()
    return get_page_with_count(db, page.id)


@router.delete("/{page_id}", status_code=204)
def delete_endpoint(page_id: int, db: Session = Depends(get_db)):
    page = get_page(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Facebook page not found")
    delete_page(db, page)
    db.commit()
    return None
