# -*- coding: utf-8 -*-
"""Worker de publicación en el servidor.

Reclama UN job a la vez desde /api/worker, abre un solo Chrome con el perfil
del tenant y publica los ítems. Un solo Chrome activo en todo el servidor.

Uso (desde automation/, venv activo, con Xvfb/Chrome instalados):
    python worker.py
    python worker.py --once
"""
from __future__ import annotations

import argparse
import asyncio
import os
import time
from pathlib import Path

import requests

API_BASE = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
WORKER_TOKEN = os.environ.get("WORKER_TOKEN", "").strip()
WORKER_ID = os.environ.get("WORKER_ID", "server-worker-1")
DATA_DIR = Path(
    os.environ.get("GESTOR_DATA_DIR", "~/.local/share/gestor-anuncios")
).expanduser()
PROFILES_DIR = DATA_DIR / "chrome_profiles"
HEADLESS = os.environ.get("WORKER_HEADLESS", "false").lower() == "true"

from facebook_formateador import formatear_listing  # noqa: E402
from facebook_publicar_uno import ejecutar_publicacion_facebook, log_step  # noqa: E402


def _headers() -> dict:
    return {"X-Worker-Token": WORKER_TOKEN}


def _heartbeat(status: str, tenant_id=None, job_id=None, pid=None):
    if not WORKER_TOKEN:
        return
    try:
        requests.post(
            f"{API_BASE}/api/worker/heartbeat",
            headers=_headers(),
            json={
                "worker_id": WORKER_ID,
                "status": status,
                "current_tenant_id": tenant_id,
                "current_job_id": job_id,
                "chrome_pid": pid,
            },
            timeout=15,
        )
    except Exception as exc:
        log_step(f"⚠️ heartbeat falló: {exc}")


def _claim() -> dict | None:
    r = requests.post(
        f"{API_BASE}/api/worker/jobs/claim",
        params={"worker_id": WORKER_ID},
        headers=_headers(),
        timeout=30,
    )
    if r.status_code == 204:
        return None
    r.raise_for_status()
    return r.json()


def _report(job_id: int, item_id: int, status: str, error=None, url=None, ms=None):
    r = requests.post(
        f"{API_BASE}/api/worker/jobs/{job_id}/items/{item_id}/result",
        headers=_headers(),
        json={
            "status": status,
            "error": error,
            "external_url": url,
            "duration_ms": ms,
        },
        timeout=30,
    )
    r.raise_for_status()


def _complete(job_id: int, error=None):
    r = requests.post(
        f"{API_BASE}/api/worker/jobs/{job_id}/complete",
        headers=_headers(),
        json={"error": error},
        timeout=30,
    )
    r.raise_for_status()


async def _run_job(payload: dict):
    from pydoll.browser import Chrome
    from pydoll.browser.options import ChromiumOptions

    job_id = payload["job_id"]
    tenant_id = payload["tenant_id"]
    dry_run = bool(payload.get("dry_run"))
    items = payload.get("items") or []

    if dry_run:
        log_step(f"🧪 Dry-run del job {job_id}: {len(items)} ítem(s). Sin abrir Chrome.")
        for item in items:
            _report(job_id, item["item_id"], "success", error="dry-run")
        _complete(job_id)
        return

    profile = PROFILES_DIR / str(tenant_id)
    profile.mkdir(parents=True, exist_ok=True)

    options = ChromiumOptions()
    options.add_argument(f"--user-data-dir={profile}")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--start-maximized")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.start_timeout = 60
    options.headless = HEADLESS

    browser = Chrome(options=options)
    tab = await browser.start()
    _heartbeat("busy", tenant_id=tenant_id, job_id=job_id, pid=os.getpid())
    pagina_verificada: set[str] = set()
    try:
        for item in items:
            item_id = item["item_id"]
            started = time.time()
            page_name = item["page_name"]
            data = formatear_listing(item["listing"])
            if data is None:
                _report(
                    job_id, item_id, "failed",
                    error="El formateador descartó el anuncio",
                )
                continue
            try:
                result = await ejecutar_publicacion_facebook(
                    tab,
                    data,
                    verificar_pagina=page_name not in pagina_verificada,
                    page_name=page_name,
                )
                if page_name not in pagina_verificada:
                    pagina_verificada.add(page_name)
                if result and result.get("success"):
                    _report(
                        job_id, item_id, "success",
                        ms=int((time.time() - started) * 1000),
                    )
                else:
                    _report(
                        job_id, item_id, "failed",
                        error=(result or {}).get("motivo_fin", "publicación fallida"),
                        ms=int((time.time() - started) * 1000),
                    )
            except Exception as exc:
                _report(
                    job_id, item_id, "failed",
                    error=f"{type(exc).__name__}: {exc}",
                    ms=int((time.time() - started) * 1000),
                )
            await asyncio.sleep(1)
        _complete(job_id)
    except Exception as exc:
        _complete(job_id, error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        try:
            await browser.stop()
        except Exception:
            pass
        _heartbeat("idle")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=5)
    args = parser.parse_args()
    if not WORKER_TOKEN:
        raise SystemExit("Falta WORKER_TOKEN en el entorno")

    log_step(f"Worker {WORKER_ID} iniciado. API={API_BASE}")
    while True:
        _heartbeat("idle")
        try:
            payload = _claim()
        except Exception as exc:
            log_step(f"❌ Error reclamando job: {exc}")
            payload = None
        if payload:
            log_step(f"📦 Job {payload['job_id']} ({len(payload.get('items', []))} ítems)")
            asyncio.run(_run_job(payload))
            if args.once:
                break
        else:
            if args.once:
                break
            time.sleep(args.poll_seconds)


if __name__ == "__main__":
    main()
