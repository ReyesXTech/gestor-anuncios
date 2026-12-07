# -*- coding: utf-8 -*-
"""Mueve las imágenes antiguas a uploads/<tenant_id>/ y actualiza la BD.

Las imágenes creadas antes del multi-tenant viven en `uploads/listing_*`.
Este script las mueve al prefijo del tenant y actualiza `image.relative_path`.
Es idempotente: si una ruta ya tiene el prefijo del tenant, la salta.

Uso (desde backend/, con el venv activo):
    python migrate_images_tenant.py --dry-run
    python migrate_images_tenant.py --apply
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from sqlalchemy import select, text, update

from app.config import settings
from app.database import SessionLocal
from app.models import Image


def _destination(relative_path: str, tenant_id: str) -> tuple[Path, Path, str]:
    root = settings.upload_path
    rel = relative_path
    if rel.startswith("uploads/"):
        rel = rel[len("uploads/"):]
    source = root / rel
    destination = root / tenant_id / rel
    new_relative = f"uploads/{tenant_id}/{rel}"
    return source, destination, new_relative


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.dry_run == args.apply:
        raise SystemExit("Indica exactamente uno: --dry-run o --apply")

    db = SessionLocal()
    moved = 0
    skipped = 0
    errors = 0
    try:
        # Maintenance scope: we need to see every tenant's rows.
        db.execute(text("SET LOCAL app.bypass_rls = 'on'"))
        images = db.execute(
            select(Image).execution_options(include_all_tenants=True)
        ).scalars().all()
        print(f"Imágenes en BD: {len(images)}")
        for img in images:
            tenant_id = str(img.tenant_id)
            if img.relative_path.startswith(f"uploads/{tenant_id}/"):
                skipped += 1
                continue
            source, destination, new_relative = _destination(
                img.relative_path, tenant_id
            )
            print(f"  {img.relative_path}")
            print(f"    -> {new_relative}")
            if args.apply:
                if not source.is_file():
                    print(f"    ! no existe: {source}")
                    errors += 1
                    continue
                if destination.exists():
                    print(f"    ! destino ya existe: {destination}")
                    errors += 1
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(destination))
                db.execute(
                    update(Image)
                    .where(Image.id == img.id)
                    .values(relative_path=new_relative)
                )
                moved += 1
        if args.apply and errors == 0:
            db.commit()
        elif args.apply:
            db.rollback()
            print("Rollback de BD: hubo errores; revisa los archivos movidos.")
        else:
            print("Dry-run: no se movió nada.")
        print(
            f"Resumen: movidas={moved} saltadas={skipped} errores={errors}"
        )
        if errors:
            return 1
        if args.dry_run:
            print("Para aplicar: python migrate_images_tenant.py --apply")
        else:
            print("Imágenes migradas. Reinicia el backend si estaba corriendo.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
