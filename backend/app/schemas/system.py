"""System/config schemas."""

from pydantic import BaseModel


class AppConfigOut(BaseModel):
    max_images: int
    max_image_mb: int
    user_phone: str
    supported_currencies: list[str]
    supported_payment_methods: list[str]


class PublishResponse(BaseModel):
    ok: bool


class LogsOut(BaseModel):
    lines: list[str]
