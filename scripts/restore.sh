#!/usr/bin/env bash
# Restaura un backup en una base NUEVA para verificar sin tocar la real.
#
# Uso:
#   bash scripts/restore.sh --backup "$DATA_DIR/backups/backup-20261207_..."
#   bash scripts/restore.sh --backup DIR --target gestor_anuncios_verificacion
#
# No restaura uploads ni .env por defecto: son pasos manuales y destructivos.
set -euo pipefail

BACKUP=""
TARGET=""
PG_CONTAINER="${PG_CONTAINER:-postgres-gestor}"
PG_USER="${PG_USER:-gestor}"
STAMP="$(date +%Y%m%d_%H%M%S)"

while [ $# -gt 0 ]; do
    case "$1" in
        --backup) BACKUP="${2:-}"; shift 2 ;;
        --target) TARGET="${2:-}"; shift 2 ;;
        -h|--help)
            echo "Uso: bash scripts/restore.sh --backup DIR [--target DB]"
            exit 0
            ;;
        *) echo "Argumento desconocido: $1" >&2; exit 2 ;;
    esac
done

if [ -z "$BACKUP" ] || [ ! -f "$BACKUP/db.dump" ]; then
    echo "Falta --backup con un db.dump válido" >&2
    exit 2
fi
TARGET="${TARGET:-gestor_anuncios_restore_$STAMP}"

if docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d postgres -tAc \
    "SELECT 1 FROM pg_database WHERE datname='$TARGET'" | grep -q 1; then
    echo "La base destino ya existe: $TARGET" >&2
    echo "Elige otro --target o bórrala manualmente." >&2
    exit 2
fi

echo "Creando base de verificación: $TARGET"
docker exec "$PG_CONTAINER" createdb -U "$PG_USER" "$TARGET"
docker exec -i "$PG_CONTAINER" pg_restore -U "$PG_USER" -d "$TARGET" < "$BACKUP/db.dump"

echo "Restauración OK en $TARGET"
docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d "$TARGET" -tAc \
    "SET app.bypass_rls='on'; SELECT 'listings='||count(*) FROM listing; SELECT 'images='||count(*) FROM image;"
echo "Verifica y luego elimínala: docker exec $PG_CONTAINER dropdb -U $PG_USER $TARGET"
