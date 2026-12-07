from app.tenant.context import DEFAULT_TENANT_ID, set_current_tenant
set_current_tenant(DEFAULT_TENANT_ID)
# -*- coding: utf-8 -*-
"""
Actualiza el contact_phone de TODOS los listings.

Uso:
    python update_contact_phone.py                # dry-run (solo muestra)
    python update_contact_phone.py --apply        # aplica los cambios
    python update_contact_phone.py --phone=+5350000000   # override del número

Por defecto toma el número de settings.user_phone (env USER_PHONE).
"""
import argparse
import sys
from collections import Counter

from sqlalchemy import func, select

from app.config import settings
from app.database import SessionLocal
from app.models import Listing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true",
                    help="Escribe los cambios en la BD (sin esto, dry-run)")
    ap.add_argument("--phone", default=None,
                    help="Número a poner. Si no se da, usa settings.user_phone.")
    args = ap.parse_args()

    target = (args.phone or settings.user_phone or "").strip()
    if not target:
        print("✗ No hay número objetivo. Define USER_PHONE en .env "
              "o pasa --phone=+53XXXXXXXX")
        sys.exit(2)

    if not (target.startswith("+53") and len(target) == 11 and target[3:].isdigit()):
        print(f"✗ Número inválido: {target!r}. Esperado +53XXXXXXXX (11 chars).")
        sys.exit(2)

    print(f"📞 Número objetivo: {target}")
    print(f"📝 Modo: {'APLICAR' if args.apply else 'DRY-RUN (no escribe)'}")
    print()

    with SessionLocal() as db:
        total = db.scalar(select(func.count(Listing.id))) or 0
        ya_ok = db.scalar(
            select(func.count(Listing.id)).where(Listing.contact_phone == target)
        ) or 0
        a_cambiar = total - ya_ok

        print(f"Total listings:              {total}")
        print(f"Ya tienen {target}:   {ya_ok}")
        print(f"A cambiar:                   {a_cambiar}")
        print()

        if a_cambiar == 0:
            print("✓ Nada que hacer. Todos ya tienen ese número.")
            return

        # Distribución actual (top 10)
        rows = db.execute(
            select(Listing.contact_phone, func.count(Listing.id).label("cnt"))
            .group_by(Listing.contact_phone)
            .order_by(func.count(Listing.id).desc())
            .limit(10)
        ).all()
        print("📊 Distribución actual (top 10):")
        for phone, cnt in rows:
            mark = "  ← ya es el objetivo" if phone == target else ""
            print(f"   {str(phone):<14}  {cnt:>5}  listings{mark}")
        print()

        if not args.apply:
            print("ℹ️  Dry-run. Para aplicar: python update_contact_phone.py --apply")
            return

        # Aplicar
        result = db.execute(
            select(Listing).where(Listing.contact_phone != target)
        )
        n = 0
        for listing in result.scalars():
            listing.contact_phone = target
            n += 1

        db.commit()
        print(f"✓ ACTUALIZADOS {n} listings a {target}")

        # Verificar
        after = db.scalar(
            select(func.count(Listing.id)).where(Listing.contact_phone == target)
        ) or 0
        print(f"✓ Verificación: {after}/{total} listings ahora tienen {target}")


if __name__ == "__main__":
    main()
