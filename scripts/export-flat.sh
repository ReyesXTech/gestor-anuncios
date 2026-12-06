#!/usr/bin/env bash
# Regenerate flat-export/ with all backend + frontend + automation files in one directory.
# Filenames are prefixed by their path hierarchy using __ separator.
# Run from anywhere: bash scripts/export-flat.sh

set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXPORT="$ROOT/flat-export"

cd "$ROOT"

rm -rf "$EXPORT"
mkdir -p "$EXPORT"

# ---------- helpers ----------
copy_file() {
    local src="$1"      # actual path relative to ROOT
    local dst_name="$2" # new prefixed name
    if [ -f "$src" ]; then
        cp "$src" "$EXPORT/$dst_name"
    fi
}

# ---------- root ----------
copy_file ".env.example"        "root__.env.example"
copy_file "README.md"           "root__README.md"
copy_file "CONVENTIONS.md"      "root__CONVENTIONS.md"

# ---------- backend files (flat, no __pycache__, no .venv) ----------
while IFS= read -r f; do
    rel="${f#backend/}"
    name="backend__${rel//\//__}"
    copy_file "$f" "$name"
done < <(find backend -type f \
    \( -name "*.py" -o -name "*.ini" -o -name "*.txt" -o -name "*.toml" \) \
    -not -path "*/.venv/*" \
    -not -path "*/__pycache__/*" \
    -not -name "*.bak*" \
    -not -name "*.pyc" \
    -not -empty \
    | sort)

# ---------- frontend files ----------
while IFS= read -r f; do
    rel="${f#frontend/}"
    name="frontend__${rel//\//__}"
    copy_file "$f" "$name"
done < <(find frontend -type f \
    \( -name "*.html" -o -name "*.css" -o -name "*.js" \) \
    -not -path "*/node_modules/*" \
    -not -name "*.bak*" \
    -not -empty \
    | sort)

# ---------- automation files ----------
# Includes .py and .sh from automation/ but EXCLUDES:
#   - .venv/                (venv local)
#   - chrome_profile/       (cookies de Facebook — privacidad)
#   - fb_cookies_backup.json (cookies)
#   - logs/                 (logs de ejecución)
#   - jobs/                 (logs por job)
#   - error_fb_*.png        (capturas de error)
#   - *.bak.*               (backups)
while IFS= read -r f; do
    rel="${f#automation/}"
    name="automation__${rel//\//__}"
    copy_file "$f" "$name"
done < <(find automation -type f \
    \( -name "*.py" -o -name "*.sh" -o -name "*.txt" -o -name "*.md" \) \
    -not -path "*/.venv/*" \
    -not -path "*/chrome_profile/*" \
    -not -path "*/__pycache__/*" \
    -not -path "*/logs/*" \
    -not -path "*/jobs/*" \
    -not -path "*/media/*" \
    -not -name "fb_cookies_backup.json" \
    -not -name "error_fb_*.png" \
    -not -name "*.bak*" \
    -not -name "*.pyc" \
    -not -empty \
    | sort)

# ---------- scripts ----------
while IFS= read -r f; do
    rel="${f#scripts/}"
    name="scripts__${rel//\//__}"
    copy_file "$f" "$name"
done < <(find scripts -type f -name "*.sh" | sort)

