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
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "ok": False,
            "error": "Internal server error",
            "detail": str(exc),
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
