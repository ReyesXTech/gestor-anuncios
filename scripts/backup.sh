#!/usr/bin/env bash
# Backup auditable: PostgreSQL + uploads + .env, con checksums y retención.
#
# Uso:
#   bash scripts/backup.sh
#   GESTOR_DATA_DIR=/ruta PG_CONTAINER=postgres-gestor bash scripts/backup.sh
#
# Salida: $DATA_DIR/backups/backup-<timestamp>/
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${GESTOR_DATA_DIR:-$HOME/.local/share/gestor-anuncios}"
PG_CONTAINER="${PG_CONTAINER:-postgres-gestor}"
PG_USER="${PG_USER:-gestor}"
PG_DB="${PG_DB:-gestor_anuncios}"
KEEP="${BACKUP_KEEP:-14}"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="$DATA_DIR/backups/backup-$STAMP"

mkdir -p "$OUT"
chmod 700 "$DATA_DIR/backups" "$OUT"

echo "Backup -> $OUT"
docker exec "$PG_CONTAINER" pg_dump -U "$PG_USER" -Fc "$PG_DB" > "$OUT/db.dump"
tar czf "$OUT/uploads.tar.gz" -C "$DATA_DIR" uploads
cp "$DATA_DIR/.env" "$OUT/env.backup"
chmod 600 "$OUT/env.backup"
sha256sum "$OUT/db.dump" "$OUT/uploads.tar.gz" > "$OUT/SHA256SUMS"

echo "OK: $(du -sh "$OUT" | cut -f1) en $OUT"
echo "DB: $(du -h "$OUT/db.dump" | cut -f1) · uploads: $(du -h "$OUT/uploads.tar.gz" | cut -f1)"

# Retención: conserva los últimos N backups.
mapfile -t OLD < <(find "$DATA_DIR/backups" -maxdepth 1 -mindepth 1 -type d -name 'backup-*' | sort | head -n -"$KEEP")
for d in "${OLD[@]:-}"; do
    [ -n "$d" ] && rm -rf "$d" && echo "Rotado: $d"
done
