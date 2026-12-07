# -*- coding: utf-8 -*-
"""
Cliente HTTP de la API de listings de gestor-anuncios.
Endpoint: GET /api/listings/publishable
"""

import os
import time
from typing import Optional

import requests

API_KEY = os.environ.get("API_KEY", "").strip()
DEFAULT_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_LIMIT = 100
DEFAULT_TIMEOUT = 30
DEFAULT_MAX_PAGES = 5


def log_step(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def fetch_publishable(
    categories: Optional[str] = None,
    providers: Optional[str] = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
    order: str = "created_desc",
    base_url: str = DEFAULT_BASE_URL,
    timeout: int = DEFAULT_TIMEOUT,
    require_page: bool = False,
) -> dict:
    """Llama al endpoint y devuelve el JSON crudo."""
    url = f"{base_url}/api/listings/publishable"
    params = {"limit": limit, "offset": offset, "order": order}
    if categories:
        params["categories"] = categories
    if providers:
        params["providers"] = providers
    if require_page:
        params["require_page"] = "true"

    headers = {"X-API-Key": API_KEY} if API_KEY else {}
    r = requests.get(url, params=params, headers=headers, timeout=timeout)
    r.raise_for_status()
    return r.json()


def fetch_all_publishable(
    categories: Optional[str] = None,
    providers: Optional[str] = None,
    limit: int = DEFAULT_LIMIT,
    order: str = "created_desc",
    base_url: str = DEFAULT_BASE_URL,
    max_pages: int = DEFAULT_MAX_PAGES,
    timeout: int = DEFAULT_TIMEOUT,
    require_page: bool = False,
) -> list[dict]:
    """Itera el endpoint hasta has_more=False o max_pages alcanzado."""
    todos = []
    offset = 0
    page = 0

    while page < max_pages:
        page += 1
        log_step(f"   📡 API: page={page} offset={offset} limit={limit}")
        data = fetch_publishable(
            categories=categories, providers=providers,
            limit=limit, offset=offset,
            order=order, base_url=base_url, timeout=timeout,
            require_page=require_page,
        )

        listings = data.get("listings", [])
        todos.extend(listings)

        total = data.get("total", 0)
        skipped = data.get("skipped_count", 0)
        log_step(
            f"   📡 API: recibidos {len(listings)}. "
            f"Total publicables={total}, skipped={skipped}, "
            f"has_more={data.get('has_more')}"
        )

        if skipped > 0:
            preview = data.get("skipped_preview", [])
            for sp in preview[:5]:
                log_step(f"      ⏭️  id={sp.get('id')} — {sp.get('reason')}")
            if skipped > 5:
                log_step(f"      ⏭️  ... y {skipped - 5} más")

        if not data.get("has_more"):
            break
        offset += limit

    return todos
