#!/usr/bin/env bash
# Full environment check for the "Gestor de Anuncios" project.
# Usage: from the project root or from backend/ -> bash scripts/check.sh
#
# NOTE: always run as `bash scripts/check.sh`, not `./scripts/check.sh`,
# because the script ends with `exit 1` on failures and would close the shell.

set -u

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[0;33m'; CYAN='\033[0;36m'; DIM='\033[2m'; NC='\033[0m'
OK="${GREEN}✓${NC}"; FAIL="${RED}✗${NC}"; WARN="${YELLOW}!${NC}"

fallos=0; avisos=0
ok()   { echo -e "  ${OK} $1"; }
fail() { echo -e "  ${FAIL} $1"; fallos=$((fallos+1)); }
warn() { echo -e "  ${WARN} $1"; avisos=$((avisos+1)); }
sec()  { echo -e "\n${CYAN}=== $1 ===${NC}"; }

# --- Locate project root ---
if [ -f "backend/app/main.py" ]; then
    ROOT="$(pwd)"
elif [ -f "../backend/app/main.py" ]; then
    ROOT="$(cd .. && pwd)"
elif [ -f "app/main.py" ]; then
    ROOT="$(cd .. && pwd)"
else
    echo -e "${RED}Cannot find backend/app/main.py. Run from the root or from backend/.${NC}"
    exit 2
fi

DATA_DIR="${GESTOR_DATA_DIR:-$HOME/.local/share/gestor-anuncios}"
ENV_FILE="$DATA_DIR/.env"; [ -f "$ENV_FILE" ] || ENV_FILE="$ROOT/.env"
UPLOADS_DIR="$DATA_DIR/uploads"; [ -d "$UPLOADS_DIR" ] || UPLOADS_DIR="$ROOT/uploads"
LOGS_DIR="$DATA_DIR/logs"; [ -d "$LOGS_DIR" ] || LOGS_DIR="$ROOT/logs"

echo -e "${CYAN}Checking: $ROOT${NC}"
echo -e "${DIM}$(date)${NC}"
echo -e "${DIM}DATA_DIR: $DATA_DIR${NC}"

# ============ 1. System ============
sec "System"

if command -v python3 >/dev/null 2>&1; then
    PYVER=$(python3 --version | awk '{print $2}')
    case "$PYVER" in
        3.10.*|3.11.*|3.12.*|3.13.*) ok "Python $PYVER" ;;
        *) warn "Python $PYVER (tested with 3.12.x)" ;;
    esac
else
    fail "python3 not found in PATH"
fi

if command -v docker >/dev/null 2>&1; then
    DKVER=$(docker --version | awk '{print $3}' | tr -d ,)
    ok "docker $DKVER"
    if docker info >/dev/null 2>&1; then
        ok "docker daemon responds"
    else
        fail "docker daemon not responding (Docker Desktop off?)"
    fi
else
    fail "docker not found in PATH (enable WSL integration in Docker Desktop)"
fi

# ============ 2. Project structure ============
sec "Project structure"

req=(
    ".gitignore"
    "backend/requirements.txt"
    "backend/alembic.ini"
    "backend/alembic/env.py"
    "backend/alembic/versions/0001_initial.py"
    "backend/app/__init__.py"
    "backend/app/config.py"
    "backend/app/database.py"
    "backend/app/enums.py"
    "backend/app/main.py"
    "backend/app/utils/__init__.py"
    "backend/app/utils/logger.py"
    "backend/app/models/__init__.py"
    "backend/app/models/listing.py"
    "backend/app/models/image.py"
    "backend/app/models/provider.py"
    "backend/app/models/exchange_rate.py"
    "backend/app/models/setting.py"
    "backend/app/schemas/__init__.py"
    "backend/app/routers/__init__.py"
    "backend/app/services/__init__.py"
    "frontend/index.html"
    "frontend/css/base.css"
)
for f in "${req[@]}"; do
    [ -f "$ROOT/$f" ] && ok "$f" || fail "MISSING: $f"
done

# Directories
for d in "$UPLOADS_DIR" "$LOGS_DIR"; do
    [ -d "$d" ] && ok "dir: $d" || warn "missing dir: $d"
done
[ -d "$ROOT/backend/alembic/versions" ] && ok "dir: backend/alembic/versions" || warn "missing dir: backend/alembic/versions"

# Optional Fase 3 services (warn, don't fail, until they exist)
for f in conversion.py profit.py exchange_rates.py images.py listings.py; do
    if [ -f "$ROOT/backend/app/services/$f" ]; then
        ok "service: $f"
    else
        warn "service not yet created: $f"
    fi
done

# ============ 3. .env ============
sec "Configuration (.env)"

if [ -f "$ENV_FILE" ]; then
    ok "env file: $ENV_FILE"
    if grep -q '^DATABASE_URL=' "$ENV_FILE"; then
        DBURL=$(grep '^DATABASE_URL=' "$ENV_FILE" | cut -d= -f2-)
        ok "DATABASE_URL present"
        if echo "$DBURL" | grep -q ':5435/'; then
            ok "port 5435 (correct)"
        else
            warn "DATABASE_URL does not use 5435 -> $DBURL"
        fi
        if echo "$DBURL" | grep -q 'gestor_anuncios'; then
            ok "database: gestor_anuncios"
        else
            warn "DATABASE_URL does not point to gestor_anuncios"
        fi
    else
        fail "DATABASE_URL missing in .env"
    fi

    if grep -q '^AUTH_MODE=' "$ENV_FILE"; then
        AUTHMODE=$(grep '^AUTH_MODE=' "$ENV_FILE" | cut -d= -f2-)
        if [ "$AUTHMODE" = "legacy" ] || [ "$AUTHMODE" = "required" ]; then
            ok "AUTH_MODE=$AUTHMODE"
        else
            warn "AUTH_MODE inválido: $AUTHMODE (usa legacy o required)"
        fi
    else
        warn "AUTH_MODE no definido (se usará legacy)"
    fi

    if grep -q '^JWT_SECRET=' "$ENV_FILE"; then
        JWTSECRET=$(grep '^JWT_SECRET=' "$ENV_FILE" | cut -d= -f2-)
        if [ ${#JWTSECRET} -ge 24 ] && [ "$JWTSECRET" != "cambia_este_secreto_largo" ]; then
            ok "JWT_SECRET configurado"
        else
            warn "JWT_SECRET débil o de ejemplo"
        fi
    else
        warn "JWT_SECRET no definido"
    fi

    if grep -q '^USER_PHONE=' "$ENV_FILE"; then
        TEL=$(grep '^USER_PHONE=' "$ENV_FILE" | cut -d= -f2-)
        if [[ "$TEL" =~ ^\+53[0-9]{8}$ ]]; then
            ok "USER_PHONE valid"
        else
            warn "USER_PHONE does not match +53XXXXXXXX"
        fi
    else
        fail "USER_PHONE missing in .env"
    fi
else
    fail ".env does not exist (looked at $DATA_DIR/.env and $ROOT/.env)"
fi

# ============ 4. Virtual environment ============
sec "Virtual environment (.venv)"

VENV="$ROOT/backend/.venv"
VENV_PY="$VENV/bin/python"

if [ -d "$VENV" ]; then
    ok ".venv exists"
    if [ -x "$VENV_PY" ]; then
        ok "venv python: $("$VENV_PY" --version 2>&1)"
    else
        fail "missing $VENV_PY"
    fi

    [ -x "$VENV/bin/uvicorn" ] && ok "uvicorn installed" || fail "uvicorn NOT installed in venv"

    for pkg in fastapi sqlalchemy psycopg alembic pydantic pydantic_settings PIL multipart pytest httpx uvicorn; do
        if "$VENV_PY" -c "import $pkg" >/dev/null 2>&1; then
            ok "package: $pkg"
        else
            fail "missing package: $pkg"
        fi
    done

    if [ -f "$ROOT/backend/requirements.txt" ]; then
        if "$VENV_PY" -m pip check >/dev/null 2>&1; then
            ok "pip check: no conflicts"
        else
            warn "pip check reports conflicts"
        fi
    fi
else
    fail "backend/.venv does not exist"
fi

# ============ 5. Docker Postgres ============
sec "Postgres in Docker"

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    if docker ps --format '{{.Names}}' | grep -qx "postgres-gestor"; then
        ok "container postgres-gestor running"

        PORT=$(docker inspect postgres-gestor --format='{{(index (index .NetworkSettings.Ports "5432/tcp") 0).HostPort}}' 2>/dev/null)
        if [ "$PORT" = "5435" ]; then
            ok "host port: 5435"
        else
            warn "host port detected: ${PORT:-?} (expected 5435)"
        fi

        EXT=$(docker exec postgres-gestor psql -U gestor -d gestor_anuncios -tAc \
              "SELECT extname FROM pg_extension WHERE extname IN ('pg_trgm','unaccent') ORDER BY 1;" 2>/dev/null | tr '\n' ' ')
        if echo "$EXT" | grep -q pg_trgm && echo "$EXT" | grep -q unaccent; then
            ok "extensions pg_trgm + unaccent"
        else
            fail "missing extensions (found: [${EXT}])"
        fi

        # Alembic applied?
        ALREV=$(docker exec postgres-gestor psql -U gestor -d gestor_anuncios -tAc \
                "SELECT version_num FROM alembic_version;" 2>/dev/null | tr -d '[:space:]')
        if [ -z "$ALREV" ]; then
            fail "no alembic migration applied (run: cd backend && alembic upgrade head)"
        else
            ok "alembic revision: $ALREV"
        fi

        # Tables exist?
        TABLES=$(docker exec postgres-gestor psql -U gestor -d gestor_anuncios -tAc \
                 "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1;" 2>/dev/null | tr '\n' ' ')
        for t in alembic_version exchange_rate image listing provider sale setting category facebook_page tenant app_user membership refresh_token tenant_api_key; do
            if echo "$TABLES" | grep -qw "$t"; then
                ok "table: $t"
            else
                fail "missing table: $t"
            fi
        done

        # Real connection from venv
        if [ -x "$VENV_PY" ]; then
            if (cd "$ROOT/backend" && "$VENV_PY" - <<'PY' >/dev/null 2>&1
from app.config import settings
import psycopg
url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
with psycopg.connect(url, connect_timeout=3) as c:
    c.execute("SELECT 1")
PY
            ); then
                ok "DB connection from venv OK"
            else
                fail "could not connect to DB using project settings"
            fi
        fi
    else
        fail "container postgres-gestor NOT running"
        warn "start it with: docker start postgres-gestor"
    fi
else
    warn "cannot query Docker right now"
fi

# ============ 6. Backend importable ============
sec "Backend importable"

if [ -x "$VENV_PY" ]; then
    if (cd "$ROOT/backend" && "$VENV_PY" -c "from app.main import app" >/dev/null 2>&1); then
        ok "app.main imports cleanly"
    else
        fail "app.main cannot be imported. Debug:"
        echo -e "     ${DIM}cd $ROOT/backend && $VENV_PY -c 'from app.main import app'${NC}"
    fi

    if (cd "$ROOT/backend" && "$VENV_PY" -c "from app.config import settings; assert settings.database_url" >/dev/null 2>&1); then
        ok "settings load (DATA_DIR o .env legacy)"
    else
        fail "settings do not load (revisa DATA_DIR/.env)"
    fi

    if (cd "$ROOT/backend" && "$VENV_PY" -c "from app.models import Listing, Image, Provider, ExchangeRate, Setting" >/dev/null 2>&1); then
        ok "models import cleanly"
    else
        fail "models cannot be imported"
    fi

    if (cd "$ROOT/backend" && "$VENV_PY" -c "from app.services.conversion import convert" >/dev/null 2>&1); then
        ok "services.conversion imports"
    else
        warn "services.conversion not yet created"
    fi

    if (cd "$ROOT/backend" && "$VENV_PY" -c "from app.services.profit import calculate_native_profit" >/dev/null 2>&1); then
        ok "services.profit imports"
    else
        warn "services.profit not yet created"
    fi

    if (cd "$ROOT/backend" && "$VENV_PY" -c "from app.services.exchange_rates import get_rates, get_base_currency, update_rates, set_base_currency" >/dev/null 2>&1); then
        ok "services.exchange_rates imports"
    else
        warn "services.exchange_rates not yet created"
    fi

    if (cd "$ROOT/backend" && "$VENV_PY" -c "from app.database import engine; engine.connect()" >/dev/null 2>&1); then
        ok "engine.connect() works"
    else
        warn "engine.connect() failed (Postgres off?)"
    fi
fi

# ============ Summary ============
sec "Summary"
if [ "$fallos" -eq 0 ] && [ "$avisos" -eq 0 ]; then
    echo -e "${GREEN}All good. Ready to continue.${NC}"
    exit 0
elif [ "$fallos" -eq 0 ]; then
    echo -e "${YELLOW}${avisos} warning(s), 0 failures.${NC}"
    exit 0
else
    echo -e "${RED}${fallos} failure(s), ${avisos} warning(s).${NC}"
    exit 1
fi