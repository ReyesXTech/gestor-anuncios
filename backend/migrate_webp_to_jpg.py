"""
Migra uploads/*.webp → uploads/*.jpg + actualiza image.relative_path en BD.

A prueba de balas:
  - Idempotente (si ya está migrado, no hace nada).
  - Si un archivo falla, continúa con los demás y los reporta al final.
  - No borra un .webp hasta que el .jpg esté confirmado en disco.
  - Actualiza la BD solo después de que el archivo exista en disco.
"""
from app.tenant.context import DEFAULT_TENANT_ID, set_current_tenant
set_current_tenant(DEFAULT_TENANT_ID)
from pathlib import Path
import sys

# Asegurar que 'app' sea importable desde cualquier cwd
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image as PILImage, ImageOps
from app.config import settings
from app.database import SessionLocal
from app.models import Image as ImageRow

UPLOADS: Path = settings.upload_path

print(f"UPLOADS = {UPLOADS}")
print(f"Existe: {UPLOADS.is_dir()}")
print()


def convert_one(webp_path: Path) -> tuple[bool, str]:
    """Convierte un .webp a .jpg. Devuelve (ok, mensaje)."""
    jpg_path = webp_path.with_suffix(".jpg")

    # Caso 1: ya existe el .jpg → borrar el .webp (idempotente)
    if jpg_path.exists():
        try:
            webp_path.unlink()
            return True, f"ya existía {jpg_path.name}, .webp eliminado"
        except OSError as e:
            return False, f"no se pudo borrar .webp: {e}"

    # Caso 2: convertir
    try:
        img = PILImage.open(webp_path)
        img.load()
    except Exception as e:
        return False, f"no se pudo abrir: {e}"

    img = ImageOps.exif_transpose(img)

    # Aplanar alfa sobre blanco (JPG no soporta transparencia)
    if img.mode in ("RGBA", "LA"):
        bg = PILImage.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")

    try:
        img.save(jpg_path, format="JPEG", quality=90, optimize=True, progressive=True)
    except Exception as e:
        return False, f"no se pudo guardar .jpg: {e}"

    # Verificar que el .jpg quedó en disco y es válido
    if not jpg_path.is_file() or jpg_path.stat().st_size == 0:
        return False, ".jpg no se creó o quedó vacío"

    try:
        PILImage.open(jpg_path).verify()
    except Exception as e:
        jpg_path.unlink(missing_ok=True)
        return False, f".jpg corrupto, eliminado: {e}"

    # Ahora sí, borrar el .webp
    try:
        webp_path.unlink()
    except OSError as e:
        return False, f".jpg OK pero no se pudo borrar .webp: {e}"

    return True, "convertido"


def main() -> int:
    # ══════════════════════════════════════════════════════════════
    # FASE 1: convertir archivos en disco
    # ══════════════════════════════════════════════════════════════
    webps = sorted(UPLOADS.glob("*.webp"))
    print(f"[FASE 1] {len(webps)} archivos .webp en disco")

    converted: dict[str, str] = {}
    failed: list[tuple[str, str]] = []

    for i, webp in enumerate(webps, 1):
        ok, msg = convert_one(webp)
        if ok:
            converted[webp.stem + ".webp"] = webp.stem + ".jpg"
            print(f"  [{i}/{len(webps)}] ✓ {webp.name}  ({msg})")
        else:
            failed.append((webp.name, msg))
            print(f"  [{i}/{len(webps)}] ✗ {webp.name}  ({msg})")

    print(f"\n  Convertidos: {len(converted)}")
    print(f"  Fallidos:    {len(failed)}")
    for name, msg in failed:
        print(f"    ✗ {name}: {msg}")

    # ══════════════════════════════════════════════════════════════
    # FASE 2: actualizar BD
    # ══════════════════════════════════════════════════════════════
    print()
    print("[FASE 2] Actualizando image.relative_path en BD")

    db = SessionLocal()
    try:
        rows = (
            db.query(ImageRow)
            .filter(ImageRow.relative_path.like("%.webp"))
            .all()
        )
        print(f"  Filas con .webp: {len(rows)}")

        updated = 0
        orphans: list[str] = []
        not_convertible: list[str] = []

        for row in rows:
            old = row.relative_path                       # "uploads/abc.webp"
            name = Path(old).name                         # "abc.webp"
            stem = Path(old).stem                         # "abc"
            new_name = f"{stem}.jpg"                      # "abc.jpg"
            new_rel = f"uploads/{new_name}"

            # ¿Existe ya el .jpg en disco?
            if (UPLOADS / new_name).is_file():
                row.relative_path = new_rel
                updated += 1
            elif (UPLOADS / name).is_file():
                # El .webp sigue ahí (no se convirtió). No tocamos la BD.
                not_convertible.append(old)
            else:
                # Ni .jpg ni .webp en disco: la fila es huérfana
                orphans.append(old)

        db.commit()
        print(f"  ✓ Filas actualizadas:  {updated}")
        print(f"  ⚠ Filas NO convertibles (webp aún en disco): {len(not_convertible)}")
        for p in not_convertible[:10]:
            print(f"      {p}")
        print(f"  ⚠ Filas huérfanas (sin archivo): {len(orphans)}")
        for p in orphans[:10]:
            print(f"      {p}")

        # Verificación final
        print()
        print("[VERIFICACIÓN]")
        total = db.query(ImageRow).count()
        still_webp = db.query(ImageRow).filter(ImageRow.relative_path.like("%.webp")).count()
        jpgs = db.query(ImageRow).filter(ImageRow.relative_path.like("%.jpg")).count()
        print(f"  Total filas:  {total}")
        print(f"  Con .webp:    {still_webp}  (esperado 0)")
        print(f"  Con .jpg:     {jpgs}")

        return 0 if (still_webp == 0 and not failed) else 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
