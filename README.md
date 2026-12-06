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

## 🔒 Notas

- Pensada para ejecutarse **en local** (`127.0.0.1`). No incluye autenticación: no la expongas a Internet sin añadirla.
- `.env`, `uploads/`, `logs/`, backups y perfiles de navegador viven en `GESTOR_DATA_DIR`, fuera del repositorio.
- Los datos de clientes y las semillas con información real **no se versionan**.
- El hook `pre-commit` bloquea secretos, teléfonos y rutas personales antes de commitear.

---

Hecho para uso personal · sin dependencias de frontend · 100 % local
