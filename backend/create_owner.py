# -*- coding: utf-8 -*-
"""Crea (o reutiliza) un owner para un workspace existente.

Sirve para dar acceso al tenant `local` que contiene los datos actuales,
antes de activar AUTH_MODE=required.

Uso (desde backend/, con el venv activo):
    python create_owner.py --email tu@email.com --password 'una-clave-larga'
    python create_owner.py --email tu@email.com --password '...' --tenant-slug local
"""
from __future__ import annotations

import argparse
import sys
from uuid import uuid4

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Membership, Tenant, User
from app.services.auth import get_user_by_email
from app.tenant.security import hash_password


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", default=None)
    parser.add_argument("--tenant-slug", default="local")
    parser.add_argument("--superadmin", action="store_true")
    args = parser.parse_args()

    if len(args.password) < 8:
        raise SystemExit("La contraseña debe tener al menos 8 caracteres")

    db = SessionLocal()
    try:
        tenant = db.execute(
            select(Tenant).where(Tenant.slug == args.tenant_slug)
        ).scalar_one_or_none()
        if tenant is None:
            raise SystemExit(f"No existe el workspace con slug '{args.tenant_slug}'")

        user = get_user_by_email(db, args.email)
        if user is None:
            user = User(
                id=uuid4(),
                email=args.email.strip().lower(),
                password_hash=hash_password(args.password),
                full_name=(args.name or "").strip() or None,
                is_active=True,
                is_superadmin=bool(args.superadmin),
            )
            db.add(user)
            db.flush()
            print(f"Usuario creado: {user.email}")
        else:
            user.password_hash = hash_password(args.password)
            user.is_active = True
            if args.superadmin:
                user.is_superadmin = True
            print(f"Usuario existente actualizado: {user.email}")

        membership = db.execute(
            select(Membership)
            .where(Membership.tenant_id == tenant.id)
            .where(Membership.user_id == user.id)
        ).scalar_one_or_none()
        if membership is None:
            db.add(
                Membership(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    role="owner",
                )
            )
            print(f"Membership owner creada en '{tenant.slug}'")
        else:
            membership.role = "owner"
            print(f"Membership existente actualizada a owner en '{tenant.slug}'")

        db.commit()
        print("Listo. Puedes iniciar sesión con ese email.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
