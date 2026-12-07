"""System endpoints: config, publish placeholder, logs."""

from pathlib import Path

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.enums import Currency, PaymentMethod
from app.schemas import AppConfigOut, LogsOut, PublishResponse
from app.utils.logger import logger


router = APIRouter(prefix="/api", tags=["system"])


@router.get("/config", response_model=AppConfigOut)
def get_config():
    return AppConfigOut(
        max_images=settings.max_imgs,
        max_image_mb=settings.max_img_mb,
        user_phone=settings.user_phone,
        supported_currencies=[c.value for c in Currency],
        supported_payment_methods=[p.value for p in PaymentMethod],
    )


@router.post("/publish", response_model=PublishResponse)
def publish(db: Session = Depends(get_db)):
    logger.info("Publish requested (placeholder)")
    return PublishResponse(ok=True)


@router.get("/logs", response_model=LogsOut)
def get_logs(
    lines: int = Query(200, ge=1, le=2000),
):
    log_file: Path = settings.log_path / "app.log"
    if not log_file.exists():
        return LogsOut(lines=[])
    try:
        with log_file.open("r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()
        return LogsOut(lines=all_lines[-lines:])
    except OSError as e:
        logger.warning("Could not read logs: %s", e)
        return LogsOut(lines=[])
