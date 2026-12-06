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
- **Publicación automática** vía `/api/listings/publishable` y un orquestador de Facebook incluido.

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
cp .env.example .env          # ajusta DATABASE_URL y USER_PHONE

cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**3. Abrir** http://127.0.0.1:8000 · API docs en http://127.0.0.1:8000/docs

> Datos de prueba: `python seed.py --reset --listings 200` (desde `backend/`, sin datos reales).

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

## 📁 Estructura

```text
backend/      FastAPI · modelos · routers · servicios · migraciones · tests
frontend/     HTML + CSS + JS vanilla (módulos ES)
automation/   Pydoll + Chrome para publicar en Facebook
scripts/      check.sh (entorno) · export-flat.sh (export para IA)
uploads/      imágenes (no versionadas)
logs/         logs de la app (no versionados)
```

## ✅ Tests

```bash
cd backend && source .venv/bin/activate
pytest -q
bash ../scripts/check.sh     # verificación completa del entorno
```

## 🔒 Notas

- Pensada para ejecutarse **en local** (`127.0.0.1`). No incluye autenticación: no la expongas a Internet sin añadirla.
- `.env`, `uploads/`, `logs/`, backups y perfiles de navegador están fuera del repositorio.
- Los datos de clientes y las semillas con información real **no se versionan**.

---

Hecho para uso personal · sin dependencias de frontend · 100 % local
