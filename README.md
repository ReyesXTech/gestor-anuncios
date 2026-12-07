# 🏷️ Gestor de Anuncios

Aplicación web **local para un solo usuario** que centraliza anuncios, proveedores, categorías, tasas de cambio y ventas. Expone una API pensada para que un bot externo (n8n, Pydoll) consuma los anuncios. La publicación automática incluida es para **Facebook**; WhatsApp y Revolico quedan como integraciones futuras.

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white">
  <img alt="SQLAlchemy" src="https://img.shields.io/badge/SQLAlchemy-2.0-D71F00">
  <img alt="Frontend" src="https://img.shields.io/badge/Frontend-HTML%20%2B%20JS-F7DF1E?logo=javascript&logoColor=black">
  <img alt="Local" src="https://img.shields.io/badge/Despliegue-local-4B5563">
</p>

---

## ✨ Qué hace

- **Anuncios** con múltiples imágenes (WebP), variantes, comisiones por porcentaje/rango/moneda y precio al público.
- **Proveedores** con vales, plantillas de mensajería y tasas de cambio propias.
- **Categorías** reordenables con color y slug automático.
- **Ventas** con histórico inmutable: congela precio, comisión y proveedor al momento de vender.
- **Resumen y rankings** semanales por producto y proveedor.
- **Publicación en Facebook** con páginas configurables por categoría, página predeterminada opcional y orquestador Pydoll incluido.

## 🧠 Cómo funciona

```text
┌──────────────┐      HTTP/JSON      ┌──────────────────┐      SQL       ┌──────────────┐
│  Frontend    │ ──────────────────► │  FastAPI         │ ─────────────► │ PostgreSQL   │
│  HTML+JS     │ ◄────────────────── │  routers/services│ ◄───────────── │ 16 (Docker)  │
└──────────────┘                     └────────┬─────────┘                └──────────────┘
                                              │ REST
                                     ┌────────▼─────────┐
                                     │ automation/      │
                                     │ Pydoll + Chrome  │ ──► Facebook
                                     └──────────────────┘
```

- El **backend calcula** (precios, comisiones, conversiones); el frontend solo muestra.
- Los servicios no hacen `commit()`: la transacción la cierran los routers.
- Las imágenes se guardan en `uploads/` y se sirven como estáticos.
- La automatización corre en un proceso aparte con un perfil de Chrome persistente y **un solo job a la vez**.

## 🧰 Requisitos

| Componente | Versión |
|---|---|
| Python | 3.12 |
| PostgreSQL | 16 (Docker) |
| Docker Desktop | con integración WSL2 |
| Google Chrome | solo para automatización |

## 🚀 Despliegue rápido

**1. Base de datos**

```bash
docker run -d --name postgres-gestor \
  -e POSTGRES_USER=gestor -e POSTGRES_PASSWORD=cambia_esta_clave \
  -e POSTGRES_DB=gestor_anuncios -p 5435:5432 \
  -v gestor_pgdata:/var/lib/postgresql/data --restart unless-stopped \
  postgres:16

docker exec postgres-gestor psql -U gestor -d gestor_anuncios \
  -c "CREATE EXTENSION IF NOT EXISTS pg_trgm; CREATE EXTENSION IF NOT EXISTS unaccent;"
```

**2. Backend**

```bash
git clone https://github.com/ReyesXTech/gestor-anuncios.git
cd gestor-anuncios

# Datos fuera del repo (uploads, logs, backups, perfil de Chrome, .env)
export GESTOR_DATA_DIR="$HOME/.local/share/gestor-anuncios"
mkdir -p "$GESTOR_DATA_DIR"
cp .env.example "$GESTOR_DATA_DIR/.env"   # ajusta DATABASE_URL y USER_PHONE

cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**3. Abrir** http://127.0.0.1:8000 · API docs en http://127.0.0.1:8000/docs

> Datos de prueba: `python seed.py --reset --listings 200` (desde `backend/`, sin datos reales).

### Datos y backups

Todo lo que no es código vive en `GESTOR_DATA_DIR` (por defecto `~/.local/share/gestor-anuncios`):

```text
~/.local/share/gestor-anuncios/
├── .env
├── uploads/
├── logs/
├── backups/
├── chrome_profile/          # perfil de Chrome / sesión de Facebook
└── automation/logs/
```

- Si `DATA_DIR` todavía no existe, la app usa las rutas antiguas dentro del repo como **fallback** (sin downtime).
- Migrar una instalación existente: `bash scripts/migrate-data.sh --apply`.
- Revertir: `bash scripts/migrate-data.sh --rollback --apply`.
- El script escribe un log auditable en `$GESTOR_DATA_DIR/migration-*.log`.
- Activar el hook de secretos/PII: `bash scripts/install-hooks.sh`.

## 🐳 Docker Compose

Pensado para levantar db + api de forma reproducible. La automatización Pydoll
sigue corriendo en el host (necesita Chrome y la sesión de Facebook).

```bash
# Si tienes el contenedor manual antiguo, deténlo antes (usa el mismo puerto/volumen)
docker stop postgres-gestor

