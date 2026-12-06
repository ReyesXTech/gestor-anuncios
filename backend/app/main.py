import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers import (
    automation,
    categories,
    exchange_rates,
    facebook_pages,
    listings,
    preferences,
    providers,
    sales,
    summary,
    system,
)
from app.utils.logger import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Application starting")
    yield
    logger.info("Application stopping")


app = FastAPI(
    title="Gestor de Anuncios",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def api_key_guard(request: Request, call_next):
    """Optional API key. Local use keeps working when API_KEY is unset."""
    if (
        settings.api_key
        and request.url.path.startswith("/api/")
        and request.url.path != "/api/health"
    ):
        provided = request.headers.get("X-API-Key", "")
        if not secrets.compare_digest(provided, settings.api_key):
            return JSONResponse(
                status_code=401, content={"ok": False, "error": "Unauthorized"}
            )
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "ok": False,
            "error": "Internal server error",
            "detail": str(exc) if settings.debug_errors else "Internal server error",
        },
    )


@app.get("/api/health")
def health():
    return {"ok": True, "version": app.version}


# --- Routers ---
app.include_router(automation.router)
app.include_router(categories.router)
app.include_router(facebook_pages.router)
app.include_router(exchange_rates.router)
app.include_router(preferences.router)
app.include_router(providers.router)
app.include_router(listings.router)
app.include_router(sales.router)
app.include_router(summary.router)
app.include_router(system.router)


# --- Static files ---
app.mount(
    "/uploads",
    StaticFiles(directory=str(settings.upload_path)),
    name="uploads",
)

app.mount(
    "/",
    StaticFiles(directory=str(settings.frontend_path), html=True),
    name="frontend",
)
