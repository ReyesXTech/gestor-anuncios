# -*- coding: utf-8 -*-
"""
Transforma un listing crudo de la API en:
  {"id": int, "text": str, "images": [rutas_absolutas]}

Reglas:
  - Imágenes: usa 'path' + BASE_DIR. Si el archivo no existe → se salta (log).
  - Si NO quedan imágenes → se publica solo texto.
  - Título en MAYÚSCULAS, con emoji y gancho rotativo por hash del id.
  - Links wa.me con el título pre-rellenado.
  - Precios sin .00 si son enteros.
  - Si falta title o description → devuelve None (el anuncio va a skipped).
"""
import hashlib
import os
import time
import urllib.parse
from pathlib import Path
from decimal import Decimal, InvalidOperation

from runtime_paths import uploads_dir

BASE_DIR = Path(__file__).resolve().parent.parent

PM_LABELS = {
    "transfer": "Transferencia",
    "cup_cash": "CUP en efectivo",
    "usd_cash": "USD en efectivo",
    "mlc": "MLC",
    "eur_cash": "EUR en efectivo",
    "zelle": "Zelle",
}

# ── Emojis rotativos por categoría + genéricos ─────────────────────
EMOJIS_POR_CATEGORIA = {
    "casas":                ["🏡", "🏠", "💎", "🏘️", "🏢"],
    "vehiculos-electricos": ["🛵", "🏍️", "⚡", "🚗", "🔋"],
    "electrodomesticos":    ["🔌", "🧊", "📺", "🍳", "🌀"],
    "paneles-inversores":   ["☀️", "🔋", "⚡", "💡", "🔆"],
    "estaciones-energia":   ["🔋", "🔌", "⚡", "🪫", "💡"],
    "combustibles":         ["⛽", "🔥", "🚗", "💨", "🛢️"],
    "alimentos":            ["🥫", "🍞", "🥗", "🍚", "🥩"],
}
EMOJIS_DEFAULT = ["🔥", "⚡", "💥", "⭐", "🎯", "🚀", "✨", "💫"]

# ── Palabras gancho rotativas ──────────────────────────────────────
GANCHOS = ["OPORTUNIDAD", "DESTACADO", "GANGA", "ÚNICO", "APROVECHA", "EXCELENTE"]


