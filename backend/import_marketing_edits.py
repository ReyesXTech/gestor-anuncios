from app.tenant.context import DEFAULT_TENANT_ID, set_current_tenant
set_current_tenant(DEFAULT_TENANT_ID)
# -*- coding: utf-8 -*-
"""Aplica un JSON con ediciones de {id, title, description} sobre los listings.

Uso:
    python import_marketing_edits.py marketing_edits.json          # dry-run
    python import_marketing_edits.py marketing_edits.json --apply  # aplica
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Listing

MAX_TITLE = 300
MAX_DESC = 100_000


def cargar_edits(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        print("ERROR: el JSON debe ser una lista.")
        sys.exit(2)
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            print(f"ERROR: item {i} no es objeto.")
            sys.exit(2)
        for k in ("id", "title", "description"):
            if k not in item:
                print(f"ERROR: item {i} sin '{k}'.")
                sys.exit(2)
    return data


def validar(edits):
    for it in edits:
        if not isinstance(it["id"], int):
            print(f"ERROR: id no entero: {it['id']!r}")
            sys.exit(2)
        t = (it["title"] or "").strip()
        d = (it["description"] or "").strip()
        if not t:
            print(f"ERROR: id={it['id']}: title vacio.")
            sys.exit(2)
        if not d:
            print(f"ERROR: id={it['id']}: description vacia.")
            sys.exit(2)
        if len(t) > MAX_TITLE:
            print(f"ERROR: id={it['id']}: title > {MAX_TITLE}.")
            sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json_file", type=Path)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    if not args.json_file.is_file():
        print(f"ERROR: no existe {args.json_file}")
        sys.exit(2)

    edits = cargar_edits(args.json_file)
    validar(edits)
    print(f"Ediciones cargadas: {len(edits)}")
    print(f"Modo: {'APLICAR' if args.apply else 'DRY-RUN'}")
    print()

    with SessionLocal() as db:
        ids = [it["id"] for it in edits]
        listings = {
            l.id: l for l in
            db.execute(select(Listing).where(Listing.id.in_(ids)))
              .scalars().all()
        }
        faltantes = [i for i in ids if i not in listings]
        if faltantes:
            print(f"AVISO: {len(faltantes)} IDs no existen: {faltantes[:10]}")

        cambios_title = 0
        cambios_desc = 0
        backup = {}

        for it in edits:
            lst = listings.get(it["id"])
            if lst is None:
                continue
            t_new = it["title"].strip()
            d_new = it["description"].strip()
            t_old = lst.title or ""
            d_old = lst.description or ""
            changed = False

            if t_new != t_old:
                cambios_title += 1
                backup[it["id"]] = {"title": t_old, "description": d_old}
                changed = True
            if d_new != d_old:
                if it["id"] not in backup:
                    backup[it["id"]] = {"title": t_old, "description": d_old}
                cambios_desc += 1
                changed = True

            if changed:
                marca_t = "T" if t_new != t_old else " "
                marca_d = "D" if d_new != d_old else " "
                print(f"  id={lst.id:>4}  [{marca_t}{marca_d}]  {(lst.identifier or '—')[:15]}")

        print()
        print(f"Resumen: {cambios_title} titulos, {cambios_desc} descripciones. "
              f"({len(backup)} listings afectados)")

        if not args.apply:
            print()
            print("Dry-run. Para aplicar:")
            print(f"   python {args.json_file.name.replace('marketing_edits.json', 'import_marketing_edits.py')} {args.json_file} --apply")
            return

        if not backup:
            print("Nada que cambiar.")
            return

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = Path(f"marketing_backup_{stamp}.json")
        backup_path.write_text(
            json.dumps(backup, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Backup: {backup_path}")

        for it in edits:
            lst = listings.get(it["id"])
            if lst is None:
                continue
            lst.title = it["title"].strip()
            lst.description = it["description"].strip()

        db.commit()
        print(f"OK: ACTUALIZADOS {len(backup)} listings.")


if __name__ == "__main__":
    main()
