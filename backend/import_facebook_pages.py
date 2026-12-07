# -*- coding: utf-8 -*-
"""Importa páginas de Facebook desde un JSON local (fuera del repositorio).

Formato:
{
  "default_page": "Mi página principal",
  "categories": {
    "casas": "Mi página de casas",
    "alimentos": "Mi página de alimentos"
  }
}

El nombre debe coincidir EXACTAMENTE con el que muestra Facebook.
Es idempotente: si la página ya existe (sin distinguir mayúsculas), la reutiliza.

Uso (desde backend/, con el venv activo):
    python import_facebook_pages.py --dry-run
    python import_facebook_pages.py --file ~/.local/share/gestor-anuncios/legacy/facebook_pages.json
    python import_facebook_pages.py --apply
"""
from __future__ import annotations

from app.tenant.context import DEFAULT_TENANT_ID, set_current_tenant
set_current_tenant(DEFAULT_TENANT_ID)

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Category, FacebookPage


DEFAULT_FILE = (
    Path(
        os.environ.get(
            "GESTOR_DATA_DIR", Path.home() / ".local/share/gestor-anuncios"
        )
    ).expanduser()
    / "legacy"
    / "facebook_pages.json"
)


def _find_page(db, name: str) -> FacebookPage | None:
    return db.execute(
        select(FacebookPage).where(func.lower(FacebookPage.name) == name.lower())
    ).scalar_one_or_none()


def _load(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"No existe el archivo: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"JSON inválido en {path}: {e}")
    if not isinstance(data, dict):
        raise SystemExit("El JSON debe ser un objeto con 'default_page' y 'categories'.")
    return data


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if args.dry_run == args.apply:
        raise SystemExit("Indica exactamente uno: --dry-run o --apply")

    data = _load(args.file)
    categories_map: dict[str, str] = data.get("categories") or {}
    default_page: str | None = (data.get("default_page") or "").strip() or None

    if not categories_map and not default_page:
        raise SystemExit("El JSON no define 'categories' ni 'default_page'.")

    names: list[str] = []
    for name in list(categories_map.values()) + ([default_page] if default_page else []):
        name = (name or "").strip()
        if name and name not in names:
            names.append(name)

    db = SessionLocal()
    try:
        print(f"Archivo: {args.file}")
        print(f"Modo: {'DRY-RUN' if args.dry_run else 'APPLY'}")
        print(f"Páginas a asegurar: {len(names)}")

        created = 0
        reused = 0
        page_by_name: dict[str, FacebookPage | None] = {}

        for name in names:
            existing = _find_page(db, name)
            page_by_name[name] = existing
            if existing is None:
                created += 1
                print(f"  + crear: {name}")
                if not args.dry_run:
                    page = FacebookPage(name=name, is_active=True)
                    db.add(page)
                    db.flush()
                    page_by_name[name] = page
            else:
                reused += 1
                print(f"  = reutilizar: {name} (id={existing.id})")

        if default_page:
            print(f"  ★ predeterminada: {default_page}")
            if not args.dry_run:
                for page in db.execute(select(FacebookPage)).scalars():
                    page.is_default = page.name.lower() == default_page.lower()
                db.flush()

        assigned = 0
        missing = 0
        for slug, page_name in categories_map.items():
            page_name = (page_name or "").strip()
            if not page_name:
                continue
            category = db.execute(
                select(Category).where(Category.slug == slug)
            ).scalar_one_or_none()
            if category is None:
                print(f"  ! categoría no encontrada: {slug}")
                missing += 1
                continue
            if page_name not in page_by_name:
                print(f"  ! página no definida en el JSON: {page_name}")
                missing += 1
                continue
            page = page_by_name[page_name]
            assigned += 1
            if page is not None:
                print(f"  → {slug} => {page.name} (id={page.id})")
            else:
                print(f"  → {slug} => {page_name} (se creará)")
            if not args.dry_run:
                if page is None:
                    print(f"  ! página no resuelta: {page_name}")
                    missing += 1
                    continue
                category.facebook_page_id = page.id

        if not args.dry_run:
            db.commit()

        print("\nResumen:")
        print(f"  páginas nuevas:      {created}")
        print(f"  páginas reutilizadas:{reused}")
        print(f"  categorías asignadas:{assigned}")
        print(f"  incidencias:         {missing}")
        if args.dry_run:
            print("\nDry-run: no se escribió nada. Repite con --apply.")
        return 0 if missing == 0 else 1
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
