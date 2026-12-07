from app.tenant.context import DEFAULT_TENANT_ID, set_current_tenant
set_current_tenant(DEFAULT_TENANT_ID)
# -*- coding: utf-8 -*-
"""
Añade un número adicional a extra_phones de TODOS los listings.

Uso:
    python add_extra_phone.py --phone=+5350000000                # dry-run
    python add_extra_phone.py --phone=+5350000000 --apply        # aplica
"""
import argparse
import sys
from collections import Counter

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Listing


def validar(phone: str) -> bool:
    return phone.startswith("+53") and len(phone) == 11 and phone[3:].isdigit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phone", required=True,
                    help="Número a añadir. Formato +53XXXXXXXX (11 chars).")
    ap.add_argument("--apply", action="store_true",
                    help="Escribe los cambios en la BD (sin esto, dry-run)")
    args = ap.parse_args()

    target = args.phone.strip()
    if not validar(target):
        print(f"✗ Número inválido: {target!r}. Esperado +53XXXXXXXX (11 chars).")
        sys.exit(2)

    print(f"📞 Añadir a extra_phones: {target}")
    print(f"📝 Modo: {'APLICAR' if args.apply else 'DRY-RUN (no escribe)'}")
    print()

    with SessionLocal() as db:
        total = db.scalar(select(func.count(Listing.id))) or 0
        todos = db.execute(select(Listing)).scalars().all()

        ya_lo_tiene = 0
        a_agregar = 0
        ya_en_principal = 0

        for lst in todos:
            extras = list(lst.extra_phones or [])
            if target in extras:
                ya_lo_tiene += 1
            elif lst.contact_phone == target:
                # Ya es el principal, no lo duplicamos en extras
                ya_en_principal += 1
            else:
                a_agregar += 1

        print(f"Total listings:              {total}")
        print(f"Ya lo tienen en extras:      {ya_lo_tiene}")
        print(f"Ya lo tienen como principal: {ya_en_principal}")
        print(f"A agregar:                   {a_agregar}")
        print()

        # Mostrar cuántos listings tienen extras ya (para saber qué hay)
        con_extras = sum(1 for l in todos if l.extra_phones)
        print(f"Listings con algún extra ya: {con_extras}")
        if con_extras > 0:
            print("   (muestra de extras actuales, primeras 5 listas no vacías):")
            cnt = 0
            for lst in todos:
                if lst.extra_phones:
                    print(f"   id={lst.id}  extras={list(lst.extra_phones)}")
                    cnt += 1
                    if cnt >= 5:
                        break
        print()

        if a_agregar == 0:
            print("✓ Nada que hacer.")
            return

        if not args.apply:
            print("ℹ️  Dry-run. Para aplicar: python add_extra_phone.py "
                  f"--phone={target} --apply")
            return

        # Aplicar
        n = 0
        for lst in todos:
            extras = list(lst.extra_phones or [])
            if target in extras:
                continue
            if lst.contact_phone == target:
                continue
            extras.append(target)
            lst.extra_phones = extras
            n += 1

        db.commit()
        print(f"✓ ACTUALIZADOS {n} listings (+{target} en extra_phones)")

        # Verificar
        after = 0
        for lst in db.execute(select(Listing)).scalars().all():
            if target in (lst.extra_phones or []):
                after += 1
        print(f"✓ Verificación: {after} listings tienen {target} en extras")


if __name__ == "__main__":
    main()
