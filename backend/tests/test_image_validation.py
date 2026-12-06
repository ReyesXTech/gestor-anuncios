"""Image upload validation: real bytes, not just content-type."""

import io

import pytest
from PIL import Image
from starlette.datastructures import Headers, UploadFile

from app.config import settings
from app.services.images import ImageValidationError, validate_upload


def _upload(data: bytes, content_type: str = "image/jpeg") -> UploadFile:
    return UploadFile(
        file=io.BytesIO(data),
        filename="test.jpg",
        headers=Headers({"content-type": content_type}),
    )


def _png_bytes(size=(2, 2)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "red").save(buf, format="PNG")
    return buf.getvalue()


def test_valid_image_passes():
    validate_upload(_upload(_png_bytes(), "image/png"), max_mb=5)


def test_fake_image_is_rejected():
    with pytest.raises(ImageValidationError):
        validate_upload(_upload(b"<html>not an image</html>", "image/jpeg"), max_mb=5)


def test_pixel_limit_is_enforced():
    original = settings.max_image_pixels
    try:
        settings.max_image_pixels = 1
        with pytest.raises(ImageValidationError):
            validate_upload(_upload(_png_bytes((10, 10)), "image/png"), max_mb=5)
    finally:
        settings.max_image_pixels = original