def log_step(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _hash_pick(opciones: list, lid) -> str:
    """Elige uno de `opciones` de forma estable según el id."""
    try:
        h = int(hashlib.md5(str(lid).encode()).hexdigest(), 16)
    except Exception:
        h = 0
    return opciones[h % len(opciones)]


def _formatear_precio(price_str, currency: str) -> str:
    try:
        d = Decimal(str(price_str))
        # Sin decimales si es entero
        if d == d.to_integral_value():
            return f"{int(d):,} {currency}"
        return f"{d:,.2f} {currency}"
    except (InvalidOperation, ValueError):
        return f"{price_str} {currency}"


def _formatear_pagos(payment_methods: list) -> str:
    if not payment_methods:
        return ""
    return ", ".join(PM_LABELS.get(p, p) for p in payment_methods)


def _resolver_imagenes(raw_images: list) -> list:
    """Devuelve rutas absolutas de las imágenes que EXISTEN en disco."""
    result = []
    if not raw_images:
        return result

    ordenadas = sorted(raw_images, key=lambda x: x.get("sort_order", 0))

    for img in ordenadas:
        # Respetar el flag send_to_facebook
        if img.get("send_to_facebook") is False:
            continue
        rel = img.get("path")
        if not rel:
            continue
        rel_path = Path(rel)
        if rel_path.is_absolute():
            abs_path = rel_path
        elif rel_path.parts and rel_path.parts[0] == "uploads":
            abs_path = uploads_dir() / Path(*rel_path.parts[1:])
        else:
            abs_path = BASE_DIR / rel_path
        if abs_path.is_file():
            result.append(str(abs_path))
        else:
            log_step(f"      ⚠️ Imagen no existe en disco: {abs_path}")

    return result[:10]


def _construir_titulo(title: str, category_slug: str | None, lid) -> str:
    """
    Emoji + gancho + TÍTULO EN MAYÚSCULAS.
    Funciona para cualquier categoría. Si es una categoría nueva no registrada,
    usa los emojis por defecto.
    """
    # Buscar emojis para la categoría (o usar los default si no existe)
    emojis = EMOJIS_POR_CATEGORIA.get(category_slug or "", EMOJIS_DEFAULT)
    emoji = _hash_pick(emojis, lid)

    # Elegir un gancho aleatorio (basado en el id para que sea consistente)
    gancho = _hash_pick(GANCHOS, f"{lid}-gancho")

    # Convertir a mayúsculas
    titulo_upper = title.upper()
    
    return f"{emoji} {gancho} | {titulo_upper}"


def _construir_wa_links(title: str, phones: list) -> list:
    """Genera links wa.me con el título pre-rellenado."""
    links = []
    for ph in phones:
        digits = ph.lstrip("+").replace(" ", "").replace("-", "")
        msg = f"Hola, me interesa: {title}"
        encoded = urllib.parse.quote(msg, safe="")
        links.append(f"https://wa.me/{digits}?text={encoded}")
    return links


def formatear_listing(raw: dict) -> dict | None:
    """
    Devuelve {"id", "text", "images"} o None si no es formateable.
    """
    lid = raw.get("id", "?")
    title = (raw.get("title") or "").strip()
    description = (raw.get("description") or "").strip()

    if not title:
        log_step(f"      ⏭️  id={lid} descartado: sin título")
        return None
    if not description:
        log_step(f"      ⏭️  id={lid} descartado: sin descripción")
        return None

    price = raw.get("publish_price")
    currency = raw.get("publish_currency", "")
    price_is_fixed = bool(raw.get("price_is_fixed"))

    # Teléfonos: principal + extras, sin duplicados
    phone = (raw.get("contact_phone") or "").strip()
    extra_phones_raw = raw.get("extra_phones") or []
    todos_phones = []
    for ph in [phone] + list(extra_phones_raw):
        ph = (ph or "").strip()
        if ph and ph not in todos_phones:
            todos_phones.append(ph)

    effective_messaging = (raw.get("effective_messaging") or "").strip()
    pm_text = _formatear_pagos(raw.get("payment_methods", []))

    variants = raw.get("variants") or []
    min_qty = raw.get("min_order_quantity")
    min_unit = (raw.get("min_order_unit") or "").strip()
    pack_size = raw.get("pack_size")

    category = raw.get("category") or {}
    category_slug = category.get("slug")

    target = raw.get("publish_target") or {}
    page_name = (target.get("page_name") or "").strip()
    if not page_name:
        log_step(f"      ⏭️  id={lid} descartado: sin página configurada")
        return None

    # ── Título ──
    titulo_final = _construir_titulo(title, category_slug, lid)

    # ── Bloque de specs ──
    specs = []

    if variants:
        specs.append("📋 Opciones disponibles:")
        for v in variants:
            v_name = (v.get("name") or "").strip()
            v_price = v.get("price")
            v_cur = v.get("currency") or ""
            v_stock = v.get("stock")
            if not v_name or v_price is None:
                continue
            line = f"   • {v_name}: {_formatear_precio(v_price, v_cur)}"
            if v_stock is not None and v_stock > 0:
                line += f"  ({v_stock} disponibles)"
            specs.append(line)
    else:
        if price is not None and currency:
            specs.append(f"💰 Precio: {_formatear_precio(price, currency)}")

    if price_is_fixed:
        specs.append("🔒 Precio fijo, no negociable")

    if min_qty:
        unit = min_unit or "unidades"
        specs.append(f"📦 Venta mínima: {min_qty} {unit}")

    if pack_size:
        specs.append(f"📦 Presentación: {pack_size} unidades")

    # ── Bloque de contacto (plural) ──
    extras = []
    if pm_text:
        extras.append(f"💳 Formas de pago: {pm_text}")
    if effective_messaging:
        extras.append(f"🚚 Entrega: {effective_messaging}")

    if todos_phones:
        wa_links = _construir_wa_links(title, todos_phones)
        if len(wa_links) == 1:
            extras.append(f"📱 WhatsApp: {wa_links[0]}")
        else:
            extras.append("📱 Escríbenos por WhatsApp:")
            for link in wa_links:
                extras.append(f"   • {link}")
        # Números para llamar / SMS, uno por línea
        extras.append("")
        extras.append("📞 O llámanos / SMS:")
        for ph in todos_phones:
            extras.append(f"   {ph}")

    # ── Ensamblado ──
    SEPARATOR = "─" * 20
    lineas = [titulo_final, "", description]
    if specs or extras:
        lineas.append("")
        lineas.append(SEPARATOR)
        lineas.extend(specs)
        if specs and extras:
            lineas.append("")
        lineas.extend(extras)

    texto = "\n".join(lineas).strip()
    imagenes = _resolver_imagenes(raw.get("images", []))

    return {
        "id": lid,
        "text": texto,
        "images": imagenes,
        "category_id": category.get("id"),
        "category_slug": category_slug,
        "category_name": category.get("name"),
        "page_id": target.get("page_id"),
        "page_name": page_name,
    }


def formatear_lote(raw_list: list) -> list:
    """Formatea todos los listings, descartando los None."""
    result = []
    for raw in raw_list:
        formatted = formatear_listing(raw)
        if formatted is not None:
            result.append(formatted)
    return result