make up          # build + db + api
make migrate     # alembic upgrade head dentro del contenedor
# http://127.0.0.1:8000
```

- `make logs`, `make down`, `make ps`, `make shell`.
- Los datos siguen en `GESTOR_DATA_DIR`: uploads, logs y backups se montan ahí.
- El contenedor de la API usa un usuario no root.

## 🔐 Seguridad local

- **API key opcional:** define `API_KEY=...` en `.env` para exigir `X-API-Key` en `/api/*` (excepto `/api/health`). Si está vacía, todo sigue funcionando en local.
  - El frontend la pide una vez y la guarda en `sessionStorage`.
  - El bot de `automation/` la lee de la variable `API_KEY`.
- **CORS configurable:** `CORS_ORIGINS=http://localhost:8000,http://127.0.0.1:8000`.
- **Abrir carpeta:** `ENABLE_OPEN_FOLDER=false` desactiva el endpoint que abre el explorador de Windows.
- **Uploads:** se valida el contenido real con Pillow (no solo el `Content-Type`) y se limita el número de píxeles (`MAX_IMAGE_PIXELS`).
- **Errores:** `DEBUG_ERRORS=false` oculta el detalle interno en respuestas 500.

## 🏢 Multi-tenant y auth (base)

- Por defecto `AUTH_MODE=legacy`: la app local sigue usando el workspace `local`
  sin login (comportamiento actual).
- El backend ya incluye:
  - `tenant`, `user`, `membership`, `refresh_token`, `tenant_api_key`.
  - `tenant_id` en todas las tablas de negocio, filtro fail-closed y sellado.
  - `POST /api/auth/register`, `/login`, `/refresh`, `/logout`,
    `/select-workspace`, `GET /api/auth/me`, `/workspaces`.
  - API keys por tenant en `/api/tenant/api-keys`.
- Para dar acceso al workspace `local` con los datos actuales:

```bash
cd backend
python create_owner.py --email tu@email.com --password 'una-clave-larga'
```

- Luego puedes poner `AUTH_MODE=required`. El frontend incluye login, registro,
  selector de workspace, refresh automático y logout; la API exige JWT o API key.
- Las imágenes nuevas se guardan en `uploads/<tenant_id>/...`; las antiguas
  siguen funcionando.
- RLS de PostgreSQL está activo y forzado; la app conecta con el rol
  no-superusuario `gestor_app` (ver sección siguiente).

## 👥 Equipo, roles e invitaciones

- Botón **Equipo** en el header (usuarios logueados).
- Miembros con roles `owner`, `admin`, `operator`, `viewer`.
- Invitaciones por enlace: `/api/team/invitations` genera un token válido 7 días.
- Aceptación pública en `POST /api/auth/accept-invitation` (crea cuenta o verifica la existente).
- Protección del último `owner`: no se puede degradar ni eliminar.
- El envío automático por email queda pendiente; por ahora se comparte el enlace.

## 🧾 Auditoría

- Tabla `audit_log` por workspace.
- Registra: invitaciones, cambios de rol, miembros, ajustes de workspace, API keys, onboarding y aceptación de invitaciones.
- `GET /api/audit?limit=100` (owner/admin).
- La actividad reciente se muestra en la vista **Equipo**.

## 🧭 Onboarding self-service

Al registrarse en un workspace vacío, la UI muestra un wizard con:

1. Datos del workspace (nombre, moneda, zona horaria).
2. Páginas de Facebook (añadir y marcar predeterminada).
3. Categorías (añadir o usar las sugeridas).
4. Primer anuncio.

- Endpoints: `GET /api/onboarding/status`, `POST /api/onboarding/seed-categories`,
  `POST /api/onboarding/complete`.
- Ajustes del workspace: `GET/PUT /api/tenant/settings`.
- Si el workspace ya tiene páginas, categorías y anuncios, el wizard no aparece.
- “Saltar por ahora” marca el onboarding como completado.

## ⚙️ Worker de publicación (servidor)

El worker corre en el servidor, no en la PC del cliente:

- Cola `publish_job` / `publish_job_item`.
- **Un solo Chrome a la vez** en todo el servidor; lock por índice único de job `running`.
- Perfiles por tenant en `$GESTOR_DATA_DIR/chrome_profiles/<tenant_id>/`.
- Reintentos, timeouts, cancelación y dry-run.
- El dashboard tiene la vista **Publicaciones** para encolar y ver el historial.

```bash
# Login de Facebook del tenant (servidor/noVNC)
cd automation
python login_tenant.py --tenant-id <uuid>

# Worker
export WORKER_TOKEN="..."
python worker.py
```

- `WORKER_TOKEN` debe coincidir con el del `.env`.
- El worker y Chrome necesitan Xvfb/noVNC en el servidor; no se ejecuta en Docker de escritorio sin display.
- El perfil/cookies quedan en el servidor; nunca se envían al cliente.

### Programaciones y watchdog

```bash
cd backend
python scheduler.py            # cada 30 s: schedules vencidos + jobs colgados
python scheduler.py --once     # una pasada
```

- `publish_schedule` permite publicar cada X minutos con límite de ítems y dry-run.
- El scheduler crea jobs en la cola; el worker los ejecuta.
- El watchdog reencola jobs `running` sin heartbeat (por defecto > 30 min).
- La vista **Publicaciones** permite crear/eliminar programaciones.

## 🛡️ Superadmin

- Crear un superadmin:
  ```bash
  cd backend
  python create_owner.py --email tu@email.com --password '...' --superadmin
  ```
- El header muestra **Admin** para superadmins.
- Puede fijar plan, límites de jobs/día y jobs/mes, y suspender/activar workspaces.
- Los cambios se registran en `audit_log`.

## 💾 Backups y restauración

```bash
bash scripts/backup.sh
# Crea $GESTOR_DATA_DIR/backups/backup-<timestamp>/
# con db.dump + uploads.tar.gz + env.backup + SHA256SUMS
```

- Retención por defecto: 14 backups (`BACKUP_KEEP`).
- Verificación segura en una base nueva:
  ```bash
  bash scripts/restore.sh --backup <carpeta> --target gestor_anuncios_verificacion
  ```
- El restore no toca la base real ni los uploads; para producción se hace con la app detenida y `--target` explícito.

### Imágenes antiguas

Las imágenes nuevas se guardan en `uploads/<tenant>/...`. Para migrar las antiguas:

```bash
cd backend && python migrate_images_tenant.py --dry-run
cd backend && python migrate_images_tenant.py --apply
```

## 🛡️ RLS de PostgreSQL

- La app conecta como **`gestor_app`**, un rol **sin SUPERUSER ni BYPASSRLS**.
- Todas las tablas de negocio tienen **ROW LEVEL SECURITY forzado**.
- La aplicación fija `app.tenant_id` por transacción (`SET LOCAL`), así el pool no filtra tenants entre peticiones.
- Las migraciones usan `MIGRATION_DATABASE_URL` (rol owner) y pueden usar `app.bypass_rls='on'` para mantenimiento.
- Instalación existente:
  ```bash
  cd backend && python setup_app_role.py
  ```
- Docker crea el rol automáticamente al inicializar un volumen nuevo.
- Los backups siguen usando el rol admin `gestor`.

## 🤖 Automatización de Facebook (opcional)

```bash
cd automation
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

bash run.sh login                 # login manual, una sola vez
bash run.sh publish               # publicar todo
bash run.sh publish --category=casas --max-pages=2
```

El estado del lote es reanudable y los jobs se controlan desde `/api/automation`.

## 📣 Configurar páginas de Facebook

1. Abre la pestaña **Publicación**.
2. Añade cada página con el **nombre exacto** que muestra Facebook.
3. Marca una como **predeterminada** (opcional).
4. Asigna una página a cada categoría.

Reglas:

- Si la categoría tiene página, se usa esa.
- Si no, se usa la predeterminada.
- Si tampoco hay, el anuncio se **omite** con motivo `Sin página configurada`; nunca se publica en un sitio arbitrario.
- La automatización pide `require_page=true` para no recibir anuncios sin destino.

## 📁 Estructura

```text
backend/      FastAPI · modelos · routers · servicios · migraciones · tests
frontend/     HTML + CSS + JS vanilla (módulos ES)
automation/   Pydoll + Chrome para publicar en Facebook
scripts/      check.sh · migrate-data.sh · install-hooks.sh
.githooks/    hook pre-commit (secretos y PII)
~/.local/share/gestor-anuncios/   datos reales (fuera del repo)
```

## ✅ Tests

```bash
cd backend && source .venv/bin/activate
pytest -q
bash ../scripts/check.sh     # verificación completa del entorno
```

## 🔁 CI

`.github/workflows/ci.yml` ejecuta en GitHub Actions:

- `ruff` (sintaxis y nombres indefinidos).
- El hook de secretos/PII sobre todo el repo.
- `pytest` contra PostgreSQL 16 con migraciones reales.
- Cobertura mínima inicial: **50 %** (subirá por fases).

## 🔒 Notas

- Pensada para ejecutarse **en local** (`127.0.0.1`). No incluye autenticación: no la expongas a Internet sin añadirla.
- `.env`, `uploads/`, `logs/`, backups y perfiles de navegador viven en `GESTOR_DATA_DIR`, fuera del repositorio.
- Los datos de clientes y las semillas con información real **no se versionan**.
- El hook `pre-commit` bloquea secretos, teléfonos y rutas personales antes de commitear.

---

Hecho para uso personal · sin dependencias de frontend · 100 % local
