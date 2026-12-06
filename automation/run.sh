#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
source .venv/bin/activate
mkdir -p logs
STAMP=$(date +%Y%m%d_%H%M%S)

cmd="${1:-publish}"
shift || true

case "$cmd" in
  login)   python fb_login_manual.py ;;
  publish) python facebook_orquestador.py "$@" 2>&1 | tee -a "logs/fb_$STAMP.log" ;;
  shell)   bash ;;
  *) echo "Uso: $0 [login|publish|shell] [args...]"; exit 1 ;;
esac
