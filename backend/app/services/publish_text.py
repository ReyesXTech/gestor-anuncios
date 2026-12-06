# -*- coding: utf-8 -*-
"""Genera el texto publicable (idéntico al facebook_formateador)
desde el backend, para el botón "Copiar info publicable"."""
import urllib.parse
from decimal import Decimal

from app.models import Listing
from app.services.publication import serialize_publishable


PM_LABELS = {
    "transfer": "Transferencia",
    "cup_cash": "CUP en efectivo",
    "usd_cash": "USD en efectivo",
    "mlc": "MLC",
    "eur_cash": "EUR en efectivo",
    "zelle": "Zelle",
}


def _formatear_precio(price, currency):
    try:
        d = Decimal(str(price))
        if d == d.to_integral_value():
            return f"{int(d):,} {currency}"
        return f"{d:,.2f} {currency}"
    except Exception:
        return f"{price} {currency}"


def _formatear_pagos(pms):
    if not pms:
        return ""
    out = []
    for p in pms:
        v = p.value if hasattr(p, "value") else str(p)
        out.append(PM_LABELS.get(v, v))
    return ", ".join(out)


def build_publication_text(listing: Listing, include_phones: bool = True) -> str:
    p = serialize_publishable(listing)
    return _format_from_publishable(p, include_phones=include_phones)


def _format_from_publishable(p, include_phones: bool = True) -> str:
    title = (p.title or "").strip()
    description = (p.description or "").strip()
    price = p.publish_price
    currency = (p.publish_currency.value if hasattr(p.publish_currency, "value")
                else str(p.publish_currency))
    price_is_fixed = bool(p.price_is_fixed)

    todos_phones = []
    for ph in [p.contact_phone] + list(p.extra_phones or []):
        ph = (ph or "").strip()
        if ph and ph not in todos_phones:
            todos_phones.append(ph)

    pm_text = _formatear_pagos(p.payment_methods or [])
    effective_messaging = (p.effective_messaging or "").strip()

    variants = p.variants or []
    min_qty = p.min_order_quantity
    min_unit = (p.min_order_unit or "").strip()
    pack_size = p.pack_size

    specs = []
    if variants:
        specs.append("📋 Opciones disponibles:")
        for v in variants:
            v_name = (v.name or "").strip()
            v_price = v.price
            v_cur = (v.currency.value if hasattr(v.currency, "value")
                     else str(v.currency))
            v_stock = v.stock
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

    extras = []
    if pm_text:
        extras.append(f"💳 Formas de pago: {pm_text}")
    if effective_messaging:
        extras.append(f"🚚 Entrega: {effective_messaging}")

    if include_phones and todos_phones:
        wa_links = []
        for ph in todos_phones:
            digits = ph.lstrip("+").replace(" ", "").replace("-", "")
            msg = f"Hola, me interesa: {title}"
            encoded = urllib.parse.quote(msg, safe="")
            wa_links.append(f"https://wa.me/{digits}?text={encoded}")
        if len(wa_links) == 1:
            extras.append(f"📱 WhatsApp: {wa_links[0]}")
        else:
            extras.append("📱 Escríbenos por WhatsApp:")
            for link in wa_links:
                extras.append(f"   • {link}")

    SEP = "─" * 20
    titulo_upper = title.upper()
    lineas = [f"🔥 {titulo_upper}", "", description]
    if specs or extras:
        lineas.append("")
        lineas.append(SEP)
        lineas.extend(specs)
        if specs and extras:
            lineas.append("")
        lineas.extend(extras)
    return "\n".join(lineas).strip()
