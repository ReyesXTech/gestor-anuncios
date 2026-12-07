#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
source .venv/bin/activate

DATA_DIR="${GESTOR_DATA_DIR:-$HOME/.local/share/gestor-anuncios}"
LOG_DIR="$DATA_DIR/automation/logs"
# Fallback mientras no se haya ejecutado scripts/migrate-data.sh
if [ ! -d "$LOG_DIR" ] && [ -d "logs" ]; then
  LOG_DIR="logs"
fi
mkdir -p "$LOG_DIR"
STAMP=$(date +%Y%m%d_%H%M%S)

cmd="${1:-publish}"
shift || true

case "$cmd" in
  login)   python fb_login_manual.py ;;
  publish) python facebook_orquestador.py "$@" 2>&1 | tee -a "$LOG_DIR/fb_$STAMP.log" ;;
  shell)   bash ;;
  *) echo "Uso: $0 [login|publish|shell] [args...]"; exit 1 ;;
esac
