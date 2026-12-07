"""Image storage: validation, save-as-is, and cleanup.

Reglas:
- La imagen se guarda TAL CUAL la sube el usuario (sin recompresión).
- Se preserva el formato original (JPG, PNG, WebP, GIF...).
- EXIF orientation se mantiene tal cual (los navegadores lo respetan).
- El nombre del archivo se reemplaza por un UUID + extensión original.
- Si se pasa listing_id, se guarda en uploads/listing_{id}/.
- Si falla cualquier archivo del lote, se borran los ya escritos (atómico).
"""

import io
import uuid
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError

from app.config import settings
from app.tenant.context import TenantNotResolved, current_tenant_id
from app.utils.logger import logger

ALLOWED_CONTENT_PREFIX = "image/"
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP"}

# Mapeo content-type → extensión. Si el content-type no está, se intenta
# deducir del filename del upload.
CT_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}


class ImageValidationError(Exception):
    """Raised when an uploaded file is not a valid, acceptable image."""


def validate_upload(file: UploadFile, max_mb: int) -> None:
    """Validate content type and size. Raises ImageValidationError."""
    if not file.content_type or not file.content_type.startswith(ALLOWED_CONTENT_PREFIX):
        raise ImageValidationError(
            f"'{file.filename}' is not an image (content-type: {file.content_type})"
        )

    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)

    if size > max_mb * 1024 * 1024:
        raise ImageValidationError(
            f"'{file.filename}' exceeds {max_mb} MB "
            f"(is {size / 1024 / 1024:.1f} MB)"
        )
    if size == 0:
        raise ImageValidationError(f"'{file.filename}' is empty")

    # Validate real bytes, not just the content-type header.
    data = file.file.read()
    file.file.seek(0)
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
            img.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ImageValidationError(
            f"'{file.filename}' no es una imagen válida"
        ) from exc

    if fmt not in ALLOWED_FORMATS:
        raise ImageValidationError(
            f"'{file.filename}' tiene un formato no permitido: {fmt or 'desconocido'}"
        )
    if width * height > settings.max_image_pixels:
        raise ImageValidationError(
            f"'{file.filename}' excede el límite de píxeles "
            f"({settings.max_image_pixels:,})"
        )


def _resolve_extension(file: UploadFile) -> str:
    """Extensión final para el archivo guardado."""
    ct = (file.content_type or "").lower().split(";")[0].strip()
    if ct in CT_TO_EXT:
        return CT_TO_EXT[ct]
    # Fallback: extensión del filename original (sanitizada)
    if file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext and len(ext) <= 8 and ext[1:].isalnum():
            return ext
    return ".jpg"  # última red


def _tenant_upload_root() -> Path:
    tenant_id = current_tenant_id()
    if tenant_id is None:
        raise TenantNotResolved()
    root = settings.upload_path / str(tenant_id)
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_upload(file: UploadFile, listing_id: int | None = None) -> Path:
    """
    Guarda el archivo tal cual. NO convierte ni recomprime.
    Devuelve la ruta final en disco.
    """
    file.file.seek(0)
    data = file.file.read()
    file.file.seek(0)

    ext = _resolve_extension(file)
    filename = f"{uuid.uuid4().hex}{ext}"
    root = _tenant_upload_root()

    if listing_id is not None:
        subdir = root / f"listing_{listing_id}"
        subdir.mkdir(parents=True, exist_ok=True)
        dest = subdir / filename
    else:
        dest = root / filename

    with dest.open("wb") as f:
        f.write(data)

    logger.info(
        "Image stored: %s (%.1f KB, %s)",
        dest.relative_to(settings.upload_path),
        len(data) / 1024,
        file.content_type,
    )
    return dest


def process_uploads(files: list[UploadFile], listing_id: int | None = None) -> list[Path]:
    """Procesa un lote de uploads. Limpia lo escrito si algo falla."""
    written: list[Path] = []
    try:
        for f in files:
            validate_upload(f, settings.max_img_mb)
            written.append(save_upload(f, listing_id=listing_id))
        return written
    except Exception:
        for p in written:
            delete_file(p)
        raise


def delete_file(path: Path) -> None:
    """Delete a file, tolerant to missing files."""
    try:
        path.unlink(missing_ok=True)
    except OSError as e:
        logger.warning("Could not delete image file %s: %s", path, e)


def delete_relative(relative_path: str) -> None:
    """
    Delete by relative path as stored in DB.

    Soporta:
      - 'uploads/abc.jpg'                (formato viejo)
      - 'uploads/listing_73/abc.jpg'     (formato nuevo)
    """
    rel = relative_path
    if rel.startswith("uploads/"):
        rel = rel[len("uploads/"):]
    delete_file(settings.upload_path / rel)
