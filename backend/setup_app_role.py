# -*- coding: utf-8 -*-
"""Crea/actualiza el rol no-superusuario de la app y sus permisos.

Se usa en instalaciones existentes. En Docker, el init script hace lo mismo
al crear un volumen nuevo.

Requiere en el .env:
    MIGRATION_DATABASE_URL=<url del rol owner>
    POSTGRES_APP_PASSWORD=<clave del rol gestor_app>

Uso:
    cd backend && python setup_app_role.py
"""
from __future__ import annotations

import os
import sys

import psycopg
from psycopg import sql

from app.config import settings


def main() -> int:
    app_password = (settings.postgres_app_password or "").strip()
    if not app_password:
        raise SystemExit("Falta POSTGRES_APP_PASSWORD en el entorno/.env")

    admin_url = settings.migration_database_url or settings.database_url
    if admin_url.startswith("postgresql+psycopg://"):
        admin_url = admin_url.replace("postgresql+psycopg://", "postgresql://", 1)
    dbname = admin_url.rsplit("/", 1)[-1]
    owner = admin_url.split("://", 1)[1].split(":", 1)[0]

    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL(
                "DO $$ BEGIN "
                "IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='gestor_app') THEN "
                "CREATE ROLE gestor_app LOGIN PASSWORD {}; "
                "ELSE "
                "ALTER ROLE gestor_app WITH LOGIN PASSWORD {}; "
                "END IF; END $$;"
            ).format(sql.Literal(app_password), sql.Literal(app_password))
        )
        conn.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO gestor_app").format(
                sql.Identifier(dbname)
            )
        )
        conn.execute("GRANT USAGE ON SCHEMA public TO gestor_app")
        conn.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE "
            "ON ALL TABLES IN SCHEMA public TO gestor_app"
        )
        conn.execute(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO gestor_app"
        )
        conn.execute(
            "GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO gestor_app"
        )
        conn.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO gestor_app"
            ).format(sql.Identifier(owner))
        )
        conn.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                "GRANT USAGE, SELECT ON SEQUENCES TO gestor_app"
            ).format(sql.Identifier(owner))
        )
    print("Rol gestor_app listo (no superusuario).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
