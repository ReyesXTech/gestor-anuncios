#!/usr/bin/env bash
# Migra (o revierte) los datos de runtime del repositorio a DATA_DIR.
#
# Uso:
#   bash scripts/migrate-data.sh                 # dry-run (no mueve nada)
#   bash scripts/migrate-data.sh --apply         # migra
#   bash scripts/migrate-data.sh --rollback --apply   # revierte
#
# DATA_DIR por defecto: ~/.local/share/gestor-anuncios
# Override: GESTOR_DATA_DIR=/ruta bash scripts/migrate-data.sh --apply
#
# Todo queda registrado en $DATA_DIR/migration-<timestamp>.log
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${GESTOR_DATA_DIR:-$HOME/.local/share/gestor-anuncios}"
MODE="dry-run"
ACTION="migrate"

usage() {
    sed -n '2,14p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 1
}

for arg in "$@"; do
    case "$arg" in
        --apply) MODE="apply" ;;
        --dry-run) MODE="dry-run" ;;
        --rollback) ACTION="rollback" ;;
        --data-dir=*) DATA_DIR="${arg#--data-dir=}" ;;
        -h|--help) usage ;;
        *) echo "Argumento desconocido: $arg"; usage ;;
    esac
done

DATA_DIR="$(realpath -m "$DATA_DIR")"
case "$DATA_DIR" in
    "$ROOT"|"$ROOT"/*)
        echo "ERROR: DATA_DIR no puede estar dentro del repositorio: $DATA_DIR" >&2
        exit 2
        ;;
esac

STAMP="$(date +%Y%m%d_%H%M%S)"
LOG_FILE="$DATA_DIR/migration-$STAMP.log"
ERRORS=0

mkdir -p "$DATA_DIR"
chmod 700 "$DATA_DIR"

log() {
    local msg="[$(date +%H:%M:%S)] $*"
    echo "$msg"
    echo "$msg" >> "$LOG_FILE"
}

move_entry() {
    local src="$1"
    local dest="$2"

    if [ ! -e "$src" ]; then
        log "SKIP  (no existe): $src"
        return 0
    fi
    if [ -e "$dest" ]; then
        log "ERROR (destino ya existe): $dest"
        ERRORS=1
        return 0
    fi

    log "MOVE  $src"
    log "   -> $dest"
    if [ "$MODE" = "apply" ]; then
        mkdir -p "$(dirname "$dest")"
        mv -- "$src" "$dest"
    fi
}

migrate_pair() {
    local rel_src="$1"
    local rel_dest="$2"
    if [ "$ACTION" = "migrate" ]; then
        move_entry "$ROOT/$rel_src" "$DATA_DIR/$rel_dest"
    else
        move_entry "$DATA_DIR/$rel_dest" "$ROOT/$rel_src"
    fi
}

log "============================================================"
log "Gestor de Anuncios — migración de datos"
log "  acción:  $ACTION"
log "  modo:    $MODE"
log "  repo:    $ROOT"
log "  DATA_DIR:$DATA_DIR"
log "  usuario: $(id -un)@$(hostname)"
log "============================================================"

# Runtime principal
migrate_pair "uploads" "uploads"
migrate_pair "logs" "logs"
migrate_pair "backups" "legacy/backups"
migrate_pair ".env" ".env"

# Automatización (Pydoll / Chrome)
migrate_pair "automation/chrome_profile" "chrome_profile"
migrate_pair "automation/logs" "automation/logs"
migrate_pair "automation/fb_cookies_backup.json" "fb_cookies_backup.json"
migrate_pair "automation/estado_lote.json" "estado_lote.json"
migrate_pair "automation/publish_state.json" "publish_state.json"

# Backups antiguos de .env (contienen secretos)
if [ "$ACTION" = "migrate" ]; then
    for f in "$ROOT"/.env.bak.*; do
        [ -e "$f" ] || continue
        move_entry "$f" "$DATA_DIR/legacy/env/$(basename "$f")"
    done
else
    for f in "$DATA_DIR"/legacy/env/*; do
        [ -e "$f" ] || continue
        move_entry "$f" "$ROOT/$(basename "$f")"
    done
fi

if [ "$MODE" = "apply" ] && [ -f "$DATA_DIR/.env" ]; then
    chmod 600 "$DATA_DIR/.env"
fi

log "============================================================"
if [ "$ERRORS" -ne 0 ]; then
    log "RESULTADO: hubo errores. Revisa los mensajes ERROR."
    log "No se ha borrado nada; resuelve los conflictos y repite."
    exit 1
fi
if [ "$MODE" = "dry-run" ]; then
    log "RESULTADO: dry-run correcto. No se movió nada."
    log "Para aplicar: bash scripts/migrate-data.sh --apply"
    [ "$ACTION" = "rollback" ] && log "Rollback dry-run: bash scripts/migrate-data.sh --rollback --apply"
elif [ "$ACTION" = "migrate" ]; then
    log "RESULTADO: migración aplicada."
    log "Reinicia el backend para que cargue $DATA_DIR/.env"
    log "Rollback: bash scripts/migrate-data.sh --rollback --apply"
else
    log "RESULTADO: rollback aplicado. Los datos volvieron al repositorio."
    log "Reinicia el backend (volverá a usar el .env legacy)."
    log "Volver a migrar: bash scripts/migrate-data.sh --apply"
fi

# Pendiente consciente (Fase 1): automation/jobs y automation/diagnostico
# siguen dentro del repo porque el manager de jobs aún no conoce DATA_DIR.
log "Nota: automation/jobs y automation/diagnostico se migrarán en Fase 1."
