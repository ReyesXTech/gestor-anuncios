#!/usr/bin/env bash
# Activa o desactiva los hooks locales de git.
#   bash scripts/install-hooks.sh            # activar
#   bash scripts/install-hooks.sh --uninstall  # desactivar
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "${1:-}" = "--uninstall" ]; then
    git -C "$ROOT" config --unset core.hooksPath || true
    echo "Hooks desactivados (core.hooksPath eliminado)."
    exit 0
fi

git -C "$ROOT" config core.hooksPath .githooks
chmod +x "$ROOT/.githooks/pre-commit" "$ROOT/.githooks/check_staged.py"
echo "Hooks activados: core.hooksPath=$(git -C "$ROOT" config --get core.hooksPath)"
echo "Prueba: python3 .githooks/check_staged.py --all"
